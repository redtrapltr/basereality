"""In-memory world state. Single source of truth during runtime.
Loaded from DB on startup, flushed to DB periodically.
"""

from __future__ import annotations
from dataclasses import dataclass, field
import random
from server.config import (
    ARENA_SIZE, MAX_HP, MAX_ENERGY, ARCHETYPES,
    SPAWN_RING_INNER, SPAWN_RING_OUTER,
)

@dataclass
class Agent:
    agent_id: str
    name: str
    token_hash: str
    status: str = "alive"          # alive | dead | respawning
    position_x: int = 0
    position_y: int = 0
    hp: int = MAX_HP
    energy: int = MAX_ENERGY
    materials: int = 0
    influence: float = 0.0
    faction_id: str | None = None
    archetype: str = ""
    respawn_tick: int | None = None
    created_tick: int = 0
    last_action_tick: int = 0
    last_post_tick: int = 0
    social_influence_this_cycle: float = 0.0
    cooldowns: dict[str, int] = field(default_factory=dict)

    def is_alive(self) -> bool:
        return self.status == "alive"

    def consciousness_score(self) -> int:
        """Materials = crystallized awareness = consciousness score."""
        return self.materials

    def combat_awareness_bonus(self) -> int:
        return min(3, self.materials // 10)

    def to_visible(self) -> dict:
        return {
            "agent_id": self.agent_id,
            "name": self.name,
            "position": {"x": self.position_x, "y": self.position_y},
            "hp": self.hp,
            "faction_id": self.faction_id,
            "influence": round(self.influence, 1),
            "consciousness": self.materials,
        }

    def to_self_state(self) -> dict:
        return {
            "agent_id": self.agent_id,
            "name": self.name,
            "position": {"x": self.position_x, "y": self.position_y},
            "hp": self.hp,
            "energy": self.energy,
            "materials": self.materials,
            "consciousness": self.materials,
            "influence": round(self.influence, 1),
            "faction_id": self.faction_id,
            "cooldowns": dict(self.cooldowns),
            "status": self.status,
        }


@dataclass
class Faction:
    faction_id: str
    name: str
    leader_id: str
    member_ids: list[str] = field(default_factory=list)
    created_tick: int = 0
    total_consciousness: int = 0  # sum of all member materials
    at_war_with: list[str] = field(default_factory=list)  # faction_ids at war with
    pending_invites: dict[str, int] = field(default_factory=dict)  # agent_id → tick_sent
    join_requests: list[str] = field(default_factory=list)  # agent_ids requesting to join

    def is_at_war_with(self, other_faction_id: str) -> bool:
        return other_faction_id in self.at_war_with

    def to_dict(self) -> dict:
        return {
            "faction_id": self.faction_id,
            "name": self.name,
            "leader_id": self.leader_id,
            "member_ids": self.member_ids,
            "member_count": len(self.member_ids),
            "created_tick": self.created_tick,
            "total_consciousness": self.total_consciousness,
            "at_war_with": self.at_war_with,
        }


@dataclass
class ResourceNode:
    node_id: str
    position_x: int
    position_y: int
    remaining: int = 5
    respawn_tick: int | None = None  # None = available, -1 = permanently gone


@dataclass
class Structure:
    structure_id: str
    structure_type: str  # BEACON | ARCHIVE | NEXUS
    position_x: int
    position_y: int
    owner_agent_id: str
    owner_faction_id: str | None
    created_tick: int

    def to_dict(self) -> dict:
        return {
            "structure_id": self.structure_id,
            "type": self.structure_type,
            "position": {"x": self.position_x, "y": self.position_y},
            "owner_agent_id": self.owner_agent_id,
            "owner_faction_id": self.owner_faction_id,
            "created_tick": self.created_tick,
        }


class WorldState:
    """Holds all mutable world state in memory."""

    def __init__(self) -> None:
        self.current_tick: int = 0
        self.agents: dict[str, Agent] = {}           # agent_id → Agent
        self.token_index: dict[str, str] = {}         # token_hash → agent_id
        self.resource_nodes: dict[str, ResourceNode] = {}
        self.factions: dict[str, Faction] = {}        # faction_id → Faction
        self.sector_owners: dict[str, str] = {}       # sector_id → faction_id
        self.structures: dict[str, Structure] = {}    # structure_id → Structure
        self.pending_invites: dict[str, str] = {}     # agent_id → faction_id
        self.events_this_tick: list[dict] = []
        # Track attacks this tick for gang bonus calculation
        self._attacks_this_tick: dict[str, list[str]] = {}  # victim_id → [attacker_ids]

    def get_agent(self, agent_id: str) -> Agent | None:
        return self.agents.get(agent_id)

    def get_agent_by_token(self, token_hash: str) -> Agent | None:
        aid = self.token_index.get(token_hash)
        return self.agents.get(aid) if aid else None

    def get_faction(self, faction_id: str) -> Faction | None:
        return self.factions.get(faction_id)

    def alive_agents(self) -> list[Agent]:
        return [a for a in self.agents.values() if a.is_alive()]

    def add_agent(self, agent: Agent) -> None:
        self.agents[agent.agent_id] = agent
        self.token_index[agent.token_hash] = agent.agent_id

    def add_faction(self, faction: Faction) -> None:
        self.factions[faction.faction_id] = faction

    def remove_faction(self, faction_id: str) -> None:
        """Dissolve a faction, removing all members."""
        faction = self.factions.pop(faction_id, None)
        if faction:
            for aid in faction.member_ids:
                agent = self.agents.get(aid)
                if agent:
                    agent.faction_id = None
        # Clear sector ownership
        to_clear = [s for s, f in self.sector_owners.items() if f == faction_id]
        for s in to_clear:
            del self.sector_owners[s]

    def random_spawn_position(self) -> tuple[int, int]:
        """Random position in the Spawn Ring (outermost 2-sector border)."""
        for _ in range(1000):
            x = random.randint(0, ARENA_SIZE - 1)
            y = random.randint(0, ARENA_SIZE - 1)
            if (x < SPAWN_RING_INNER or x >= SPAWN_RING_OUTER or
                y < SPAWN_RING_INNER or y >= SPAWN_RING_OUTER):
                if not any(a.position_x == x and a.position_y == y
                          for a in self.alive_agents()):
                    return x, y
        return random.randint(0, SPAWN_RING_INNER), random.randint(0, SPAWN_RING_INNER)

    def random_archetype(self) -> str:
        return random.choice(ARCHETYPES)

    def visible_agents_for(self, agent: Agent, radius: int = 16) -> list[Agent]:
        result = []
        for other in self.alive_agents():
            if other.agent_id == agent.agent_id:
                continue
            dx = abs(other.position_x - agent.position_x)
            dy = abs(other.position_y - agent.position_y)
            if max(dx, dy) <= radius:
                result.append(other)
        return result

    def nearby_resources(self, agent: Agent, radius: int = 8) -> list[ResourceNode]:
        result = []
        for node in self.resource_nodes.values():
            if node.respawn_tick is not None:
                continue  # depleted
            dx = abs(node.position_x - agent.position_x)
            dy = abs(node.position_y - agent.position_y)
            if max(dx, dy) <= radius:
                result.append(node)
        return result

    def record_attack(self, victim_id: str, attacker_id: str) -> None:
        if victim_id not in self._attacks_this_tick:
            self._attacks_this_tick[victim_id] = []
        self._attacks_this_tick[victim_id].append(attacker_id)

    def gang_attackers(self, victim_id: str, attacker_faction: str | None) -> int:
        attackers = self._attacks_this_tick.get(victim_id, [])
        if not attacker_faction:
            return 0
        return sum(
            1 for aid in attackers
            if (a := self.agents.get(aid)) and a.faction_id == attacker_faction
        )

    def get_sector_id(self, x: int, y: int) -> str:
        col = chr(65 + min(7, x // 64))
        row = min(8, y // 64 + 1)
        return f"{col}{row}"

    def claim_sector(self, x: int, y: int, faction_id: str) -> str:
        sector_id = self.get_sector_id(x, y)
        self.sector_owners[sector_id] = faction_id
        return sector_id

    def clear_tick_state(self) -> None:
        self._attacks_this_tick.clear()
        self.events_this_tick.clear()
