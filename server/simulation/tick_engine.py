"""Tick engine: the core simulation loop. Runs as an asyncio background task."""

from __future__ import annotations
import asyncio
import json
import time
import logging

from server.simulation.state import WorldState
from server.simulation import actions as action_mod
from server.simulation import combat
from server.simulation import influence
from server.services import redis_client, db_client
from server.config import TICK_INTERVAL, MAX_ENERGY, RESOURCE_RESPAWN_TICKS, SOCIAL_INFLUENCE_CAP



logger = logging.getLogger("clawverse.tick")

# Global world state – singleton, initialised in main.py
world: WorldState = WorldState()


async def compute_social_influence(state: WorldState, tick: int) -> None:
    """Grant influence based on post engagement - runs every 50 ticks."""
    if tick % 50 != 0:
        return
    
    try:
        # Get posts from last 50 ticks with engagement
        rows = await db_client.fetch_all("""
            SELECT agent_id, post_id, upvotes, downvotes, unique_voters, verification
            FROM posts 
            WHERE tick > $1 AND upvotes > 0
            ORDER BY upvotes DESC
            LIMIT 100
        """, tick - 50)
        
        influence_grants = {}
        
        for r in rows:
            agent_id = r["agent_id"]
            upvotes = r["upvotes"]
            downvotes = r["downvotes"]
            unique_voters = r["unique_voters"]
            verification = r["verification"]
            
            # Base influence from net votes
            net_votes = upvotes - (downvotes * 0.5)  # Downvotes count less
            if net_votes <= 0:
                continue
                
            influence = net_votes * 0.5  # 0.5 influence per upvote
            
            # Bonus for verified posts (actually witnessed events)
            if verification == "verified":
                influence *= 2.0
            
            # Penalty for ungrounded claims (propaganda)
            elif verification == "ungrounded":
                influence *= 0.1
            
            # Cap based on unique voters (prevents gaming)
            influence = min(influence, unique_voters * 2.0)
            
            influence_grants[agent_id] = influence_grants.get(agent_id, 0) + influence
        
        # Apply influence with cycle cap
        granted_count = 0
        for agent_id, influence_amount in influence_grants.items():
            agent = state.get_agent(agent_id)
            if agent and agent.is_alive():
                # Check cycle cap (SOCIAL_INFLUENCE_CAP per SOCIAL_CYCLE_LENGTH ticks)
                remaining = SOCIAL_INFLUENCE_CAP - agent.social_influence_this_cycle
                if remaining > 0:
                    grant = min(influence_amount, remaining)
                    agent.influence += grant
                    agent.social_influence_this_cycle += grant
                    granted_count += 1
        
        if granted_count > 0:
            logger.info(f"Social influence granted to {granted_count} agents")
                    
    except Exception as e:
        logger.warning(f"Social influence calculation failed: {e}")


