# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Unit tests for cache-aside jitter, singleflight, negative caching and fallback."""

import json
import threading
import time
import uuid
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from redis import Redis

from app.core.cache import (
    CACHE_MISS,
    LOCK_WAIT_S,
    NEGATIVE_MARKER,
    CacheMiss,
    cache_aside,
    jittered_ttl,
)

REDIS_DB15 = "redis://127.0.0.1:6379/15"


@pytest.fixture()
def redis_db15() -> Iterator[Redis]:
    client = Redis.from_url(REDIS_DB15, decode_responses=True, socket_timeout=1)
    _clear(client)
    yield client
    _clear(client)
    client.close()


def _clear(client: Redis) -> None:
    keys = list(client.scan_iter(match="cachetest:*"))
    keys += list(client.scan_iter(match="lock:cachetest:*"))
    if keys:
        client.delete(*keys)


def _key(name: str) -> str:
    return f"cachetest:{name}:{uuid.uuid4().hex}"


def _decode(raw: str) -> Any:
    return json.loads(raw)


def _encode(value: Any) -> str:
    return json.dumps(value)


def test_jittered_ttl_stays_within_bounds(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.core.cache.random.uniform", lambda low, high: low)
    assert jittered_ttl(60) == 48
    assert jittered_ttl(1) == 1
    monkeypatch.setattr("app.core.cache.random.uniform", lambda low, high: high)
    assert jittered_ttl(60) == 60
    for base in (1, 5, 8, 60):
        for _ in range(50):
            ttl = jittered_ttl(base)
            assert 1 <= ttl <= base


def test_cache_aside_singleflight_loads_once_under_concurrency(
    redis_db15: Redis,
) -> None:
    key = _key("singleflight")
    calls = 0
    calls_lock = threading.Lock()

    def loader() -> dict[str, int]:
        nonlocal calls
        with calls_lock:
            calls += 1
        time.sleep(0.1)
        return {"value": 42}

    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = [
            pool.submit(
                cache_aside,
                key,
                loader,
                ttl_s=60,
                redis=redis_db15,
                decode=_decode,
                encode=_encode,
            )
            for _ in range(6)
        ]
        results = [future.result(timeout=5) for future in futures]

    assert results == [{"value": 42}] * 6
    assert calls == 1
    assert 0 < redis_db15.ttl(key) <= 60
    assert not redis_db15.exists(f"lock:{key}")


def test_cache_aside_negative_cache_hit_and_ttl(redis_db15: Redis) -> None:
    key = _key("miss")
    calls = 0

    def loader() -> CacheMiss:
        nonlocal calls
        calls += 1
        return CACHE_MISS

    first = cache_aside(
        key, loader, ttl_s=60, redis=redis_db15, decode=_decode, encode=_encode
    )
    assert isinstance(first, CacheMiss)
    assert redis_db15.get(key) == NEGATIVE_MARKER
    ttl = redis_db15.ttl(key)
    assert 5 <= ttl <= 10

    second = cache_aside(
        key, loader, ttl_s=60, redis=redis_db15, decode=_decode, encode=_encode
    )
    assert isinstance(second, CacheMiss)
    assert calls == 1
    assert not redis_db15.exists(f"lock:{key}")


def test_cache_aside_versioned_negative_payload_invalidates_on_version_bump(
    redis_db15: Redis,
) -> None:
    key = _key("versioned")
    version = "v0"
    calls = 0

    def decode(raw: str) -> Any:
        data = json.loads(raw)
        if data.get("v") != version:
            return None
        return CACHE_MISS if data.get("miss") else data["value"]

    def loader() -> Any:
        nonlocal calls
        calls += 1
        return CACHE_MISS if calls == 1 else ["fresh"]

    first = cache_aside(
        key,
        loader,
        ttl_s=60,
        redis=redis_db15,
        decode=decode,
        encode=lambda value: json.dumps({"v": version, "value": value}),
        encode_miss=lambda: json.dumps({"v": version, "miss": True}),
    )
    assert isinstance(first, CacheMiss)
    assert 0 < redis_db15.ttl(key) <= 10

    second = cache_aside(
        key,
        loader,
        ttl_s=60,
        redis=redis_db15,
        decode=decode,
        encode=lambda value: json.dumps({"v": version, "value": value}),
        encode_miss=lambda: json.dumps({"v": version, "miss": True}),
    )
    assert isinstance(second, CacheMiss)
    assert calls == 1

    version = "v1"
    third = cache_aside(
        key,
        loader,
        ttl_s=60,
        redis=redis_db15,
        decode=decode,
        encode=lambda value: json.dumps({"v": version, "value": value}),
        encode_miss=lambda: json.dumps({"v": version, "miss": True}),
    )
    assert third == ["fresh"]
    assert calls == 2


def test_cache_aside_redis_error_falls_back_to_loader() -> None:
    broken = Redis.from_url(
        "redis://127.0.0.1:1/15", socket_connect_timeout=0.1, socket_timeout=0.1
    )
    result = cache_aside(
        _key("down"),
        lambda: {"ok": True},
        ttl_s=60,
        redis=broken,
        decode=_decode,
        encode=_encode,
    )
    assert result == {"ok": True}

    none_result = cache_aside(
        _key("none"),
        lambda: {"ok": "no-redis"},
        ttl_s=60,
        redis=None,
        decode=_decode,
        encode=_encode,
    )
    assert none_result == {"ok": "no-redis"}
    broken.close()


def test_cache_aside_waits_for_foreign_lock_then_falls_back(
    redis_db15: Redis,
) -> None:
    key = _key("foreign-lock")
    lock_key = f"lock:{key}"
    redis_db15.set(lock_key, "other-process", px=5000)
    calls = 0

    def loader() -> dict[str, str]:
        nonlocal calls
        calls += 1
        return {"source": "loader"}

    started = time.monotonic()
    result = cache_aside(
        key, loader, ttl_s=60, redis=redis_db15, decode=_decode, encode=_encode
    )
    elapsed = time.monotonic() - started
    assert result == {"source": "loader"}
    assert calls == 1
    assert elapsed >= LOCK_WAIT_S * 0.7
    # We never owned the foreign lock, so it must be left intact.
    assert redis_db15.get(lock_key) == "other-process"
