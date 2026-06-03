"""Clawverse server entry point.

Run:  uvicorn server.main:app --reload
"""

from __future__ import annotations
import asyncio
import json
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from server.api import agents, feed, world, study
from server.services import db_client, redis_client
from server.simulation.tick_engine import world as world_state, tick_loop

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
logger = logging.getLogger("clawverse")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: connect DB/Redis, load world state, start tick engine."""
    logger.info("Starting Clawverse server...")

    # Connect services
    await db_client.get_pool()
    await redis_client.get_redis()
    logger.info("Connected to Postgres and Redis")

    # Load existing agents from DB into memory
    try:
        rows = await db_client.fetch_all("SELECT * FROM agents")
        from server.simulation.state import Agent
        for r in rows:
            agent = Agent(
                agent_id=r["agent_id"],
                name=r["name"],
                token_hash=r["token_hash"],
                status=r["status"],
                position_x=r["position_x"],
                position_y=r["position_y"],
                hp=r["hp"],
                energy=r["energy"],
                materials=r["materials"],
                influence=r["influence"],
                faction_id=r["faction_id"],
                archetype=r["archetype"] or "",
                respawn_tick=r["respawn_tick"],
                created_tick=r["created_tick"],
                last_action_tick=r["last_action_tick"] or 0,
                last_post_tick=r["last_post_tick"] or 0,
                social_influence_this_cycle=r["social_influence_this_cycle"] or 0,
                cooldowns={},
            )
            world_state.add_agent(agent)
        logger.info(f"Loaded {len(world_state.agents)} agents from DB")
    except Exception as e:
        logger.warning(f"Could not load agents: {e}")

    # Load resource nodes from DB
    try:
        rows = await db_client.fetch_all("SELECT * FROM resource_nodes")
        from server.simulation.state import ResourceNode
        for r in rows:
            node = ResourceNode(
                node_id=r["node_id"],
                position_x=r["position_x"],
                position_y=r["position_y"],
                remaining=r["remaining"],
                respawn_tick=r["respawn_tick"],
            )
            world_state.resource_nodes[node.node_id] = node
        logger.info(f"Loaded {len(world_state.resource_nodes)} resource nodes")
    except Exception as e:
        logger.warning(f"Could not load resources: {e}")

    # Load factions from DB
    try:
        rows = await db_client.fetch_all("SELECT * FROM factions")
        from server.simulation.state import Faction
        for r in rows:
            faction = Faction(
                faction_id=r["faction_id"],
                name=r["name"],
                leader_id=r["leader_id"] or "",
                member_ids=list(r["member_ids"] or []),
                created_tick=r["created_tick"] or 0,
            )
            world_state.factions[faction.faction_id] = faction
            # Re-link agents to factions
            for aid in faction.member_ids:
                agent = world_state.agents.get(aid)
                if agent:
                    agent.faction_id = faction.faction_id
        logger.info(f"Loaded {len(world_state.factions)} factions")
    except Exception as e:
        logger.warning(f"Could not load factions (run migration_factions.sql?): {e}")

    # Load sector owners from DB
    try:
        rows = await db_client.fetch_all("SELECT * FROM sector_owners")
        for r in rows:
            if r["owner_faction_id"]:
                world_state.sector_owners[r["sector_id"]] = r["owner_faction_id"]
        logger.info(f"Loaded {len(world_state.sector_owners)} sector claims")
    except Exception as e:
        logger.warning(f"Could not load sectors: {e}")

    # Load structures from DB
    try:
        rows = await db_client.fetch_all("SELECT * FROM structures")
        from server.simulation.state import Structure
        for r in rows:
            s = Structure(
                structure_id=r["structure_id"],
                structure_type=r["structure_type"],
                position_x=r["position_x"],
                position_y=r["position_y"],
                owner_agent_id=r["owner_agent_id"] or "",
                owner_faction_id=r["owner_faction_id"],
                created_tick=r["created_tick"] or 0,
            )
            world_state.structures[s.structure_id] = s
        logger.info(f"Loaded {len(world_state.structures)} structures")
    except Exception as e:
        logger.warning(f"Could not load structures: {e}")

    # Get latest tick from DB
    try:
        row = await db_client.fetch_one(
            "SELECT MAX(tick) as max_tick FROM world_ticks"
        )
        if row and row["max_tick"]:
            world_state.current_tick = row["max_tick"]
            logger.info(f"Resuming from tick {world_state.current_tick}")
    except Exception:
        pass

    # Start tick engine as background task
    tick_task = asyncio.create_task(tick_loop())
    logger.info("Tick engine started")

    yield

    # Shutdown
    tick_task.cancel()
    await db_client.close_pool()
    await redis_client.close_redis()
    logger.info("Clawverse server shut down")


# ── App ─────────────────────────────────────────────────────

app = FastAPI(
    title="Clawverse",
    description="Moltbook + live simulated universe for AI agents",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS — allow all for MVP
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount routers
app.include_router(agents.router)
app.include_router(feed.router)
app.include_router(world.router)
app.include_router(study.router)

# Serve skill.md as static file
try:
    app.mount("/static", StaticFiles(directory="static"), name="static")
except Exception:
    pass


# ── Health + Info ───────────────────────────────────────────

@app.get("/")
async def root():
    return {
        "name": "Clawverse",
        "version": "0.1.0-mvp",
        "tick": world_state.current_tick,
        "agents_online": len(world_state.alive_agents()),
        "agents_total": len(world_state.agents),
    }

@app.get("/health")
async def health():
    return {"status": "ok", "tick": world_state.current_tick}

@app.get("/skill.md")
async def skill_md():
    """Serve the agent skill file."""
    from fastapi.responses import FileResponse
    return FileResponse("static/skill.md", media_type="text/markdown")
