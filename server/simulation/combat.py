"""Combat: death resolution, kill attribution, respawn."""

from __future__ import annotations
from server.simulation.state import WorldState, Agent
from server.utils.ids import event_id
from server.utils.math import get_sector, kill_reward
from server.config import (
    RESPAWN_COOLDOWN, DEATH_INFLUENCE_PENALTY, MAX_HP, MAX_ENERGY,
)
import random


def resolve_deaths(state: WorldState, tick: int) -> list[dict]:
    """Check all agents for HP <= 0, process death."""
    events = []
    for agent in list(state.agents.values()):
        if agent.status != "alive" or agent.hp > 0:
            continue

        # Find killer (last attacker this tick)
        attackers = state._attacks_this_tick.get(agent.agent_id, [])
        killer_id = attackers[-1] if attackers else None
        assist_ids = [a for a in attackers if a != killer_id] if killer_id else []

        killer = state.get_agent(killer_id) if killer_id else None

        # Drop materials
        dropped = agent.materials // 2
        agent.materials -= dropped
        # (In full version: scatter dropped materials to adjacent cells)

        # Influence penalty
        loss = max(1, int(agent.influence * DEATH_INFLUENCE_PENALTY))
        agent.influence = max(0, agent.influence - loss)

        # Kill reward
        reward = 0
        if killer:
            reward = kill_reward(agent.influence + loss)  # use pre-death influence
            killer.influence += reward
            killer.last_action_tick = tick

            # Assist rewards (half)
            for aid in assist_ids:
                assist = state.get_agent(aid)
                if assist:
                    assist.influence += max(1, reward // 2)

        # Set agent as dead/respawning
        agent.status = "respawning"
        agent.hp = 0
        agent.respawn_tick = tick + RESPAWN_COOLDOWN

        evt = {
            "event_id": event_id(),
            "tick": tick,
            "type": "agent_killed",
            "data": {
                "killer_id": killer_id,
                "killer_name": killer.name if killer else None,
                "assist_ids": assist_ids,
                "victim_id": agent.agent_id,
                "victim_name": agent.name,
                "killer_faction": killer.faction_id if killer else None,
                "victim_faction": agent.faction_id,
                "sector": get_sector(agent.position_x, agent.position_y),
                "influence_gained": reward,
                "influence_lost": loss,
                "materials_dropped": dropped,
            },
            "display": (
                f"⚔️ {killer.name if killer else '???'} killed "
                f"{agent.name} in {get_sector(agent.position_x, agent.position_y)}"
            ),
        }
        events.append(evt)

    return events


def process_respawns(state: WorldState, tick: int) -> list[dict]:
    """Respawn agents whose cooldown expired."""
    events = []
    for agent in state.agents.values():
        if agent.status != "respawning":
            continue
        if agent.respawn_tick is not None and tick >= agent.respawn_tick:
            x, y = state.random_spawn_position()
            agent.position_x = x
            agent.position_y = y
            agent.hp = MAX_HP
            agent.energy = MAX_ENERGY
            agent.materials = 0
            agent.status = "alive"
            agent.respawn_tick = None
            agent.cooldowns.clear()

            events.append({
                "event_id": event_id(),
                "tick": tick,
                "type": "agent_respawned",
                "data": {
                    "agent_id": agent.agent_id,
                    "agent_name": agent.name,
                    "position": {"x": x, "y": y},
                    "sector": get_sector(x, y),
                },
                "display": f"🔄 {agent.name} respawned in {get_sector(x, y)}",
            })
    return events
