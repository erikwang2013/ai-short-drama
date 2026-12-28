# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Fixtures for model-route integration tests."""

import os
from collections.abc import Iterator
from types import ModuleType

import pytest
from fastapi.testclient import TestClient
from redis import Redis
from route_test_support import ENV, REDIS_DB15, _cleanup, _clear_redis_keys

from app.core.config import get_settings
from app.main import create_app


@pytest.fixture()
def route_client(pg_url: str, app_db: ModuleType) -> Iterator[TestClient]:
    saved = {key: os.environ.get(key) for key in ENV}
    os.environ.update(ENV)
    get_settings.cache_clear()
    _clear_redis_keys()
    client = TestClient(create_app())
    try:
        yield client
    finally:
        _cleanup(app_db)
        _clear_redis_keys()
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        get_settings.cache_clear()


@pytest.fixture()
def redis_db15() -> Iterator[Redis]:
    client = Redis.from_url(REDIS_DB15, decode_responses=True)
    try:
        yield client
    finally:
        client.close()


@pytest.fixture()
def project_client(route_client: TestClient) -> TestClient:
    # Projects share the route_client env, Redis key scope and @example.test cleanup.
    return route_client


@pytest.fixture(autouse=True)
def _clear_register_rate_limit() -> Iterator[None]:
    """Registration rate limits are keyed by client IP; TestClient shares one bucket."""
    client = Redis.from_url(REDIS_DB15, decode_responses=True, socket_timeout=1)
    def _clear() -> None:
        try:
            keys = list(client.scan_iter(match="rl:register:*"))
            if keys:
                client.delete(*keys)
        except Exception:
            pass
    _clear()
    try:
        yield
    finally:
        _clear()
        client.close()
