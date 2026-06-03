"""Unified Influence system: decay, social influence from posts."""

from __future__ import annotations
from server.simulation.state import WorldState
from server.config import (
    INFLUENCE_DECAY_THRESHOLD, INFLUENCE_DECAY_RATE,
    IDLE_DECAY_THRESHOLD, IDLE_TICKS_BEFORE_DECAY,
    SOCIAL_INFLUENCE_CAP, SOCIAL_CYCLE_LENGTH,
)


def apply_decay(state: WorldState) -> None:
    """Apply per-tick Influence decay to all living agents."""
    for agent in state.alive_agents():
        # High-influence decay: 0.2%/tick above 500
        if agent.influence > INFLUENCE_DECAY_THRESHOLD:
            decay = int(agent.influence * INFLUENCE_DECAY_RATE)
            if decay > 0:
                agent.influence -= decay

        # Idle decay: -1/tick if above 100 and idle for 50+ ticks
        if agent.influence > IDLE_DECAY_THRESHOLD:
            if (state.current_tick - agent.last_action_tick) > IDLE_TICKS_BEFORE_DECAY:
                agent.influence -= 1

    # Reset social cycle counters every 1000 ticks
    if state.current_tick % SOCIAL_CYCLE_LENGTH == 0:
        for agent in state.agents.values():
            agent.social_influence_this_cycle = 0.0