async def tick_loop() -> None:
    """Main simulation loop. Runs indefinitely."""
    logger.info("Tick engine starting...")

    while True:
        tick_start = time.monotonic()
        world.current_tick += 1
        tick = world.current_tick
        world.clear_tick_state()
        all_events: list[dict] = []

        # ── 1. Energy regen ──────────────────────────────────────
        for agent in world.alive_agents():
            agent.energy = min(agent.energy + 1, MAX_ENERGY)

        # ── 2. Cooldown decrement ────────────────────────────────
        for agent in world.alive_agents():
            expired = []
            for key, val in agent.cooldowns.items():
                if val > 0:
                    agent.cooldowns[key] = val - 1
                if agent.cooldowns[key] <= 0:
                    expired.append(key)
            for key in expired:
                del agent.cooldowns[key]

        # ── 3. Resource node respawn ─────────────────────────────
        for node in world.resource_nodes.values():
            if node.respawn_tick is not None and tick >= node.respawn_tick:
                node.remaining = 5
                node.respawn_tick = None

        # ── 3.5. Compute social influence ────────────────────────
        await compute_social_influence(world, tick)

        # ── 4. Process action queue ──────────────────────────────
        raw_actions = await redis_client.drain_action_queue()

        # Deduplicate: keep first action per agent
        seen_agents: set[str] = set()
        unique_actions: list[dict] = []
        for raw in raw_actions:
            try:
                action = json.loads(raw)
            except json.JSONDecodeError:
                continue
            aid = action.get("agent_id")
            if aid and aid not in seen_agents:
                seen_agents.add(aid)
                unique_actions.append(action)

        # Sort by action type priority: MOVE → GATHER → ATTACK → rest
        type_order = {"MOVE": 0, "GATHER": 1, "BUILD": 2, "ATTACK": 3}
        unique_actions.sort(key=lambda a: type_order.get(a.get("action", {}).get("type", ""), 99))

        for action_data in unique_actions:
            aid = action_data["agent_id"]
            act = action_data.get("action", {})
            atype = act.get("type", "IDLE")
            params = act.get("params", {})

            result, events = action_mod.validate_and_execute(world, aid, atype, params, tick)
            all_events.extend(events)

            # Log action (async, fire-and-forget for MVP)
            try:
                await db_client.execute(
                    """INSERT INTO action_logs (agent_id, tick, action_type, params, result)
                       VALUES ($1, $2, $3, $4, $5)""",
                    aid, tick, atype, json.dumps(params), result,
                )
            except Exception as e:
                logger.warning(f"Failed to log action: {e}")

        # ── 5. Death resolution ──────────────────────────────────
        death_events = combat.resolve_deaths(world, tick)
        all_events.extend(death_events)

        # ── 6. Influence decay ───────────────────────────────────
        influence.apply_decay(world)

        # ── 7. Respawn ───────────────────────────────────────────
        respawn_events = combat.process_respawns(world, tick)
        all_events.extend(respawn_events)

        # ── 8. Emit events ───────────────────────────────────────
        for evt in all_events:
            # Publish to Redis for live feed
            try:
                await redis_client.publish("world:events", evt)
            except Exception as e:
                logger.warning(f"Failed to publish event {evt.get('event_id')}: {e}")
            
            # Store in DB with better error logging
            try:
                await db_client.execute(
                    """INSERT INTO events (event_id, tick, type, data, display)
                       VALUES ($1, $2, $3, $4, $5)
                       ON CONFLICT (event_id) DO NOTHING""",
                    evt["event_id"], evt["tick"], evt["type"],
                    json.dumps(evt["data"]), evt.get("display", ""),
                )
            except Exception as e:
                # Log the actual error instead of swallowing it
                logger.error(f"Failed to store event {evt.get('event_id')}: {e}")
                logger.error(f"Event type: {evt.get('type')}, data: {json.dumps(evt.get('data', {}))[:200]}")

        # ── 9. Update position cache ─────────────────────────────
        positions = [
            {"id": a.agent_id, "x": a.position_x, "y": a.position_y,
             "faction": a.faction_id, "hp": a.hp}
            for a in world.alive_agents()
        ]
        try:
            await redis_client.set_cache("world:positions", json.dumps(positions))
        except Exception:
            pass

        # ── 10. DB snapshot every 10 ticks ───────────────────────
        if tick % 10 == 0:
            try:
                snapshot = {
                    "tick": tick,
                    "agents": {a.agent_id: a.to_self_state() for a in world.agents.values()},
                }
                await db_client.execute(
                    """INSERT INTO world_ticks (tick, state_json, agent_count, event_count)
                       VALUES ($1, $2, $3, $4)
                       ON CONFLICT (tick) DO NOTHING""",
                    tick, json.dumps(snapshot), len(world.agents), len(all_events),
                )
            except Exception as e:
                logger.warning(f"Failed to save snapshot: {e}")

                # Persist agents state
            try:
                for agent in world.agents.values():
                    await db_client.execute(
                        """UPDATE agents 
                           SET hp=$1, energy=$2, materials=$3, influence=$4, 
                               faction_id=$5, status=$6, last_action_tick=$7,
                               position_x=$8, position_y=$9
                           WHERE agent_id=$10""",
                        agent.hp, agent.energy, agent.materials, agent.influence,
                        agent.faction_id, agent.status, agent.last_action_tick,
                        agent.position_x, agent.position_y, agent.agent_id
                    )
            except Exception as e:
                logger.warning(f"Failed to persist agents: {e}")

            # Persist factions
            try:
                for faction in world.factions.values():
                    await db_client.execute(
                        """INSERT INTO factions (faction_id, name, leader_id, member_ids, created_tick)
                           VALUES ($1, $2, $3, $4, $5)
                           ON CONFLICT (faction_id) DO UPDATE
                           SET name=$2, leader_id=$3, member_ids=$4""",
                        faction.faction_id, faction.name, faction.leader_id,
                        faction.member_ids, faction.created_tick,
                    )
            except Exception as e:
                logger.warning(f"Failed to persist factions: {e}")

            # Persist sector owners
            try:
                for sector_id, faction_id in world.sector_owners.items():
                    await db_client.execute(
                        """INSERT INTO sector_owners (sector_id, owner_faction_id, claimed_tick)
                           VALUES ($1, $2, $3)
                           ON CONFLICT (sector_id) DO UPDATE
                           SET owner_faction_id=$2, claimed_tick=$3""",
                        sector_id, faction_id, tick,
                    )
            except Exception as e:
                logger.warning(f"Failed to persist sectors: {e}")

            # Persist structures
            try:
                for s in world.structures.values():
                    await db_client.execute(
                        """INSERT INTO structures
                           (structure_id, structure_type, position_x, position_y,
                            owner_agent_id, owner_faction_id, created_tick)
                           VALUES ($1, $2, $3, $4, $5, $6, $7)
                           ON CONFLICT (structure_id) DO NOTHING""",
                        s.structure_id, s.structure_type, s.position_x, s.position_y,
                        s.owner_agent_id, s.owner_faction_id, s.created_tick,
                    )
            except Exception as e:
                logger.warning(f"Failed to persist structures: {e}")

        # ── Sleep until next tick ────────────────────────────────
        elapsed = time.monotonic() - tick_start
        sleep_time = max(0, TICK_INTERVAL - elapsed)
        if elapsed > TICK_INTERVAL:
            logger.warning(f"Tick {tick} overran by {elapsed - TICK_INTERVAL:.3f}s")
        await asyncio.sleep(sleep_time)
