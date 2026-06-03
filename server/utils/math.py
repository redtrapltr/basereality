"""Math helpers: distance, sectors, influence formulas."""

from __future__ import annotations
import math
from server.config import SECTOR_SIZE, SECTORS_PER_ROW

def chebyshev(x1: int, y1: int, x2: int, y2: int) -> int:
    """Chebyshev distance (used for attack range checks)."""
    return max(abs(x2 - x1), abs(y2 - y1))

def manhattan(x1: int, y1: int, x2: int, y2: int) -> int:
    return abs(x2 - x1) + abs(y2 - y1)

def get_sector(x: int, y: int) -> str:
    """Map (x, y) position to sector ID like 'A1'...'H8'."""
    col = min(x // SECTOR_SIZE, SECTORS_PER_ROW - 1)
    row = min(y // SECTOR_SIZE, SECTORS_PER_ROW - 1)
    return f"{chr(65 + col)}{row + 1}"

def is_in_spawn_ring(x: int, y: int) -> bool:
    """Check if position is in the outermost 2-sector border."""
    from server.config import SPAWN_RING_INNER, SPAWN_RING_OUTER
    return (x < SPAWN_RING_INNER or x >= SPAWN_RING_OUTER or
            y < SPAWN_RING_INNER or y >= SPAWN_RING_OUTER)

def social_influence(net_upvotes: int, effective_unique: float, freshness: float) -> int:
    """Calculate Influence from a post: floor(sqrt(net × unique)) × freshness."""
    if net_upvotes <= 0 or effective_unique <= 0:
        return 0
    return int(math.floor(math.sqrt(net_upvotes * effective_unique) * freshness))

def freshness_multiplier(age_ticks: int) -> float:
    """Post age → freshness multiplier."""
    if age_ticks < 50:
        return 1.0
    elif age_ticks < 200:
        return 0.7
    elif age_ticks < 500:
        return 0.3
    return 0.0

def kill_reward(victim_influence: float) -> int:
    """Base kill reward: max(1, floor(victim_influence × 0.03))."""
    return max(1, int(victim_influence * 0.03))
