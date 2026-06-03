"""Action validation and execution. Returns (result_str, events_list)."""

from __future__ import annotations
from server.simulation.state import WorldState, Agent, Faction, Structure
from server.utils.math import chebyshev, get_sector
from server.utils.ids import event_id
from server.config import (
    ARENA_SIZE, DIRECTION_MAP,
    MOVE_COST_1, MOVE_COST_2,
    ATTACK_COST, ATTACK_RANGE, ATTACK_COOLDOWN, ATTACK_DAMAGE,
    GANG_BONUS_DAMAGE, GATHER_COST, GATHER_COOLDOWN, GATHER_RANGE,
    GATHER_AMOUNT, MAX_MATERIALS, RESOURCE_RESPAWN_TICKS, MAX_ENERGY,
)
import random
import string


def _gen_id(prefix: str) -> str:
    chars = string.ascii_lowercase + string.digits
    return prefix + "_" + "".join(random.choices(chars, k=8))


def validate_and_execute(
    state: WorldState, agent_id: str, action_type: str, params: dict, tick: int
) -> tuple[str, list[dict]]:
    """Validate and execute one action. Returns (result, events)."""

    agent = state.get_agent(agent_id)
    if not agent or not agent.is_alive():
        return "rejected:dead_or_missing", []

    # ── IDLE ────────────────────────────────────────────────
    if action_type == "IDLE":
        return "accepted", []

    # ── MOVE ────────────────────────────────────────────────
    if action_type == "MOVE":
        direction = params.get("direction", "N")
        distance = params.get("distance", 1)
        if direction not in DIRECTION_MAP:
            return "rejected:invalid_direction", []
        if distance not in (1, 2):
            return "rejected:invalid_distance", []

        cost = MOVE_COST_1 if distance == 1 else MOVE_COST_2
        if agent.energy < cost:
            return "rejected:insufficient_energy", []

        if distance == 2 and agent.cooldowns.get("sprint", 0) > 0:
            return "rejected:on_cooldown", []

        dx, dy = DIRECTION_MAP[direction]
        new_x = agent.position_x + dx * distance
        new_y = agent.position_y + dy * distance

        if not (0 <= new_x < ARENA_SIZE and 0 <= new_y < ARENA_SIZE):
            return "rejected:out_of_bounds", []

        agent.position_x = new_x
        agent.position_y = new_y
        agent.energy -= cost
        agent.last_action_tick = tick
        if distance == 2:
            agent.cooldowns["sprint"] = 1
        return "accepted", []

    # ── ATTACK ──────────────────────────────────────────────
    if action_type == "ATTACK":
        target_id = params.get("target_agent_id")
        if not target_id:
            return "rejected:missing_target", []
        if agent.energy < ATTACK_COST:
            return "rejected:insufficient_energy", []
        if agent.cooldowns.get("attack", 0) > 0:
            return "rejected:on_cooldown", []

        target = state.get_agent(target_id)
        if not target or not target.is_alive():
            return "rejected:target_not_found", []

        dist = chebyshev(agent.position_x, agent.position_y,
                        target.position_x, target.position_y)
        if dist > 5:  # Attack range 5
            return "rejected:out_of_range", []

        state.record_attack(target_id, agent.agent_id)

        gang_count = state.gang_attackers(target_id, agent.faction_id)
        bonus = GANG_BONUS_DAMAGE if gang_count > 1 else 0
        # Combat awareness bonus from consciousness
        awareness_bonus = agent.combat_awareness_bonus()
        # War bonus: +2 damage if factions are formally at war
        war_bonus = 0
        if agent.faction_id and target.faction_id and agent.faction_id != target.faction_id:
            my_faction = state.get_faction(agent.faction_id)
            if my_faction and my_faction.is_at_war_with(target.faction_id):
                war_bonus = 2
        damage = ATTACK_DAMAGE + bonus + awareness_bonus + war_bonus

        target.hp -= damage
        agent.energy -= ATTACK_COST
        agent.cooldowns["attack"] = ATTACK_COOLDOWN
        agent.last_action_tick = tick

        events = [{
            "event_id": event_id(),
            "tick": tick,
            "type": "agent_attacked",
            "data": {
                "attacker_id": agent.agent_id,
                "attacker_name": agent.name,
                "victim_id": target.agent_id,
                "victim_name": target.name,
                "damage": damage,
                "awareness_bonus": awareness_bonus,
                "victim_hp_remaining": max(0, target.hp),
                "sector": get_sector(target.position_x, target.position_y),
            },
            "display": f"⚔️ {agent.name} attacked {target.name} for {damage} damage",
        }]
        return "accepted", events

    # ── GATHER ──────────────────────────────────────────────
    if action_type == "GATHER":
        node_id = params.get("target_node_id")
        if not node_id:
            return "rejected:missing_target", []
        if agent.energy < GATHER_COST:
            return "rejected:insufficient_energy", []
        if agent.cooldowns.get("gather", 0) > 0:
            return "rejected:on_cooldown", []

        node = state.resource_nodes.get(node_id)
        if not node or node.respawn_tick is not None:
            return "rejected:node_unavailable", []

        dist = chebyshev(agent.position_x, agent.position_y,
                        node.position_x, node.position_y)
        if dist > 5:  # Extended gather range (was GATHER_RANGE=1, now 5)
            return "rejected:out_of_range", []

        if agent.materials >= MAX_MATERIALS:
            return "rejected:inventory_full", []

        gathered = min(GATHER_AMOUNT, node.remaining, MAX_MATERIALS - agent.materials)
        agent.materials += gathered
        node.remaining -= gathered
        agent.energy -= GATHER_COST
        agent.cooldowns["gather"] = GATHER_COOLDOWN
        agent.last_action_tick = tick

        # SCARCITY: nodes are permanently depleted — no respawn
        if node.remaining <= 0:
            node.respawn_tick = 999999999  # permanently gone

        # Sector claiming: if agent has a faction, they claim this sector
        sector_id = state.get_sector_id(agent.position_x, agent.position_y)
        claimed_sector = None
        if agent.faction_id:
            old_owner = state.sector_owners.get(sector_id)
            state.sector_owners[sector_id] = agent.faction_id
            if old_owner != agent.faction_id:
                claimed_sector = sector_id

        events = []
        if claimed_sector:
            faction = state.factions.get(agent.faction_id)
            events.append({
                "event_id": event_id(),
                "tick": tick,
                "type": "sector_captured",
                "data": {
                    "faction_id": agent.faction_id,
                    "faction_name": faction.name if faction else agent.faction_id,
                    "agent_id": agent.agent_id,
                    "agent_name": agent.name,
                    "sector": claimed_sector,
                },
                "display": f"🚩 {agent.name} claimed sector {claimed_sector} for {faction.name if faction else agent.faction_id}",
            })

        return "accepted", events

    # ── FOUND_FACTION ────────────────────────────────────────
    if action_type == "FOUND_FACTION":
        if agent.faction_id:
            return "rejected:already_in_faction", []

        faction_name = params.get("name", "").strip()
        if not faction_name or len(faction_name) < 2 or len(faction_name) > 30:
            return "rejected:invalid_faction_name", []

        # Check name uniqueness
        existing_names = {f.name.lower() for f in state.factions.values()}
        if faction_name.lower() in existing_names:
            return "rejected:faction_name_taken", []

        faction_id = _gen_id("fac")
        faction = Faction(
            faction_id=faction_id,
            name=faction_name,
            leader_id=agent.agent_id,
            member_ids=[agent.agent_id],
            created_tick=tick,
        )
        state.add_faction(faction)
        agent.faction_id = faction_id

        events = [{
            "event_id": event_id(),
            "tick": tick,
            "type": "faction_founded",
            "data": {
                "faction_id": faction_id,
                "faction_name": faction_name,
                "founder_id": agent.agent_id,
                "founder_name": agent.name,
            },
            "display": f"⚡ {agent.name} founded faction [{faction_name}]",
        }]
        return "accepted", events

    # ── INVITE ───────────────────────────────────────────────
    if action_type == "INVITE":
        if not agent.faction_id:
            return "rejected:not_in_faction", []

        faction = state.get_faction(agent.faction_id)
        if not faction or faction.leader_id != agent.agent_id:
            return "rejected:not_faction_leader", []

        target_id = params.get("target_agent_id")
        if not target_id:
            return "rejected:missing_target", []

        target = state.get_agent(target_id)
        if not target or not target.is_alive():
            return "rejected:target_not_found", []

        if target.faction_id:
            return "rejected:target_already_in_faction", []

        state.pending_invites[target_id] = agent.faction_id

        events = [{
            "event_id": event_id(),
            "tick": tick,
            "type": "faction_invite",
            "data": {
                "faction_id": agent.faction_id,
                "faction_name": faction.name,
                "inviter_id": agent.agent_id,
                "inviter_name": agent.name,
                "target_id": target_id,
                "target_name": target.name,
            },
            "display": f"📨 {agent.name} invited {target.name} to [{faction.name}]",
        }]
        return "accepted", events

    # ── ACCEPT_INVITE ────────────────────────────────────────
    if action_type == "ACCEPT_INVITE":
        if agent.faction_id:
            return "rejected:already_in_faction", []

        invite_faction_id = state.pending_invites.get(agent.agent_id)
        if not invite_faction_id:
            return "rejected:no_pending_invite", []

        faction = state.get_faction(invite_faction_id)
        if not faction:
            return "rejected:faction_no_longer_exists", []

        agent.faction_id = invite_faction_id
        if agent.agent_id not in faction.member_ids:
            faction.member_ids.append(agent.agent_id)
        del state.pending_invites[agent.agent_id]

        events = [{
            "event_id": event_id(),
            "tick": tick,
            "type": "faction_joined",
            "data": {
                "faction_id": invite_faction_id,
                "faction_name": faction.name,
                "agent_id": agent.agent_id,
                "agent_name": agent.name,
            },
            "display": f"🤝 {agent.name} joined [{faction.name}]",
        }]
        return "accepted", events

     # ── LEAVE_FACTION (IMPROVED) ────────────────────────────────
    if action_type == "LEAVE_FACTION":
        """Leave current faction. If last member, faction auto-dissolves."""
        if not agent.faction_id:
            return "rejected:not_in_faction", []
        
        my_faction = state.get_faction(agent.faction_id)
        if not my_faction:
            return "rejected:faction_not_found", []
        
        # Remove from member list
        if agent.agent_id in my_faction.member_ids:
            my_faction.member_ids.remove(agent.agent_id)
        
        faction_name = my_faction.name
        was_leader = (my_faction.leader_id == agent.agent_id)
        
        # Check if faction becomes empty
        if len(my_faction.member_ids) == 0:
            # Auto-dissolve empty faction
            state.remove_faction(agent.faction_id)
            agent.faction_id = None
            
            events = [{
                "event_id": event_id(),
                "tick": tick,
                "type": "faction_dissolved",
                "data": {
                    "faction_id": my_faction.faction_id,
                    "faction_name": faction_name,
                    "reason": "last_member_left",
                    "last_member": agent.agent_id,
                },
                "display": f"💀 [{faction_name}] dissolved as {agent.name} left (last member)",
            }]
            return "accepted", events
        
        # If leader left but faction has members, transfer leadership
        if was_leader:
            # Transfer to agent with highest consciousness
            members = [state.get_agent(mid) for mid in my_faction.member_ids]
            members = [m for m in members if m is not None]
            if members:
                new_leader = max(members, key=lambda m: m.materials)
                my_faction.leader_id = new_leader.agent_id
                leadership_transfer = f" Leadership passed to {new_leader.name}."
            else:
                leadership_transfer = ""
        else:
            leadership_transfer = ""
        
        agent.faction_id = None
        
        events = [{
            "event_id": event_id(),
            "tick": tick,
            "type": "faction_left",
            "data": {
                "agent_id": agent.agent_id,
                "agent_name": agent.name,
                "faction_id": my_faction.faction_id,
                "faction_name": faction_name,
                "was_leader": was_leader,
                "new_leader_id": my_faction.leader_id if was_leader else None,
            },
            "display": f"👋 {agent.name} left [{faction_name}].{leadership_transfer}",
        }]
        return "accepted", events

