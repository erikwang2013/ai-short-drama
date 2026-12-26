# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Cache-aside helper with TTL jitter, singleflight guard and negative caching.

Loaders receive a Redis client from the caller and return ``CACHE_MISS`` when the
entity does not exist. Misses are cached briefly (NEGATIVE_TTL_S) to avoid
repeated database lookups for missing/empty data. Any Redis error falls open to
the loader, matching the pre-existing cache behavior.
"""

from __future__ import annotations

import logging
import random
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Final, TypeVar

from redis import Redis
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)

NEGATIVE_MARKER: Final = "\x00cache-miss"
NEGATIVE_TTL_S = 8
LOCK_TTL_MS = 5000
LOCK_WAIT_S = 0.5
LOCK_POLL_S = 0.05

_T = TypeVar("_T")


class CacheMiss:
    """Sentinel type returned by a loader (and cache_aside) for a missing value."""


CACHE_MISS: Final = CacheMiss()


def jittered_ttl(ttl_s: int) -> int:
    """Jittered TTL in [0.8 * base, base], at least 1s and never above base."""
    return max(1, int(ttl_s * random.uniform(0.8, 1.0)))


_locks: dict[str, tuple[threading.Lock, int]] = {}
_locks_guard = threading.Lock()


@contextmanager
def _local_lock(key: str) -> Iterator[None]:
    with _locks_guard:
        lock, waiters = _locks.get(key, (threading.Lock(), 0))
        _locks[key] = (lock, waiters + 1)
    lock.acquire()
    try:
        yield
    finally:
        lock.release()
        with _locks_guard:
            current, waiters = _locks[key]
            if waiters <= 1:
                del _locks[key]
            else:
                _locks[key] = (current, waiters - 1)


_RELEASE_LOCK_LUA = """
if redis.call('get', KEYS[1]) == ARGV[1] then
  return redis.call('del', KEYS[1])
end
return 0
"""


def _read(
    client: Redis,
    key: str,
    decode: Callable[[str], _T | CacheMiss | None],
) -> _T | CacheMiss | None:
    raw = client.get(key)
    if raw is None:
        return None
    if isinstance(raw, bytes):
        raw = raw.decode()
    if raw == NEGATIVE_MARKER:
        return CACHE_MISS
    return decode(raw)


def _wait_for_cache(
    client: Redis,
    key: str,
    decode: Callable[[str], _T | CacheMiss | None],
) -> _T | CacheMiss | None:
    deadline = time.monotonic() + LOCK_WAIT_S
    while time.monotonic() < deadline:
        time.sleep(LOCK_POLL_S)
        try:
            cached = _read(client, key, decode)
        except (RedisError, OSError):
            return None
        if cached is not None:
            return cached
    return None


def cache_aside(
    key: str,
    loader: Callable[[], _T | CacheMiss],
    *,
    ttl_s: int,
    redis: Redis | None,
    decode: Callable[[str], _T | CacheMiss | None],
    encode: Callable[[_T], str],
    encode_miss: Callable[[], str] | None = None,
    negative_ttl_s: int = NEGATIVE_TTL_S,
) -> _T | CacheMiss:
    """Return cached value or rebuild once via loader (singleflight).

    ``redis=None`` means the cache backend is unavailable: run the loader directly.
    A negative entry is stored for ``negative_ttl_s``; ``encode_miss`` lets callers
    embed cache version tags in the negative payload when invalidation matters.
    """
    if redis is None:
        return loader()
    try:
        cached = _read(redis, key, decode)
    except (RedisError, OSError):
        return loader()
    if cached is not None:
        return cached

    with _local_lock(key):
        try:
            cached = _read(redis, key, decode)
        except (RedisError, OSError):
            return loader()
        if cached is not None:
            return cached

        token = uuid.uuid4().hex
        lock_key = f"lock:{key}"
        redis_locked = False
        try:
            redis_locked = bool(redis.set(lock_key, token, nx=True, px=LOCK_TTL_MS))
        except (RedisError, OSError):
            redis_locked = False
        if not redis_locked:
            polled = _wait_for_cache(redis, key, decode)
            if polled is not None:
                return polled

        try:
            value = loader()
            if isinstance(value, CacheMiss):
                payload = encode_miss() if encode_miss is not None else NEGATIVE_MARKER
                write_ttl = jittered_ttl(negative_ttl_s)
            else:
                payload = encode(value)
                write_ttl = jittered_ttl(ttl_s)
            try:
                redis.set(key, payload, ex=write_ttl)
            except (RedisError, OSError):
                logger.warning("cache write failed", extra={"cache_key": key})
            return value
        finally:
            if redis_locked:
                try:
                    redis.eval(_RELEASE_LOCK_LUA, 1, lock_key, token)
                except (RedisError, OSError):
                    logger.warning("cache lock release failed", extra={"cache_key": key})
