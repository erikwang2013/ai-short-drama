# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Unit tests for the global API rate limit middleware."""

import uuid
from collections.abc import Iterator
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from redis import Redis

from app.core import entitlements as entitlements_module
from app.core.config import get_settings
from app.core.middleware import ApiRateLimitMiddleware
from app.core.security import create_access_token
from app.main import create_app

REDIS_DB15 = "redis://127.0.0.1:6379/15"
ENV = {
    "APP_ENV": "test",
    "DATABASE_URL": "postgresql+psycopg://app:app@127.0.0.1:6432/app",
    "REDIS_URL": REDIS_DB15,
    "RABBITMQ_URL": "amqp://guest:guest@127.0.0.1:5672//",
    "S3_ENDPOINT": "http://127.0.0.1:9000",
    "S3_ACCESS_KEY": "test",
    "S3_SECRET_KEY": "test",
    "S3_BUCKET": "media",
    "MEDIA_SIGN_SECRET": "test-sign-secret",
    "JWT_SECRET": "test-jwt-secret-0123456789abcdef0123456789abcdef",
}


@pytest.fixture()
def api_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    for key, value in ENV.items():
        monkeypatch.setenv(key, value)
    for key in (
        "TRUSTED_PROXIES",
        "API_RATE_LIMIT_ENABLED",
        "API_RATE_LIMIT_PER_MINUTE",
        "RATE_LIMIT_FAIL_CLOSED",
    ):
        monkeypatch.delenv(key, raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture()
def redis_db15() -> Iterator[Redis]:
    client = Redis.from_url(REDIS_DB15, decode_responses=True, socket_timeout=1)
    keys = list(client.scan_iter(match="rl:api:*"))
    if keys:
        client.delete(*keys)
    yield client
    keys = list(client.scan_iter(match="rl:api:*"))
    if keys:
        client.delete(*keys)
    client.close()


def _set_limit(monkeypatch: pytest.MonkeyPatch, limit: int) -> None:
    monkeypatch.setenv("API_RATE_LIMIT_PER_MINUTE", str(limit))
    get_settings.cache_clear()


def test_ip_limit_returns_429_envelope_with_headers(
    api_env: None, redis_db15: Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_limit(monkeypatch, 2)
    ip = "198.51.100.10"
    client = TestClient(create_app(), client=(ip, 50000))
    assert client.get("/api/v1/does-not-exist").status_code == 404
    assert client.get("/api/v1/does-not-exist").status_code == 404
    blocked = client.get(
        "/api/v1/does-not-exist", headers={"X-Request-Id": "rl-test-1"}
    )
    assert blocked.status_code == 429
    body = blocked.json()
    assert body["code"] == "RATE_LIMITED"
    assert body["message"] == "Rate limit exceeded"
    assert body["request_id"] == "rl-test-1"
    assert blocked.headers["x-request-id"] == "rl-test-1"
    assert body["details"]["retry_after"] == 60
    assert blocked.headers["retry-after"] == "60"
    assert blocked.headers["x-api-version"] == "v1"
    assert blocked.headers["x-content-type-options"] == "nosniff"
    assert "default-src 'none'" in blocked.headers["content-security-policy"]
    assert redis_db15.exists(f"rl:api:ip:{ip}")


def test_ip_limit_skips_options_health_and_disabled(
    api_env: None, redis_db15: Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_limit(monkeypatch, 1)
    ip = "198.51.100.11"
    client = TestClient(create_app(), client=(ip, 50000))
    assert client.get("/api/v1/does-not-exist").status_code == 404
    assert client.get("/api/v1/does-not-exist").status_code == 429
    assert client.options("/api/v1/does-not-exist").status_code != 429
    assert client.get("/healthz").status_code == 200

    monkeypatch.setenv("API_RATE_LIMIT_ENABLED", "false")
    get_settings.cache_clear()
    disabled_ip = "198.51.100.12"
    other = TestClient(create_app(), client=(disabled_ip, 50000))
    assert other.get("/api/v1/does-not-exist").status_code == 404
    assert other.get("/api/v1/does-not-exist").status_code == 404
    assert not redis_db15.exists(f"rl:api:ip:{disabled_ip}")


def test_tenant_api_rpm_enforced_via_entitlements(
    api_env: None, redis_db15: Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_limit(monkeypatch, 1000)
    monkeypatch.setattr(
        entitlements_module,
        "resolve_entitlements",
        lambda session, tenant_id: SimpleNamespace(
            limits=SimpleNamespace(api_rpm=2)
        ),
    )
    ip = "198.51.100.13"
    tenant_id = uuid.uuid4()
    token = create_access_token(uuid.uuid4(), tenant_id, auth_version=1)
    client = TestClient(create_app(), client=(ip, 50000))
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/v1/does-not-exist", headers=headers).status_code == 404
    assert client.get("/api/v1/does-not-exist", headers=headers).status_code == 404
    blocked = client.get("/api/v1/does-not-exist", headers=headers)
    assert blocked.status_code == 429
    body = blocked.json()
    assert body["code"] == "RATE_LIMITED"
    assert body["details"]["retry_after"] >= 1
    assert int(blocked.headers["retry-after"]) >= 1
    assert redis_db15.exists(f"rl:api:tenant:{tenant_id}")
    assert redis_db15.exists(f"rl:api:ip:{ip}")


def test_tenant_limit_zero_and_invalid_bearer_do_not_apply_tenant_cap(
    api_env: None, redis_db15: Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_limit(monkeypatch, 1000)
    seen: list[uuid.UUID] = []

    def _resolve(session: object, tenant_id: uuid.UUID) -> SimpleNamespace:
        seen.append(tenant_id)
        return SimpleNamespace(limits=SimpleNamespace(api_rpm=0))

    monkeypatch.setattr(entitlements_module, "resolve_entitlements", _resolve)
    ip = "198.51.100.14"
    tenant_id = uuid.uuid4()
    token = create_access_token(uuid.uuid4(), tenant_id, auth_version=1)
    client = TestClient(create_app(), client=(ip, 50000))
    for _ in range(3):
        resp = client.get(
            "/api/v1/does-not-exist", headers={"Authorization": f"Bearer {token}"}
        )
        assert resp.status_code == 404
    assert seen == [tenant_id] * 3
    assert not redis_db15.exists(f"rl:api:tenant:{tenant_id}")

    bad = client.get(
        "/api/v1/does-not-exist", headers={"Authorization": "Bearer not-a-jwt"}
    )
    assert bad.status_code == 404
    assert seen == [tenant_id] * 3


def test_redis_outage_fail_open_vs_fail_closed(
    api_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:1/15")
    _set_limit(monkeypatch, 1)
    ip = "198.51.100.15"
    client = TestClient(create_app(), client=(ip, 50000))
    assert client.get("/api/v1/does-not-exist").status_code == 404

    monkeypatch.setenv("RATE_LIMIT_FAIL_CLOSED", "true")
    get_settings.cache_clear()
    blocked = client.get("/api/v1/does-not-exist")
    assert blocked.status_code == 429
    body = blocked.json()
    assert body["code"] == "RATE_LIMITED"
    assert body["details"]["retry_after"] == 60
    assert blocked.headers["retry-after"] == "60"
    assert body["request_id"] == blocked.headers["x-request-id"]


def test_middleware_generates_request_id_without_request_id_middleware(
    api_env: None, redis_db15: Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_limit(monkeypatch, 1)

    async def ok_app(scope: dict, receive: object, send: object) -> None:
        await send(  # type: ignore[misc]
            {"type": "http.response.start", "status": 200, "headers": []}
        )
        await send({"type": "http.response.body", "body": b"{}"})  # type: ignore[misc]

    client = TestClient(
        ApiRateLimitMiddleware(ok_app), client=("198.51.100.16", 50000)  # type: ignore[arg-type]
    )
    assert client.get("/api/v1/ping").status_code == 200
    blocked = client.get("/api/v1/ping")
    assert blocked.status_code == 429
    body = blocked.json()
    assert body["request_id"]
    assert body["request_id"] == blocked.headers["x-request-id"]
    assert blocked.headers["x-api-version"] == "v1"
