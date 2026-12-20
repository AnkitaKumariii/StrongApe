"""
Redis-backed presence store.

Tracks which users are currently connected to which chat threads.
Safe for multi-worker and multi-server deployments.
"""
from __future__ import annotations

import time
import logging
import redis.asyncio as redis
from app.core.config import settings

logger = logging.getLogger(__name__)

# Initialize async Redis client lazily
redis_client: redis.Redis | None = None

from urllib.parse import urlparse

async def init_redis() -> None:
    """Initialize Redis connection pool and verify connection."""
    global redis_client
    
    redis_url = settings.REDIS_URL
    is_local = False
    
    if redis_url:
        try:
            parsed = urlparse(redis_url)
            is_local = parsed.hostname in ("localhost", "127.0.0.1", "::1")
        except Exception:
            pass
            
    if not redis_url:
        if settings.is_production:
            # Presence and rate limits fall back to this process's memory, which is
            # fine for a single instance.
            logger.warning(
                "REDIS_URL not set: online status and rate limits are kept in memory. "
                "Set REDIS_URL if you run more than one backend instance."
            )
            return
        redis_url = "redis://localhost:6379/0"
        logger.warning("Development mode: using local Redis at localhost:6379")
    elif is_local and settings.is_production:
        logger.warning("REDIS_URL points at a local Redis in production; make sure it requires a password.")
        
    client = redis.from_url(
        redis_url, 
        decode_responses=True,
        socket_connect_timeout=3.0,
        socket_timeout=3.0
    )
    await client.ping()
    redis_client = client
    logger.info("Connected to Redis presence store.")

async def close_redis() -> None:
    """Close Redis connection."""
    global redis_client
    if redis_client:
        await redis_client.aclose()
        redis_client = None

PRESENCE_TTL_SEC = 120

async def _clean_stale(key: str) -> None:
    if not redis_client:
        return
    now = time.time()
    await redis_client.zremrangebyscore(key, "-inf", now)

async def mark_online(user_id: int, thread_id: int, connection_id: str) -> None:
    """Register a user as online in a thread."""
    if not redis_client:
        return
    key = f"presence:{user_id}"
    now = time.time()
    # Score is the absolute expiry timestamp
    await redis_client.zadd(key, {f"{connection_id}:{thread_id}": now + PRESENCE_TTL_SEC})
    await redis_client.expire(key, PRESENCE_TTL_SEC)

async def heartbeat(user_id: int, thread_id: int, connection_id: str) -> None:
    """Refresh the TTL of the user's presence key to keep it alive."""
    if not redis_client:
        return
    key = f"presence:{user_id}"
    now = time.time()
    # Refresh the score and the key TTL
    await redis_client.zadd(key, {f"{connection_id}:{thread_id}": now + PRESENCE_TTL_SEC})
    await redis_client.expire(key, PRESENCE_TTL_SEC)
async def mark_offline(user_id: int, thread_id: int, connection_id: str) -> None:
    """Remove a user's connection for a specific thread."""
    if not redis_client:
        return
    key = f"presence:{user_id}"
    await redis_client.zrem(key, f"{connection_id}:{thread_id}")


async def is_online(user_id: int) -> bool:
    """Return True if the user has at least one active WS connection."""
    if not redis_client:
        return False
    key = f"presence:{user_id}"
    await _clean_stale(key)
    return await redis_client.zcard(key) > 0

async def is_online_in_thread(user_id: int, thread_id: int) -> bool:
    """Return True if the user is connected to a specific thread."""
    if not redis_client:
        return False
    key = f"presence:{user_id}"
    await _clean_stale(key)
    members = await redis_client.zrange(key, 0, -1)
    for m in members:
        parts = m.rsplit(":", 1)
        if len(parts) == 2 and parts[1] == str(thread_id):
            return True
    return False


async def online_users(limit: int = 100) -> set[int]:
    """Return a set of up to `limit` currently online user IDs."""
    if not redis_client:
        return set()
    
    users = set()
    now = time.time()
    async for key in redis_client.scan_iter(match="presence:*"):
        await redis_client.zremrangebyscore(key, "-inf", now)
        if await redis_client.zcard(key) > 0:
            try:
                user_id = int(key.split(":")[1])
                users.add(user_id)
            except (ValueError, IndexError):
                continue
            if len(users) >= limit:
                break
        else:
            await redis_client.delete(key)
    return users
