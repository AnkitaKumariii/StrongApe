"""
Small fixed-window rate limiter.

Uses Redis when the presence store has a connection (shared across workers),
and falls back to an in-process counter otherwise.
"""
from __future__ import annotations

import logging
import time
from collections import OrderedDict

from fastapi import Depends, Request

from app.core.config import settings
from app.core.errors import AppException

logger = logging.getLogger(__name__)

_MAX_LOCAL_KEYS = 50_000
_local: "OrderedDict[str, tuple[int, float]]" = OrderedDict()


class TooManyRequestsException(AppException):
    def __init__(self, retry_after: int):
        super().__init__(429, "Too many requests. Please slow down and try again shortly.",
                         {"retry_after_seconds": retry_after})


_xff_samples_logged = 0


def client_ip(request: Request) -> str:
    """
    The caller's address for rate limiting.

    Never trusts the left of X-Forwarded-For (the client writes it). Uvicorn's
    --forwarded-allow-ips='*' takes the left-most entry, so the raw header is read here.
    """
    global _xff_samples_logged
    hops = settings.TRUSTED_PROXY_HOPS
    forwarded = request.headers.get("x-forwarded-for")
    if hops > 0 and forwarded:
        entries = [e.strip() for e in forwarded.split(",") if e.strip()]
        if _xff_samples_logged < 5:
            # Lets the operator confirm TRUSTED_PROXY_HOPS from the logs.
            _xff_samples_logged += 1
            logger.info("X-Forwarded-For had %d entries (TRUSTED_PROXY_HOPS=%d)", len(entries), hops)
        if entries:
            return entries[-hops] if len(entries) >= hops else entries[0]
    return request.client.host if request.client else "unknown"


def _local_entry(key: str, window: int) -> tuple[int, float]:
    now = time.monotonic()
    count, start = _local.get(key, (0, now))
    if now - start >= window:
        count, start = 0, now
    return count, start


def _local_hit(key: str, window: int) -> int:
    count, start = _local_entry(key, window)
    count += 1
    _local[key] = (count, start)
    _local.move_to_end(key)
    while len(_local) > _MAX_LOCAL_KEYS:
        _local.popitem(last=False)
    return count


# INCR and EXPIRE in one atomic step, so a key can never be left without an expiry
# (which would block that client forever). Also repairs keys that lost their TTL.
_INCR_WITH_EXPIRY = """
local count = redis.call('INCR', KEYS[1])
if count == 1 or redis.call('TTL', KEYS[1]) < 0 then
  redis.call('EXPIRE', KEYS[1], ARGV[1])
end
return count
"""


def _redis():
    from app.services import presence
    return presence.redis_client


async def increment(key: str, window: int) -> int:
    """Add one to `key`'s count in the current `window` and return the new count."""
    client = _redis()
    if client is not None:
        try:
            return int(await client.eval(_INCR_WITH_EXPIRY, 1, f"ratelimit:{key}", window))
        except Exception as exc:  # Redis hiccup: fall back to local counting
            logger.warning("Rate limiter Redis error, using local counter: %s", exc)
    return _local_hit(key, window)


async def current(key: str, window: int) -> int:
    """The count for `key` in the current window, without adding to it."""
    client = _redis()
    if client is not None:
        try:
            value = await client.get(f"ratelimit:{key}")
            return int(value or 0)
        except Exception as exc:
            logger.warning("Rate limiter Redis error, using local counter: %s", exc)
    return _local_entry(key, window)[0]


async def clear(key: str) -> None:
    client = _redis()
    if client is not None:
        try:
            await client.delete(f"ratelimit:{key}")
        except Exception as exc:
            logger.warning("Rate limiter Redis error: %s", exc)
    _local.pop(key, None)


async def hit(key: str, limit: int, window: int) -> None:
    """Count one request for `key`; raise 429 once `limit` is passed within `window` seconds."""
    if not settings.RATE_LIMIT_ENABLED:
        return
    if await increment(key, window) > limit:
        raise TooManyRequestsException(window)


def reset_local() -> None:
    _local.clear()


def limit_by_ip(name: str, limit: int, window: int):
    """FastAPI dependency: limit requests per client IP."""
    async def _dep(request: Request) -> None:
        await hit(f"{name}:ip:{client_ip(request)}", limit, window)
    return Depends(_dep)


def limit_by_user(name: str, limit: int, window: int):
    """FastAPI dependency: limit requests per authenticated user."""
    from app.routes.deps import get_current_user

    async def _dep(current_user=Depends(get_current_user)) -> None:
        await hit(f"{name}:user:{current_user.id}", limit, window)
    return Depends(_dep)
