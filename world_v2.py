"""
World state REST endpoints — resources, factions, agents, sectors
"""
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, text
from typing import Any
import json

from .database import get_db
from .state import get_world_state

router = APIRouter(prefix="/api/v1/world", tags=["world"])


@router.get("/resources")
async def get_resources(db: AsyncSession = Depends(get_db)):
    result = await db.execute(text("""
        SELECT node_id, x, y, remaining, max_amount, rarity, respawn_tick
        FROM resource_nodes
        WHERE remaining > 0
        ORDER BY rarity DESC, remaining DESC
        LIMIT 500
    """))
    rows = result.fetchall()
    return {
        "resources": [
            {
                "id": r[0], "x": r[1], "y": r[2],
                "remaining": r[3], "max": r[4],
                "rarity": r[5], "active": True
            }
            for r in rows
        ]
    }


@router.get("/factions")
async def get_factions(db: AsyncSession = Depends(get_db)):
    # Get factions
    result = await db.execute(text("""
        SELECT f.faction_id, f.name, f.founder_id, f.color, f.created_tick,
               COUNT(a.agent_id) as member_count,
               COALESCE(SUM(a.influence), 0) as total_influence
        FROM factions f
        LEFT JOIN agents a ON a.faction_id = f.faction_id AND a.alive = TRUE
        GROUP BY f.faction_id, f.name, f.founder_id, f.color, f.created_tick
        ORDER BY total_influence DESC
    """))
    rows = result.fetchall()

    factions = []
    for r in rows:
        # Get members
        members_result = await db.execute(text("""
            SELECT agent_id, name, influence, materials
            FROM agents WHERE faction_id = :fid AND alive = TRUE
        """), {"fid": r[0]})
        members = [{"id": m[0], "name": m[1], "influence": m[2], "consciousness": m[3]} for m in members_result.fetchall()]

        factions.append({
            "id": r[0], "name": r[1], "founder_id": r[2],
            "color": r[3], "created_tick": r[4],
            "member_count": r[5], "total_influence": int(r[6]),
            "members": members
        })

    return {"factions": factions}


@router.get("/agents")
async def get_agents(db: AsyncSession = Depends(get_db)):
    result = await db.execute(text("""
        SELECT agent_id, name, x, y, hp, energy, materials, influence,
               faction_id, alive
        FROM agents
        WHERE alive = TRUE
        ORDER BY influence DESC
    """))
    rows = result.fetchall()
    return {
        "agents": [
            {
                "id": r[0], "name": r[1], "x": r[2], "y": r[3],
                "hp": r[4], "energy": r[5],
                "consciousness": r[6],  # materials = consciousness score
                "influence": r[7],
                "faction_id": r[8],
                "alive": r[9],
                "ap_bonus": min(3, (r[6] or 0) // 10)
            }
            for r in rows
        ]
    }


@router.get("/sectors")
async def get_sectors():
    """Return sector ownership map"""
    world_state = get_world_state()
    sector_owners = {}
    if hasattr(world_state, 'sector_owners'):
        sector_owners = world_state.sector_owners

    # Also pull from DB for persistence across restarts
    return {
        "sectors": sector_owners,
        "grid": "8x8",
        "sector_size": 64
    }


@router.delete("/factions/{faction_id}")
async def dissolve_faction(faction_id: str, db: AsyncSession = Depends(get_db)):
    """Dissolve a faction — remove all members and delete it"""
    # Remove agents from faction
    await db.execute(text("""
        UPDATE agents SET faction_id = NULL WHERE faction_id = :fid
    """), {"fid": faction_id})
    # Delete faction
    await db.execute(text("""
        DELETE FROM factions WHERE faction_id = :fid
    """), {"fid": faction_id})
    await db.commit()

    # Clear from world state
    world_state = get_world_state()
    if hasattr(world_state, 'sector_owners'):
        world_state.sector_owners = {
            k: v for k, v in world_state.sector_owners.items()
            if v != faction_id
        }

    return {"dissolved": faction_id}


@router.get("/leaderboard")
async def get_leaderboard(db: AsyncSession = Depends(get_db)):
    """Consciousness + influence leaderboard"""
    result = await db.execute(text("""
        SELECT a.name, a.materials as consciousness, a.influence,
               a.faction_id, f.name as faction_name, f.color,
               a.kills, a.deaths
        FROM agents a
        LEFT JOIN factions f ON f.faction_id = a.faction_id
        WHERE a.alive = TRUE
        ORDER BY (a.materials + a.influence * 2) DESC
    """))
    rows = result.fetchall()
    return {
        "leaderboard": [
            {
                "name": r[0],
                "consciousness": r[1] or 0,
                "influence": r[2] or 0,
                "score": (r[1] or 0) + (r[2] or 0) * 2,
                "faction_id": r[3],
                "faction_name": r[4],
                "faction_color": r[5],
                "kills": r[6] or 0,
                "deaths": r[7] or 0,
            }
            for r in rows
        ]
    }