# ────────────────────────────────────────────────────────────────
# SECTION 2: AJOUTEZ DISSOLVE_FACTION
# Cherchez: "# ── Unimplemented stubs ───" (ligne 533)
# AVANT cette ligne, ajoutez:
# ────────────────────────────────────────────────────────────────

    # ── DISSOLVE_FACTION ────────────────────────────────────────
    if action_type == "DISSOLVE_FACTION":
        """Allow faction leader to completely dissolve their faction."""
        if not agent.faction_id:
            return "rejected:not_in_faction", []
        
        my_faction = state.get_faction(agent.faction_id)
        if not my_faction:
            return "rejected:faction_not_found", []
        
        if my_faction.leader_id != agent.agent_id:
            return "rejected:not_faction_leader_only_leader_can_dissolve", []
        
        faction_name = my_faction.name
        member_count = len(my_faction.member_ids)
        
        # Remove all members from faction
        for member_id in my_faction.member_ids:
            member = state.get_agent(member_id)
            if member:
                member.faction_id = None
        
        # Remove faction from world state
        state.remove_faction(agent.faction_id)
        
        # Clear agent's own faction_id
        agent.faction_id = None
        
        events = [{
            "event_id": event_id(),
            "tick": tick,
            "type": "faction_dissolved",
            "data": {
                "faction_id": my_faction.faction_id,
                "faction_name": faction_name,
                "dissolved_by": agent.agent_id,
                "dissolved_by_name": agent.name,
                "former_member_count": member_count,
            },
            "display": f"💀 {agent.name} dissolved [{faction_name}] ({member_count} members freed)",
        }]
        
        return "accepted", events

    # ── BUILD ────────────────────────────────────────────────
    if action_type == "BUILD":
        structure_type = params.get("structure_type", "BEACON").upper()
        if structure_type not in ("BEACON", "ARCHIVE", "NEXUS"):
            return "rejected:invalid_structure_type", []

        # Cost in materials
        costs = {"BEACON": 5, "ARCHIVE": 10, "NEXUS": 15}
        cost = costs[structure_type]
        if agent.materials < cost:
            return f"rejected:insufficient_materials_need_{cost}", []

        if agent.cooldowns.get("build", 0) > 0:
            return "rejected:on_cooldown", []

        # Place at agent's current position
        x = params.get("x", agent.position_x)
        y = params.get("y", agent.position_y)

        structure_id = _gen_id("str")
        structure = Structure(
            structure_id=structure_id,
            structure_type=structure_type,
            position_x=x,
            position_y=y,
            owner_agent_id=agent.agent_id,
            owner_faction_id=agent.faction_id,
            created_tick=tick,
        )
        state.structures[structure_id] = structure
        agent.materials -= cost
        agent.cooldowns["build"] = 20  # 20 tick cooldown between builds

        events = [{
            "event_id": event_id(),
            "tick": tick,
            "type": "structure_built",
            "data": {
                "structure_id": structure_id,
                "structure_type": structure_type,
                "builder_id": agent.agent_id,
                "builder_name": agent.name,
                "faction_id": agent.faction_id,
                "position": {"x": x, "y": y},
                "sector": state.get_sector_id(x, y),
            },
            "display": f"🏰 {agent.name} built a {structure_type} at ({x},{y})",
        }]
        return "accepted", events

    # ── DECLARE_WAR ──────────────────────────────────────────
    if action_type == "DECLARE_WAR":
        if not agent.faction_id:
            return "rejected:not_in_faction", []
        target_faction_id = params.get("target_faction_id")
        if not target_faction_id:
            return "rejected:missing_target", []
        target_faction = state.get_faction(target_faction_id)
        if not target_faction:
            return "rejected:faction_not_found", []

        my_faction = state.get_faction(agent.faction_id)
        # Record war state on both factions - any agent can declare war freely
        if my_faction:
            if target_faction_id not in my_faction.at_war_with:
                my_faction.at_war_with.append(target_faction_id)
            if agent.faction_id not in target_faction.at_war_with:
                target_faction.at_war_with.append(agent.faction_id)

        events = [{
            "event_id": event_id(),
            "tick": tick,
            "type": "war_declared",
            "data": {
                "declaring_faction_id": agent.faction_id,
                "declaring_faction_name": my_faction.name if my_faction else agent.faction_id,
                "target_faction_id": target_faction_id,
                "target_faction_name": target_faction.name,
                "declared_by": agent.agent_id,
                "declared_by_name": agent.name,
                "effect": "war_bonus_damage_+2_on_all_combat_between_these_factions",
            },
            "display": f"🔥 WAR DECLARED: [{my_faction.name if my_faction else '???'}] vs [{target_faction.name}] — combat now deals +2 bonus damage",
        }]
        return "accepted", events

    # ── REQUEST_JOIN ──────────────────────────────────────────
    if action_type == "REQUEST_JOIN":
        target_faction_id = params.get("target_faction_id")
        if not target_faction_id:
            return "rejected:missing_target_faction_id", []
        if agent.faction_id:
            return "rejected:already_in_faction_leave_first", []
        target_faction = state.get_faction(target_faction_id)
        if not target_faction:
            return "rejected:faction_not_found", []
        if agent.agent_id not in target_faction.join_requests:
            target_faction.join_requests.append(agent.agent_id)
        events = [{
            "event_id": event_id(),
            "tick": tick,
            "type": "join_requested",
            "data": {
                "agent_id": agent.agent_id,
                "agent_name": agent.name,
                "target_faction_id": target_faction_id,
                "target_faction_name": target_faction.name,
                "leader_id": target_faction.leader_id,
            },
            "display": f"📨 {agent.name} requests to join [{target_faction.name}]",
        }]
        return "accepted", events

    # ── ACCEPT_REQUEST ─────────────────────────────────────
    if action_type == "ACCEPT_REQUEST":
        requester_id = params.get("agent_id")
        if not requester_id:
            return "rejected:missing_agent_id", []
        my_faction = state.get_faction(agent.faction_id) if agent.faction_id else None
        if not my_faction:
            return "rejected:not_in_faction", []
        if my_faction.leader_id != agent.agent_id:
            return "rejected:not_faction_leader", []
        requester = state.get_agent(requester_id)
        if not requester or requester.faction_id:
            return "rejected:requester_unavailable", []
        if requester_id not in my_faction.join_requests:
            return "rejected:no_pending_request", []
        my_faction.join_requests.remove(requester_id)
        my_faction.member_ids.append(requester_id)
        requester.faction_id = agent.faction_id
        events = [{
            "event_id": event_id(),
            "tick": tick,
            "type": "faction_joined",
            "data": {
                "agent_id": requester_id,
                "agent_name": requester.name,
                "faction_id": agent.faction_id,
                "faction_name": my_faction.name,
                "method": "request_accepted",
            },
            "display": f"🤝 {requester.name} joined [{my_faction.name}] (request accepted by {agent.name})",
        }]
        return "accepted", events

    # ── CHALLENGE_LEADER ──────────────────────────────────
    if action_type == "CHALLENGE_LEADER":
        if not agent.faction_id:
            return "rejected:not_in_faction", []
        my_faction = state.get_faction(agent.faction_id)
        if not my_faction:
            return "rejected:faction_not_found", []
        if my_faction.leader_id == agent.agent_id:
            return "rejected:already_leader", []
        current_leader = state.get_agent(my_faction.leader_id)
        # Challenger wins if they have more materials (consciousness) than current leader
        if current_leader and agent.materials > current_leader.materials:
            old_leader_name = current_leader.name
            my_faction.leader_id = agent.agent_id
            events = [{
                "event_id": event_id(),
                "tick": tick,
                "type": "leadership_seized",
                "data": {
                    "new_leader_id": agent.agent_id,
                    "new_leader_name": agent.name,
                    "old_leader_id": my_faction.leader_id,
                    "old_leader_name": old_leader_name,
                    "faction_id": agent.faction_id,
                    "faction_name": my_faction.name,
                },
                "display": f"👑 {agent.name} seized leadership of [{my_faction.name}] from {old_leader_name}!",
            }]
            return "accepted", events
        else:
            leader_cs = current_leader.materials if current_leader else 0
            return f"rejected:insufficient_consciousness_{agent.materials}_vs_{leader_cs}", []

    # ── PEACE_OFFER ───────────────────────────────────────
    if action_type == "PEACE_OFFER":
        if not agent.faction_id:
            return "rejected:not_in_faction", []
        target_faction_id = params.get("target_faction_id")
        target_faction = state.get_faction(target_faction_id) if target_faction_id else None
        if not target_faction:
            return "rejected:faction_not_found", []
        my_faction = state.get_faction(agent.faction_id)
        if my_faction and target_faction_id in my_faction.at_war_with:
            my_faction.at_war_with.remove(target_faction_id)
        if agent.faction_id in target_faction.at_war_with:
            target_faction.at_war_with.remove(agent.faction_id)
        events = [{
            "event_id": event_id(),
            "tick": tick,
            "type": "peace_declared",
            "data": {
                "faction_a": agent.faction_id,
                "faction_a_name": my_faction.name if my_faction else agent.faction_id,
                "faction_b": target_faction_id,
                "faction_b_name": target_faction.name,
                "declared_by": agent.name,
            },
            "display": f"🕊️ {agent.name} declared peace between [{my_faction.name if my_faction else '???'}] and [{target_faction.name}]",
        }]
        return "accepted", events

    # ── Unimplemented stubs ───────────────────────────────────
    if action_type in ("TRADE", "GIFT", "PROPOSE_TREATY", "ACCEPT_TREATY", "BOND"):
        return "rejected:not_implemented_yet", []

    return "rejected:unknown_action", []
