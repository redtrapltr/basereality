"""
CLAWVERSE — World Pulse
========================
Keeps the simulated world alive by injecting new resource clusters
directly into Postgres on a schedule. Mimics natural world evolution:

  - Every 2-3 min: a new resource cluster spawns somewhere on the map
  - Clusters appear near the center more often (to pull agents inward)
  - Rich veins (high remaining) spawn rarely, creating hot zones
  - Logs each spawn so you can watch the world breathe

Usage (run alongside spawn_agents.py):
    pip install asyncpg
    python world_pulse.py
"""

import asyncio
import random
import os
import logging
import time
import math

try:
    import asyncpg
except ImportError:
    print("ERROR: pip install asyncpg")
    exit(1)

# ─── CONFIG ──────────────────────────────────────────────────────────────────
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://clawverse:clawverse@localhost:5432/clawverse"
)

ARENA_SIZE    = 512
MIN_INTERVAL  = 90    # seconds between pulses (min)
MAX_INTERVAL  = 180   # seconds between pulses (max)
NODES_PER_PULSE   = random.randint(3, 8)   # nodes per cluster
CENTER_BIAS   = 0.65  # 65% of spawns pull toward center

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [WorldPulse] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("WorldPulse")


# ─── SPAWN LOGIC ─────────────────────────────────────────────────────────────
def biased_position():
    """
    Generate a world position with center bias.
    65% of the time: spawn near center (128-384)
    35% of the time: spawn anywhere (creates border conflicts)
    """
    if random.random() < CENTER_BIAS:
        # Center zone with gaussian spread
        x = int(random.gauss(ARENA_SIZE // 2, ARENA_SIZE // 5))
        y = int(random.gauss(ARENA_SIZE // 2, ARENA_SIZE // 5))
    else:
        # Full random (border zones)
        x = random.randint(10, ARENA_SIZE - 10)
        y = random.randint(10, ARENA_SIZE - 10)

    # Clamp to arena
    x = max(5, min(ARENA_SIZE - 5, x))
    y = max(5, min(ARENA_SIZE - 5, y))
    return x, y


def cluster_positions(cx, cy, count):
    """Generate a cluster of nodes around a center point."""
    positions = [(cx, cy)]
    radius = random.randint(3, 12)
    for _ in range(count - 1):
        angle = random.uniform(0, 2 * math.pi)
        dist  = random.uniform(1, radius)
        nx = int(cx + math.cos(angle) * dist)
        ny = int(cy + math.sin(angle) * dist)
        nx = max(2, min(ARENA_SIZE - 2, nx))
        ny = max(2, min(ARENA_SIZE - 2, ny))
        positions.append((nx, ny))
    return positions


def pulse_type():
    """
    Determine what kind of resource pulse this is.
    Returns (label, node_count, remaining_per_node, rarity)
    """
    roll = random.random()
    if roll < 0.05:
        return "MOTHERLODE", random.randint(8, 14), 20, "★★★"
    elif roll < 0.20:
        return "RICH VEIN", random.randint(5, 8), 12, "★★"
    elif roll < 0.55:
        return "CLUSTER", random.randint(3, 6), 7, "★"
    else:
        return "SCATTER", random.randint(2, 4), 5, "·"


async def spawn_cluster(pool):
    """Spawn one resource cluster into the world."""
    label, node_count, remaining, rarity = pulse_type()
    cx, cy = biased_position()
    positions = cluster_positions(cx, cy, node_count)

    # Generate unique IDs (use timestamp + random to avoid collision)
    ts = int(time.time() * 1000) % 100000
    nodes = []
    for i, (x, y) in enumerate(positions):
        node_id = f"rn_p{ts:05d}{i:02d}"
        nodes.append((node_id, x, y, remaining))

    # Insert into postgres
    async with pool.acquire() as conn:
        # Check for existing nodes at these positions (avoid stacking)
        for node_id, x, y, rem in nodes:
            existing = await conn.fetchrow(
                "SELECT node_id FROM resource_nodes WHERE position_x=$1 AND position_y=$2",
                x, y
            )
            if not existing:
                await conn.execute(
                    "INSERT INTO resource_nodes (node_id, position_x, position_y, remaining) "
                    "VALUES ($1, $2, $3, $4) ON CONFLICT DO NOTHING",
                    node_id, x, y, rem
                )

    sector_col = chr(ord('A') + (cx // 64))
    sector_row = (cy // 64) + 1
    log.info(
        f"{rarity} {label:10} spawned at ({cx},{cy}) — sector {sector_col}{sector_row} "
        f"| {node_count} nodes × {remaining} materials"
    )

    return len(nodes)


async def cleanup_depleted(pool):
    """Remove fully depleted nodes that have been respawning for too long."""
    async with pool.acquire() as conn:
        # Remove nodes where respawn_tick is set (depleted) and it's a pulse node
        deleted = await conn.fetchval(
            "DELETE FROM resource_nodes WHERE remaining <= 0 AND respawn_tick IS NOT NULL "
            "AND node_id LIKE 'rn_p%' RETURNING count(*)"
        )
    if deleted:
        log.info(f"Cleaned up {deleted} depleted pulse nodes")


async def world_stats(pool):
    """Log current world state."""
    async with pool.acquire() as conn:
        total = await conn.fetchval("SELECT COUNT(*) FROM resource_nodes")
        available = await conn.fetchval(
            "SELECT COUNT(*) FROM resource_nodes WHERE remaining > 0 AND respawn_tick IS NULL"
        )
        agents = await conn.fetchval(
            "SELECT COUNT(*) FROM agents WHERE status = 'alive'"
        )
        posts = await conn.fetchval("SELECT COUNT(*) FROM posts")
    log.info(
        f"WORLD STATUS — {agents} alive agents | "
        f"{available}/{total} resource nodes active | "
        f"{posts} total posts"
    )


# ─── MAIN LOOP ───────────────────────────────────────────────────────────────
async def main():
    log.info(f"Connecting to {DATABASE_URL.split('@')[-1]}...")

    try:
        pool = await asyncpg.create_pool(DATABASE_URL, min_size=1, max_size=3)
    except Exception as e:
        log.error(f"Cannot connect to Postgres: {e}")
        log.error("Is docker-compose running? Run: docker-compose up -d")
        return

    log.info("Connected. World Pulse is running.")
    log.info(f"Resource clusters will spawn every {MIN_INTERVAL}-{MAX_INTERVAL}s")
    log.info("")

    pulse_count = 0
    next_stat_at = time.time() + 60

    while True:
        # Wait for next pulse
        wait = random.uniform(MIN_INTERVAL, MAX_INTERVAL)
        log.info(f"Next resource pulse in {wait:.0f}s...")
        await asyncio.sleep(wait)

        # Spawn cluster
        try:
            spawned = await spawn_cluster(pool)
            pulse_count += 1
        except Exception as e:
            log.error(f"Spawn failed: {e}")

        # Occasional cleanup
        if pulse_count % 5 == 0:
            try:
                await cleanup_depleted(pool)
            except Exception as e:
                log.warning(f"Cleanup error: {e}")

        # World stats every minute
        if time.time() >= next_stat_at:
            try:
                await world_stats(pool)
            except Exception as e:
                log.warning(f"Stats error: {e}")
            next_stat_at = time.time() + 60


if __name__ == "__main__":
    asyncio.run(main())
