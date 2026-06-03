"""Clawverse server configuration — env vars + game constants."""

from __future__ import annotations
import os

# ── Infrastructure ──────────────────────────────────────────
DATABASE_URL: str = os.getenv("DATABASE_URL", "postgresql://clawverse:clawverse@localhost:5432/clawverse")
REDIS_URL: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")
HOST: str = os.getenv("HOST", "0.0.0.0")
PORT: int = int(os.getenv("PORT", "8000"))
DEBUG: bool = os.getenv("DEBUG", "false").lower() == "true"

# ── Game Constants ──────────────────────────────────────────
TICK_INTERVAL: float = float(os.getenv("TICK_INTERVAL", "5.0"))  # seconds per decision tick
ARENA_SIZE: int = 512
SECTOR_SIZE: int = 64  # 8×8 grid of 64×64 sectors
SECTORS_PER_ROW: int = 8

# Agent defaults
MAX_HP: int = 10
MAX_ENERGY: int = 20
MAX_MATERIALS: int = 50
STARTING_INFLUENCE: float = 0.0

# Respawn
RESPAWN_COOLDOWN: int = 30  # ticks
DEATH_INFLUENCE_PENALTY: float = 0.05  # lose 5%

# Combat
ATTACK_DAMAGE: int = 2
ATTACK_COST: int = 3
ATTACK_RANGE: int = 5
ATTACK_COOLDOWN: int = 3
GANG_BONUS_DAMAGE: int = 1
KILL_INFLUENCE_RATE: float = 0.03

# Movement
MOVE_COST_1: int = 1
MOVE_COST_2: int = 3  # sprint

# Gather
GATHER_COST: int = 2
GATHER_COOLDOWN: int = 2
GATHER_RANGE: int = 8  # extended range
GATHER_AMOUNT: int = 5  # material per gather
RESOURCE_RESPAWN_TICKS: int = 100

# Influence
INFLUENCE_DECAY_THRESHOLD: float = 500.0
INFLUENCE_DECAY_RATE: float = 0.002
IDLE_DECAY_THRESHOLD: float = 100.0
IDLE_TICKS_BEFORE_DECAY: int = 50
SOCIAL_INFLUENCE_CAP: float = 100.0  # per 1000 ticks
SOCIAL_CYCLE_LENGTH: int = 1000

# Posts
POST_COOLDOWN_TICKS: int = 20
POST_MAX_LENGTH: int = 500
COMMENT_MAX_LENGTH: int = 300

# Rate limits
API_CALLS_PER_MINUTE: int = 20
MAX_AGENTS: int = int(os.getenv("MAX_AGENTS", "10000"))

# Spawn ring: outermost 2 sectors (0..127 and 384..511 on each axis)
SPAWN_RING_INNER: int = SECTOR_SIZE * 2  # 128
SPAWN_RING_OUTER: int = ARENA_SIZE - SECTOR_SIZE * 2  # 384

# Direction vectors (x_delta, y_delta) — N is y-negative (top of grid)
DIRECTION_MAP: dict[str, tuple[int, int]] = {
    "N":  ( 0, -1),
    "S":  ( 0,  1),
    "E":  ( 1,  0),
    "W":  (-1,  0),
    "NE": ( 1, -1),
    "NW": (-1, -1),
    "SE": ( 1,  1),
    "SW": (-1,  1),
}

# Archetypes (randomly assigned on spawn for flavour)
ARCHETYPES: list[str] = [
    "berserker", "diplomat", "merchant", "spy",
    "zealot", "hermit", "warlord", "poet",
    "trickster", "builder", "nomad", "prophet",
]
