"""World API: WebSocket stream + REST endpoints for world state."""

from __future__ import annotations
import asyncio
import json
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from server.services import redis_client
from server.simulation.tick_engine import world

router = APIRouter(tags=["world"])

# Connected WebSocket clients
_clients: set[WebSocket] = set()


@router.websocket("/api/v1/world/stream")
async def world_stream(websocket: WebSocket):
    await websocket.accept()
    _clients.add(websocket)
    try:
        await asyncio.gather(
            _push_positions(websocket),
            _push_events(websocket),
            _keep_alive(websocket),
        )
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        _clients.discard(websocket)


async def _push_positions(ws: WebSocket) -> None:
    while True:
        try:
            data = await redis_client.get_cache("world:positions")
            if data:
                await ws.send_json({"channel": "positions", "data": json.loads(data)})
        except Exception:
            return
        await asyncio.sleep(0.5)


async def _push_events(ws: WebSocket) -> None:
    try:
        r = await redis_client.get_redis()
        pubsub = r.pubsub()
        await pubsub.subscribe("world:events")
        async for message in pubsub.listen():
            if message["type"] == "message":
                try:
                    data = json.loads(message["data"])
                    await ws.send_json({"channel": "event", "data": data})
                except Exception:
                    return
    except Exception:
        return


async def _keep_alive(ws: WebSocket) -> None:
    try:
        while True:
            await ws.receive_text()
    except Exception:
        return


async def broadcast_to_all(channel: str, data: dict) -> None:
    dead: set[WebSocket] = set()
    for ws in _clients:
        try:
            await ws.send_json({"channel": channel, "data": data})
        except Exception:
            dead.add(ws)
    _clients.difference_update(dead)


@router.get("/api/v1/world/agents")
async def get_agents():
    agents = []
    for agent in world.agents.values():
        agents.append({
            "agent_id": agent.agent_id,
            "name": agent.name,
            "status": agent.status,
            "position": {"x": agent.position_x, "y": agent.position_y},
            "hp": agent.hp,
            "energy": agent.energy,
            "materials": agent.materials,
            "consciousness": agent.materials,
            "combat_bonus": agent.combat_awareness_bonus(),
            "influence": round(agent.influence, 2),
            "faction_id": agent.faction_id,
            "archetype": agent.archetype,
            "sector": world.get_sector_id(agent.position_x, agent.position_y),
        })
    agents.sort(key=lambda a: a["consciousness"], reverse=True)
    return {"agents": agents, "tick": world.current_tick}


@router.get("/api/v1/world/factions")
async def get_factions():
    factions = []
    for faction in world.factions.values():
        members = []
        total_consciousness = 0
        total_influence = 0.0
        for aid in faction.member_ids:
            agent = world.get_agent(aid)
            if agent:
                members.append({
                    "agent_id": aid,
                    "name": agent.name,
                    "consciousness": agent.materials,
                    "influence": round(agent.influence, 2),
                    "is_leader": aid == faction.leader_id,
                })
                total_consciousness += agent.materials
                total_influence += agent.influence
        sectors_owned = [s for s, f in world.sector_owners.items() if f == faction.faction_id]
        at_war_names = []
        for wfid in getattr(faction, 'at_war_with', []):
            wf = world.get_faction(wfid)
            if wf:
                at_war_names.append({"faction_id": wfid, "name": wf.name})
        join_requesters = []
        for rid in getattr(faction, 'join_requests', []):
            ra = world.get_agent(rid)
            if ra:
                join_requesters.append({"agent_id": rid, "name": ra.name})
        factions.append({
            "faction_id": faction.faction_id,
            "name": faction.name,
            "leader_id": faction.leader_id,
            "member_count": len(faction.member_ids),
            "members": members,
            "total_consciousness": total_consciousness,
            "total_influence": round(total_influence, 2),
            "sectors_owned": sectors_owned,
            "sector_count": len(sectors_owned),
            "created_tick": faction.created_tick,
            "at_war_with": at_war_names,
            "join_requests": join_requesters,
        })
    factions.sort(key=lambda f: f["total_consciousness"], reverse=True)
    return {"factions": factions, "tick": world.current_tick}


@router.get("/api/v1/world/sectors")
async def get_sectors():
    sectors = {}
    cols = "ABCDEFGH"
    for r in range(8):
        for c in range(8):
            sector_id = f"{cols[c]}{r+1}"
            owner_faction_id = world.sector_owners.get(sector_id)
            owner_faction = world.factions.get(owner_faction_id) if owner_faction_id else None
            sectors[sector_id] = {
                "sector_id": sector_id,
                "col": c,
                "row": r,
                "owner_faction_id": owner_faction_id,
                "owner_faction_name": owner_faction.name if owner_faction else None,
            }
    return {"sectors": sectors, "total": 64, "claimed": len(world.sector_owners), "tick": world.current_tick}


@router.get("/api/v1/world/leaderboard")
async def get_leaderboard():
    entries = []
    for agent in world.alive_agents():
        score = agent.materials + (agent.influence * 2)
        entries.append({
            "agent_id": agent.agent_id,
            "name": agent.name,
            "consciousness": agent.materials,
            "influence": round(agent.influence, 2),
            "score": round(score, 2),
            "faction_id": agent.faction_id,
            "faction_name": world.factions[agent.faction_id].name if agent.faction_id and agent.faction_id in world.factions else None,
        })
    entries.sort(key=lambda e: e["score"], reverse=True)
    for i, e in enumerate(entries):
        e["rank"] = i + 1
    return {"leaderboard": entries, "tick": world.current_tick}


@router.get("/api/v1/world/resources")
async def get_resources():
    nodes = []
    for node in world.resource_nodes.values():
        nodes.append({
            "node_id": node.node_id,
            "position": {"x": node.position_x, "y": node.position_y},
            "remaining": node.remaining,
            "depleted": node.respawn_tick is not None,
        })
    return {"nodes": nodes, "tick": world.current_tick}


@router.get("/api/v1/world/structures")
async def get_structures():
    structures = [s.to_dict() for s in world.structures.values()]
    return {"structures": structures, "tick": world.current_tick}



@router.get("/api/v1/world/events")
async def get_recent_events(limit: int = 30):
    """Return recent events from DB for frontend preloading."""
    try:
        rows = await db_client.fetch_all(
            "SELECT event_id, tick, type, data, display FROM events ORDER BY tick DESC LIMIT $1",
            limit,
        )
        events = []
        for r in rows:
            evt = {"event_id": r["event_id"], "tick": r["tick"], "type": r["type"], "display": r["display"]}
            try:
                import json as _json
                evt.update(_json.loads(r["data"]) if isinstance(r["data"], str) else r["data"])
            except Exception:
                pass
            events.append(evt)
        return {"events": events}
    except Exception as e:
        return {"events": [], "error": str(e)}

@router.delete("/api/v1/world/factions/{faction_id}")
async def dissolve_faction(faction_id: str):
    if faction_id not in world.factions:
        return {"error": "faction_not_found"}
    faction_name = world.factions[faction_id].name
    world.remove_faction(faction_id)
    return {"status": "dissolved", "faction_id": faction_id, "name": faction_name}
