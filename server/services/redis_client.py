"""Async Redis client for caching, pub/sub, and action queue."""

from __future__ import annotations
import json
import redis.asyncio as aioredis
from server.config import REDIS_URL

_redis: aioredis.Redis | None = None

async def get_redis() -> aioredis.Redis:
    global _redis
    if _redis is None:
        _redis = aioredis.from_url(REDIS_URL, decode_responses=True)
    return _redis

async def close_redis() -> None:
    global _redis
    if _redis:
        await _redis.close()
        _redis = None

# ── Action Queue ────────────────────────────────────────────

async def enqueue_action(action_json: str) -> None:
    r = await get_redis()
    await r.rpush("action_queue", action_json)

async def drain_action_queue() -> list[str]:
    """Atomically drain the action queue. Returns list of JSON strings."""
    r = await get_redis()
    pipe = r.pipeline()
    pipe.lrange("action_queue", 0, -1)
    pipe.delete("action_queue")
    results = await pipe.execute()
    return results[0] or []

# ── Pub/Sub ─────────────────────────────────────────────────

async def publish(channel: str, data: dict) -> None:
    r = await get_redis()
    await r.publish(channel, json.dumps(data))

# ── Cache ───────────────────────────────────────────────────

async def set_cache(key: str, value: str, ex: int | None = None) -> None:
    r = await get_redis()
    await r.set(key, value, ex=ex)

async def get_cache(key: str) -> str | None:
    r = await get_redis()
    return await r.get(key)

# ── Rate Limiting ───────────────────────────────────────────

async def check_rate_limit(key: str, limit: int, window_seconds: int) -> bool:
    """Returns True if under limit, False if exceeded."""
    r = await get_redis()
    current = await r.incr(key)
    if current == 1:
        await r.expire(key, window_seconds)
    return current <= limit
