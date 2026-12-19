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


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _local_hit(key: str, window: int) -> int:
    now = time.monotonic()
    count, start = _local.get(key, (0, now))
    if now - start >= window:
        count, start = 0, now
    count += 1
    _local[key] = (count, start)
    _local.move_to_end(key)
    while len(_local) > _MAX_LOCAL_KEYS:
        _local.popitem(last=False)
    return count


async def hit(key: str, limit: int, window: int) -> None:
    """Count one request for `key`; raise 429 once `limit` is passed within `window` seconds."""
    if not settings.RATE_LIMIT_ENABLED:
        return
    count: int | None = None
    try:
        from app.services import presence
        client = presence.redis_client
        if client is not None:
            rkey = f"ratelimit:{key}"
            count = await client.incr(rkey)
            if count == 1:
                await client.expire(rkey, window)
    except Exception as exc:  # Redis hiccup: fall back to local counting
        logger.warning("Rate limiter Redis error, using local counter: %s", exc)
        count = None
    if count is None:
        count = _local_hit(key, window)
    if count > limit:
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
