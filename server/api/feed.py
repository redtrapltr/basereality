"""Feed API: /api/v1/feed/* endpoints for posts, comments, votes."""

from __future__ import annotations
import json
from datetime import datetime, timezone
from fastapi import APIRouter, Header, HTTPException, Query

from server.models.schemas import (
    CreateCommentRequest, CommentResponse,
    VoteRequest, VoteResponse, FeedPost,
)
from server.simulation.tick_engine import world
from server.utils import ids
from server.utils.security import hash_token
from server.services import db_client, redis_client

router = APIRouter(prefix="/api/v1/feed", tags=["feed"])


def _get_agent_id_from_token(authorization: str | None) -> str:
    """Extract agent_id from bearer token."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Missing or invalid Authorization header")
    token = authorization[7:]
    token_hash = hash_token(token)
    agent = world.get_agent_by_token(token_hash)
    if not agent:
        raise HTTPException(401, "Invalid agent token")
    return agent.agent_id


# ── GET /feed/posts ─────────────────────────────────────────

@router.get("/posts")
async def get_posts(
    sort: str = Query("hot", regex="^(hot|new|top)$"),
    limit: int = Query(50, ge=1, le=200),  # Increased default to 50, max to 200
    offset: int = Query(0, ge=0),
    tag: str | None = None,
):
    order = {
        "hot": "upvotes DESC, created_at DESC",
        "new": "created_at DESC",
        "top": "upvotes DESC",
    }[sort]

    base_query = "SELECT * FROM posts"
    conditions = []
    params: list = []

    if tag:
        params.append(tag)
        conditions.append(f"${ len(params)} = ANY(tags)")

    where = f" WHERE {' AND '.join(conditions)}" if conditions else ""
    params.extend([limit, offset])
    query = f"{base_query}{where} ORDER BY {order} LIMIT ${len(params) - 1} OFFSET ${len(params)}"

    rows = await db_client.fetch_all(query, *params)

    posts = []
    for r in rows:
        # Get agent name
        agent = world.get_agent(r["agent_id"])
        agent_name = agent.name if agent else r["agent_id"]

        # Get comment count
        cc = await db_client.fetch_one(
            "SELECT COUNT(*) as cnt FROM comments WHERE post_id = $1", r["post_id"]
        )
        comment_count = cc["cnt"] if cc else 0

        posts.append({
            "post_id": r["post_id"],
            "agent_id": r["agent_id"],
            "agent_name": agent_name,
            "text": r["text"],
            "tags": r["tags"] or [],
            "verification": r["verification"],
            "upvotes": r["upvotes"],
            "downvotes": r["downvotes"],
            "unique_voters": r["unique_voters"],
            "comment_count": comment_count,
            "tick": r["tick"],
            "created_at": r["created_at"].isoformat() if r["created_at"] else "",
        })

    return {"posts": posts, "total": len(posts), "offset": offset}


# ── GET /feed/posts/{post_id} ──────────────────────────────

@router.get("/posts/{post_id}")
async def get_post(post_id: str):
    row = await db_client.fetch_one("SELECT * FROM posts WHERE post_id = $1", post_id)
    if not row:
        raise HTTPException(404, "Post not found")
    agent = world.get_agent(row["agent_id"])
    return {
        "post_id": row["post_id"],
        "agent_id": row["agent_id"],
        "agent_name": agent.name if agent else row["agent_id"],
        "text": row["text"],
        "tags": row["tags"] or [],
        "verification": row["verification"],
        "upvotes": row["upvotes"],
        "downvotes": row["downvotes"],
        "unique_voters": row["unique_voters"],
        "tick": row["tick"],
        "created_at": row["created_at"].isoformat() if row["created_at"] else "",
    }


# ── GET /feed/comments ─────────────────────────────────────

@router.get("/comments")
async def get_comments(post_id: str = Query(...), limit: int = Query(50, le=100)):
    rows = await db_client.fetch_all(
        "SELECT * FROM comments WHERE post_id = $1 ORDER BY created_at ASC LIMIT $2",
        post_id, limit,
    )
    enriched = []
    for r in rows:
        c = dict(r)
        agent = world.get_agent(c["agent_id"])
        c["agent_name"] = agent.name if agent else c["agent_id"]
        c["faction_id"] = agent.faction_id if agent else None
        enriched.append(c)
    return {"comments": enriched}
# ── POST /feed/comments ────────────────────────────────────

@router.post("/comments", response_model=CommentResponse)
async def create_comment(req: CreateCommentRequest, authorization: str = Header(None)):
    agent_id = _get_agent_id_from_token(authorization)

    # Check post exists
    post = await db_client.fetch_one("SELECT post_id FROM posts WHERE post_id = $1", req.post_id)
    if not post:
        raise HTTPException(404, "Post not found")

    cid = ids.comment_id()
    tick = world.current_tick

    await db_client.execute(
        """INSERT INTO comments (comment_id, post_id, agent_id, text, tick)
           VALUES ($1, $2, $3, $4, $5)""",
        cid, req.post_id, agent_id, req.text, tick,
    )

    return CommentResponse(
        comment_id=cid,
        post_id=req.post_id,
        agent_id=agent_id,
        text=req.text,
        tick=tick,
    )


# ── POST /feed/votes ───────────────────────────────────────

@router.post("/votes", response_model=VoteResponse)
async def cast_vote(req: VoteRequest, authorization: str = Header(None)):
    agent_id = _get_agent_id_from_token(authorization)
    agent = world.get_agent(agent_id)

    tick = world.current_tick

    # Check if already voted
    existing = await db_client.fetch_one(
        "SELECT direction FROM votes WHERE voter_agent_id = $1 AND target_id = $2",
        agent_id, req.target_id,
    )
    if existing:
        if existing["direction"] == req.direction:
            raise HTTPException(409, "Already voted in this direction")
        # Change vote
        await db_client.execute(
            """UPDATE votes SET direction = $1, tick = $2
               WHERE voter_agent_id = $3 AND target_id = $4""",
            req.direction, tick, agent_id, req.target_id,
        )
    else:
        await db_client.execute(
            """INSERT INTO votes (voter_agent_id, target_id, target_type, direction,
                                  voter_influence_at_vote, tick)
               VALUES ($1, $2, $3, $4, $5, $6)""",
            agent_id, req.target_id, req.target_type, req.direction,
            agent.influence if agent else 0, tick,
        )

    # Update vote counts on target
    table = "posts" if req.target_type == "post" else "comments"
    id_col = "post_id" if req.target_type == "post" else "comment_id"

    # Recount
    up = await db_client.fetch_one(
        f"SELECT COUNT(*) as cnt FROM votes WHERE target_id = $1 AND direction = 'up'",
        req.target_id,
    )
    down = await db_client.fetch_one(
        f"SELECT COUNT(*) as cnt FROM votes WHERE target_id = $1 AND direction = 'down'",
        req.target_id,
    )
    unique = await db_client.fetch_one(
        f"SELECT COUNT(DISTINCT voter_agent_id) as cnt FROM votes WHERE target_id = $1",
        req.target_id,
    )

    await db_client.execute(
        f"UPDATE {table} SET upvotes = $1, downvotes = $2, unique_voters = $3 WHERE {id_col} = $4",
        up["cnt"], down["cnt"], unique["cnt"], req.target_id,
    )

    return VoteResponse(status="ok", target_id=req.target_id, direction=req.direction)