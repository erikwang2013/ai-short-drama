# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Redis sliding-window rate limiter (fail-open by default, optional fail-closed)."""

import logging
import time
import uuid
from dataclasses import dataclass

from redis import Redis
from redis.exceptions import RedisError

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_SLIDING_WINDOW_LUA = """
local now = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now - window)
local count = redis.call('ZCARD', KEYS[1])
if count >= limit then
  local oldest = redis.call('ZRANGE', KEYS[1], 0, 0, 'WITHSCORES')
  local retry = math.ceil(window - (now - tonumber(oldest[2])))
  if retry < 0 then retry = 0 end
  return {0, count, retry}
end
redis.call('ZADD', KEYS[1], now, ARGV[4])
redis.call('EXPIRE', KEYS[1], math.ceil(window))
return {1, count + 1, 0}
"""


@dataclass(frozen=True)
class RateLimitResult:
    allowed: bool
    limit: int
    remaining: int
    retry_after_s: float


_clients: dict[str, Redis] = {}


def _default_client() -> Redis:
    url = get_settings().REDIS_URL
    client = _clients.get(url)
    if client is None:
        client = Redis.from_url(
            url, decode_responses=True, socket_connect_timeout=0.5, socket_timeout=0.5
        )
        _clients[url] = client
    return client


def _key(key: str) -> str:
    return f"rl:{key}"


def hit(
    key: str,
    limit: int,
    window_s: int,
    redis: Redis | None = None,
    *,
    fail_closed: bool = False,
) -> RateLimitResult:
    client = redis if redis is not None else _default_client()
    now = time.time()
    try:
        raw = client.eval(
            _SLIDING_WINDOW_LUA,
            1,
            _key(key),
            now,
            window_s,
            limit,
            f"{now}:{uuid.uuid4().hex}",
        )
    except (RedisError, OSError):
        if fail_closed:
            logger.warning(
                "rate limit backend unavailable, failing closed", extra={"rl_key": key}
            )
            return RateLimitResult(
                allowed=False, limit=limit, remaining=0, retry_after_s=float(window_s)
            )
        logger.warning("rate limit backend unavailable, failing open", extra={"rl_key": key})
        return RateLimitResult(allowed=True, limit=limit, remaining=limit, retry_after_s=0.0)
    allowed = bool(int(raw[0]))
    count = int(raw[1])
    retry_after = max(0.0, float(raw[2]))
    return RateLimitResult(
        allowed=allowed,
        limit=limit,
        remaining=max(0, limit - count),
        retry_after_s=0.0 if allowed else retry_after,
    )


def reset(key: str, redis: Redis | None = None) -> None:
    client = redis if redis is not None else _default_client()
    try:
        client.delete(_key(key))
    except (RedisError, OSError):
        logger.warning("rate limit reset failed", extra={"rl_key": key})


def progressive_delay(failures: int, base_s: float = 0.25, max_s: float = 2.0) -> float:
    """Exponential backoff for consecutive failed logins, capped at max_s."""
    if failures <= 0:
        return 0.0
    return min(base_s * 2 ** (failures - 1), max_s)
