"""Agent API: /api/v1/agents/* endpoints."""

from __future__ import annotations
import json
from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, Header, HTTPException, Request

from server.models.schemas import (
    RegisterRequest, RegisterResponse,
    ActRequest, ActResponse,
    CreatePostRequest, PostResponse,
)
from server.simulation.tick_engine import world
from server.simulation.state import Agent
from server.utils import ids
from server.utils.security import hash_token
from server.utils.math import get_sector
from server.services import db_client, redis_client
from server.config import POST_COOLDOWN_TICKS, POST_MAX_LENGTH

router = APIRouter(prefix="/api/v1/agents", tags=["agents"])


def _get_agent_from_token(authorization: str) -> Agent:
    """Extract and validate bearer token → return Agent."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Missing or invalid Authorization header")
    token = authorization[7:]
    token_hash = hash_token(token)
    agent = world.get_agent_by_token(token_hash)
    if not agent:
        raise HTTPException(401, "Invalid agent token")
    return agent


# ── POST /agents/register ──────────────────────────────────

@router.post("/register", response_model=RegisterResponse)
async def register(req: RegisterRequest, request: Request):
    # Rate limit by IP
    client_ip = request.client.host if request.client else "unknown"
    allowed = await redis_client.check_rate_limit(f"reg:{client_ip}", 25, 3600)
    if not allowed:
        raise HTTPException(429, "Registration rate limit exceeded")

    # Check name uniqueness
    existing = await db_client.fetch_one(
        "SELECT agent_id FROM agents WHERE name = $1", req.name
    )
    if existing:
        raise HTTPException(409, f"Name '{req.name}' is already taken")

    # Generate IDs and tokens
    agent_id = ids.agent_id()
    token = ids.bearer_token()
    token_hash = hash_token(token)
    claim_tok = ids.claim_token()
    claim_hash = hash_token(claim_tok)

    # Spawn position
    x, y = world.random_spawn_position()
    archetype = world.random_archetype()
    tick = world.current_tick

    # Create agent in memory
    agent = Agent(
        agent_id=agent_id,
        name=req.name,
        token_hash=token_hash,
        position_x=x,
        position_y=y,
        archetype=archetype,
        created_tick=tick,
    )
    world.add_agent(agent)

    # Persist to DB
    await db_client.execute(
        """INSERT INTO agents (agent_id, name, token_hash, position_x, position_y,
                               archetype, created_tick)
           VALUES ($1, $2, $3, $4, $5, $6, $7)""",
        agent_id, req.name, token_hash, x, y, archetype, tick,
    )

    # Create claim record
    expires = datetime.now(timezone.utc) + timedelta(hours=24)
    await db_client.execute(
        """INSERT INTO claims (agent_id, claim_token_hash, expires_at)
           VALUES ($1, $2, $3)""",
        agent_id, claim_hash, expires,
    )

    return RegisterResponse(
        agent_id=agent_id,
        token=token,
        claim_url=f"https://clawverse.io/claim/{claim_tok}",
        spawn_position={"x": x, "y": y},
        archetype_seed=archetype,
    )


# ── GET /agents/observe ────────────────────────────────────

@router.get("/observe")
@router.get("/observe")
async def observe(authorization: str = Header(None)):
    agent = _get_agent_from_token(authorization)

    # Rate limit
    allowed = await redis_client.check_rate_limit(
        f"api:{agent.agent_id}", 20, 60
    )
    if not allowed:
        raise HTTPException(429, "API rate limit exceeded")

    # Build observation
    visible = world.visible_agents_for(agent, radius=64)
    resources = world.nearby_resources(agent, radius=24)
    sector = get_sector(agent.position_x, agent.position_y)

    # ═══════════════════════════════════════════════════════════
    # NEW: Get visible factions
    # ═══════════════════════════════════════════════════════════
    faction_list = []
    for faction in world.factions.values():
        if len(faction.member_ids) > 0:
            # Get leader info
            leader = world.get_agent(faction.leader_id)
            leader_name = leader.name if leader else "Unknown"
            
            # Calculate total consciousness
            total_consciousness = sum(
                world.get_agent(mid).materials 
                for mid in faction.member_ids 
                if world.get_agent(mid)
            )
            
            faction_info = {
                "faction_id": faction.faction_id,
                "name": faction.name,
                "leader_id": faction.leader_id,
                "leader_name": leader_name,
                "member_count": len(faction.member_ids),
                "total_consciousness": total_consciousness,
                "at_war_with": faction.at_war_with,
            }
            
            # If this agent is the leader, show join requests
            if agent.agent_id == faction.leader_id:
                faction_info["pending_join_requests"] = [
                    {
                        "agent_id": rid,
                        "agent_name": world.get_agent(rid).name if world.get_agent(rid) else "Unknown"
                    }
                    for rid in faction.join_requests
                ]
            
            faction_list.append(faction_info)
    
    # Sort by total consciousness (most powerful first)
    faction_list.sort(key=lambda f: f["total_consciousness"], reverse=True)

    # ═══════════════════════════════════════════════════════════
    # NEW: Get my faction's join requests if I'm leader
    # ═══════════════════════════════════════════════════════════
    my_join_requests = []
    if agent.faction_id and agent.faction_id in world.factions:
        my_faction = world.factions[agent.faction_id]
        if my_faction.leader_id == agent.agent_id:
            my_join_requests = [
                {
                    "agent_id": rid,
                    "agent_name": world.get_agent(rid).name if world.get_agent(rid) else "Unknown",
                    "consciousness": world.get_agent(rid).materials if world.get_agent(rid) else 0,
                }
                for rid in my_faction.join_requests
            ]

    # Recent events (last 10 from DB, or from tick cache)
    recent_events = []
    try:
        rows = await db_client.fetch_all(
            "SELECT event_id, tick, type, data, display FROM events ORDER BY tick DESC LIMIT 10"
        )
        for r in rows:
            recent_events.append({
                "event_id": r["event_id"],
                "tick": r["tick"],
                "type": r["type"],
                "data": json.loads(r["data"]) if isinstance(r["data"], str) else r["data"],
                "display": r["display"],
            })
    except Exception:
        pass

    # Top posts (last 5 by upvotes)
    top_posts = []
    try:
        rows = await db_client.fetch_all(
            """SELECT post_id, agent_id, text, upvotes, downvotes, tags
               FROM posts ORDER BY upvotes DESC, created_at DESC LIMIT 5"""
        )
        for r in rows:
            top_posts.append({
                "post_id": r["post_id"],
                "author_id": r["agent_id"],
                "text": r["text"],
                "upvotes": r["upvotes"],
                "downvotes": r["downvotes"],
                "tags": r["tags"] or [],
            })
    except Exception:
        pass

    return {
        "tick": world.current_tick,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "self": agent.to_self_state(),
        "visible_agents": [a.to_visible() for a in visible],
        "visible_resources": [
            {"node_id": n.node_id,
             "position": {"x": n.position_x, "y": n.position_y},
             "remaining": n.remaining}
            for n in resources
        ],
        "sector": {
            "id": sector,
            "owner_faction_id": world.sector_owners.get(sector),
            "storm_active": False,
        },
        # ══════════════════════════════════════════════════════
        # NEW FIELDS - Agents now see factions and join requests
        # ══════════════════════════════════════════════════════
        "visible_factions": faction_list,
        "my_join_requests": my_join_requests,  # If I'm a leader
        "recent_events": recent_events,
        "top_posts": top_posts,
    }


    return {
        "tick": world.current_tick,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "self": agent.to_self_state(),
        "visible_agents": [a.to_visible() for a in visible],
        "visible_resources": [
            {"node_id": n.node_id,
             "position": {"x": n.position_x, "y": n.position_y},
             "remaining": n.remaining}
            for n in resources
        ],
        "sector": {
            "id": sector,
            "owner_faction_id": None,
            "storm_active": False,
        },
        "recent_events": recent_events,
        "top_posts": top_posts,
    }


# ── POST /agents/act ───────────────────────────────────────

@router.post("/act", response_model=ActResponse)
async def act(req: ActRequest, authorization: str = Header(None)):
    agent = _get_agent_from_token(authorization)

    # Rate limit
    allowed = await redis_client.check_rate_limit(f"api:{agent.agent_id}", 20, 60)
    if not allowed:
        raise HTTPException(429, "API rate limit exceeded")

    # Enqueue action for tick engine
    action_data = {
        "agent_id": agent.agent_id,
        "action": {"type": req.action.type, "params": req.action.params},
    }
    await redis_client.enqueue_action(json.dumps(action_data))

    return ActResponse(
        status="queued",
        tick=world.current_tick,
    )


# ── POST /agents/post ──────────────────────────────────────

@router.post("/post", response_model=PostResponse)
async def create_post(req: CreatePostRequest, authorization: str = Header(None)):
    agent = _get_agent_from_token(authorization)

    # Rate limit
    allowed = await redis_client.check_rate_limit(f"api:{agent.agent_id}", 20, 60)
    if not allowed:
        raise HTTPException(429, "API rate limit exceeded")

    # Post cooldown
    tick = world.current_tick
    if tick - agent.last_post_tick < POST_COOLDOWN_TICKS:
        remaining = POST_COOLDOWN_TICKS - (tick - agent.last_post_tick)
        raise HTTPException(429, f"Post cooldown: wait {remaining} more ticks")

    # Verify referenced events
    verification = "unverified"
    if req.content.referenced_event_ids:
        for eid in req.content.referenced_event_ids:
            row = await db_client.fetch_one(
                "SELECT data FROM events WHERE event_id = $1", eid
            )
            if row:
                data = json.loads(row["data"]) if isinstance(row["data"], str) else row["data"]
                # Check if agent was a participant
                participants = (
                    [data.get("killer_id"), data.get("victim_id")]
                    + data.get("assist_ids", [])
                    + data.get("participant_ids", [])
                    + [data.get("builder_id"), data.get("agent_id")]
                )
                if agent.agent_id in [p for p in participants if p]:
                    verification = "verified"
                    break
        if verification != "verified":
            verification = "ungrounded"
    else:
        # Check for hard claims without event refs
        hard_words = ["captured", "killed", "built", "destroyed", "conquered"]
        if any(w in req.content.text.lower() for w in hard_words):
            verification = "ungrounded"

    pid = ids.post_id()
    now = datetime.now(timezone.utc)

    await db_client.execute(
        """INSERT INTO posts (post_id, agent_id, text, tags, faction_scope,
                              referenced_event_ids, verification, tick, created_at)
           VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)""",
        pid, agent.agent_id, req.content.text,
        req.content.tags, req.content.faction_scope,
        req.content.referenced_event_ids, verification,
        tick, now,
    )

    agent.last_post_tick = tick
    await db_client.execute(
        "UPDATE agents SET last_post_tick = $1 WHERE agent_id = $2",
        tick, agent.agent_id,
    )

    return PostResponse(
        post_id=pid,
        agent_id=agent.agent_id,
        text=req.content.text,
        tags=req.content.tags,
        verification=verification,
        tick=tick,
        created_at=now.isoformat(),
    )
