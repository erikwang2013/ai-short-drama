# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""API conventions: error envelope, request id, real client IP, security headers, cursors."""

import asyncio
import base64
import json
import logging
import re
import uuid
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from redis import Redis
from starlette.requests import Request as StarletteRequest

from app.core.config import get_settings
from app.core.errors import AppError, unhandled_exception_handler
from app.core.middleware import client_ip
from app.core.pagination import decode_cursor, encode_cursor
from app.core.ratelimit import hit
from app.main import create_app

REDIS_DB15 = "redis://127.0.0.1:6379/15"
LIMIT_KEY_PREFIX = "api-conventions-test"
SOCKET_IP = "203.0.113.5"
PROXY_IP = "203.0.113.9"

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
    monkeypatch.delenv("TRUSTED_PROXIES", raising=False)
    monkeypatch.delenv("MAX_REQUEST_BODY_BYTES", raising=False)
    for key in ("API_RATE_LIMIT_ENABLED", "API_RATE_LIMIT_PER_MINUTE", "RATE_LIMIT_FAIL_CLOSED"):
        monkeypatch.delenv(key, raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture()
def redis_db15() -> Iterator[Redis]:
    client = Redis.from_url(REDIS_DB15, decode_responses=True, socket_timeout=1)
    keys = [
        f"rl:{LIMIT_KEY_PREFIX}:{SOCKET_IP}",
        f"rl:{LIMIT_KEY_PREFIX}:1.2.3.4",
        f"rl:{LIMIT_KEY_PREFIX}:{PROXY_IP}",
    ]
    client.delete(*keys)
    yield client
    client.delete(*keys)
    client.close()


def _rate_limited_app() -> FastAPI:
    app = create_app()

    @app.post("/api/v1/_test/limit")
    def _limit(request: Request) -> dict[str, str]:
        ip = client_ip(request)
        result = hit(f"{LIMIT_KEY_PREFIX}:{ip}", 2, 60)
        if not result.allowed:
            raise AppError(
                "RATE_LIMITED", "Too many requests", 429, headers={"Retry-After": "60"}
            )
        return {"ip": ip}

    return app


def test_not_found_uses_unified_error_envelope(api_env: None) -> None:
    resp = TestClient(create_app()).get("/api/v1/does-not-exist")
    assert resp.status_code == 404
    body = resp.json()
    assert body["code"] == "NOT_FOUND"
    assert body["message"]
    assert body["request_id"] == resp.headers["x-request-id"]
    assert resp.headers["x-request-id"]
    assert resp.headers["x-content-type-options"] == "nosniff"


def test_client_request_id_echoed_when_valid(api_env: None) -> None:
    client = TestClient(create_app())
    resp = client.get("/healthz", headers={"X-Request-Id": "abc_123.XYZ-9"})
    assert resp.status_code == 200
    assert resp.headers["x-request-id"] == "abc_123.XYZ-9"

    error = client.get(
        "/api/v1/does-not-exist", headers={"X-Request-Id": "trace-42"}
    )
    assert error.headers["x-request-id"] == "trace-42"
    assert error.json()["request_id"] == "trace-42"


@pytest.mark.parametrize(
    "bad_id", ["bad id", "x" * 65, "abc/def", "abc:def", "id\n", ""]
)
def test_invalid_client_request_id_is_replaced(api_env: None, bad_id: str) -> None:
    client = TestClient(create_app())
    resp = client.get("/healthz", headers={"X-Request-Id": bad_id})
    rid = resp.headers["x-request-id"]
    assert rid != bad_id
    assert re.fullmatch(r"[A-Za-z0-9._-]{1,64}", rid)


def test_api_version_header_only_on_v1_routes(api_env: None) -> None:
    client = TestClient(create_app())
    assert "x-api-version" not in client.get("/healthz").headers
    assert client.get("/api/v1/does-not-exist").headers["x-api-version"] == "v1"


def test_client_ip_ignores_xff_from_untrusted_peer(api_env: None) -> None:
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/",
        "headers": [(b"x-forwarded-for", b"1.2.3.4")],
        "client": ("198.51.100.7", 4321),
    }
    assert client_ip(StarletteRequest(scope)) == "198.51.100.7"


def test_client_ip_falls_back_when_peer_invalid(api_env: None) -> None:
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/",
        "headers": [(b"x-forwarded-for", b"1.2.3.4")],
        "client": ("testclient", 50000),
    }
    assert client_ip(StarletteRequest(scope)) == "unknown"


def test_client_ip_malformed_xff_stops_and_falls_back(
    api_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TRUSTED_PROXIES", "10.0.0.0/8")
    get_settings.cache_clear()

    def _ip(peer: str, xff: str) -> str:
        scope = {
            "type": "http",
            "method": "GET",
            "path": "/",
            "headers": [(b"x-forwarded-for", xff.encode())],
            "client": (peer, 1234),
        }
        return client_ip(StarletteRequest(scope))

    # Rightmost hop malformed: do not keep walking left to an attacker-supplied IP.
    assert _ip("10.1.2.3", "203.0.113.5, not-an-ip") == "10.1.2.3"
    assert _ip("10.1.2.3", "203.0.113.5, not-an-ip, 10.0.0.7") == "10.1.2.3"
    assert _ip("198.51.100.7", "203.0.113.5, not-an-ip") == "198.51.100.7"


def test_client_ip_unwraps_ipv4_mapped_ipv6_for_trusted_proxy(
    api_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TRUSTED_PROXIES", "10.0.0.0/8")
    get_settings.cache_clear()
    mapped_peer = {
        "type": "http",
        "method": "GET",
        "path": "/",
        "headers": [(b"x-forwarded-for", b"203.0.113.5")],
        "client": ("::ffff:10.1.2.3", 1234),
    }
    assert client_ip(StarletteRequest(mapped_peer)) == "203.0.113.5"
    mapped_xff = {
        "type": "http",
        "method": "GET",
        "path": "/",
        "headers": [(b"x-forwarded-for", b"::ffff:203.0.113.5")],
        "client": ("10.1.2.3", 1234),
    }
    assert client_ip(StarletteRequest(mapped_xff)) == "203.0.113.5"


def test_client_ip_returns_leftmost_when_all_xff_hops_are_trusted(
    api_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TRUSTED_PROXIES", "10.0.0.0/8")
    get_settings.cache_clear()
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/",
        "headers": [(b"x-forwarded-for", b"10.9.8.7")],
        "client": ("10.1.2.3", 1234),
    }
    assert client_ip(StarletteRequest(scope)) == "10.9.8.7"


def test_forged_xff_ignored_and_rate_limit_counts_by_socket_ip(
    api_env: None, redis_db15: Redis
) -> None:
    client = TestClient(_rate_limited_app(), client=(SOCKET_IP, 50000))
    first = client.post("/api/v1/_test/limit", headers={"X-Forwarded-For": "1.2.3.4"})
    second = client.post("/api/v1/_test/limit", headers={"X-Forwarded-For": "5.6.7.8"})
    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["ip"] == SOCKET_IP
    assert second.json()["ip"] == SOCKET_IP

    limited = client.post("/api/v1/_test/limit", headers={"X-Forwarded-For": "9.9.9.9"})
    assert limited.status_code == 429
    body = limited.json()
    assert body["code"] == "RATE_LIMITED"
    assert body["request_id"] == limited.headers["x-request-id"]
    assert limited.headers["retry-after"] == "60"
    assert redis_db15.exists(f"rl:{LIMIT_KEY_PREFIX}:{SOCKET_IP}")
    assert not redis_db15.exists(f"rl:{LIMIT_KEY_PREFIX}:1.2.3.4")


def test_trusted_proxy_honors_rightmost_non_proxy_xff(
    api_env: None, redis_db15: Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TRUSTED_PROXIES", "10.0.0.0/8, 192.168.0.0/16")
    get_settings.cache_clear()
    client = TestClient(_rate_limited_app(), client=("10.1.2.3", 50000))
    resp = client.post(
        "/api/v1/_test/limit",
        headers={"X-Forwarded-For": f"1.2.3.4, {PROXY_IP}, 10.0.0.7"},
    )
    assert resp.status_code == 200
    assert resp.json()["ip"] == PROXY_IP
    assert redis_db15.exists(f"rl:{LIMIT_KEY_PREFIX}:{PROXY_IP}")


def test_oversized_body_returns_413_unified_envelope(
    api_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MAX_REQUEST_BODY_BYTES", "16")
    get_settings.cache_clear()
    app = create_app()

    @app.post("/api/v1/_test/echo")
    async def _echo(request: Request) -> dict[str, bool]:
        await request.body()
        return {"ok": True}

    client = TestClient(app)
    resp = client.post("/api/v1/_test/echo", content=b"x" * 64)
    assert resp.status_code == 413
    body = resp.json()
    assert body["code"] == "PAYLOAD_TOO_LARGE"
    assert body["request_id"] == resp.headers["x-request-id"]
    assert resp.headers["x-api-version"] == "v1"

    def _chunks() -> Iterator[bytes]:
        yield b"x" * 32
        yield b"x" * 32

    chunked = client.post("/api/v1/_test/echo", content=_chunks())
    assert chunked.status_code == 413
    assert chunked.json()["code"] == "PAYLOAD_TOO_LARGE"

    small = client.post("/api/v1/_test/echo", content=b"ok")
    assert small.status_code == 200
    assert small.json() == {"ok": True}


def test_security_headers_present(api_env: None) -> None:
    resp = TestClient(create_app()).get("/healthz")
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "default-src 'none'" in resp.headers["content-security-policy"]
    assert "frame-ancestors 'none'" in resp.headers["content-security-policy"]
    assert "strict-transport-security" not in resp.headers


def test_hsts_enabled_for_production_non_localhost(
    api_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv(
        "CREDENTIAL_ENC_KEY", base64.b64encode(bytes(range(32))).decode()
    )
    monkeypatch.setenv("MEDIA_SIGN_SECRET", "production-sign-secret-0123456789abcdef")
    monkeypatch.setenv("CLAMAV_ENABLED", "true")
    monkeypatch.setenv("APP_BASE_URL", "https://app.example.com")
    monkeypatch.setenv("S3_PUBLIC_ORIGIN", "https://upload.example.com")
    get_settings.cache_clear()
    prod = TestClient(create_app(), base_url="https://api.example.com")
    resp = prod.get("/healthz")
    assert "max-age=31536000" in resp.headers["strict-transport-security"]

    local = TestClient(create_app(), base_url="http://localhost:8000").get("/healthz")
    assert "strict-transport-security" not in local.headers


def test_validation_error_uses_unified_envelope(api_env: None) -> None:
    app = create_app()

    @app.post("/api/v1/_test/validate")
    def _validate(payload: dict[str, int]) -> dict[str, int]:
        return payload

    resp = TestClient(app).post(
        "/api/v1/_test/validate", json={"count": "not-an-int"}
    )
    assert resp.status_code == 422
    body = resp.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert body["request_id"] == resp.headers["x-request-id"]
    assert "errors" in body["details"]


def test_unhandled_exception_uses_unified_envelope(api_env: None) -> None:
    app = create_app()

    @app.get("/api/v1/_test/boom")
    def _boom() -> None:
        raise RuntimeError("secret boom detail")

    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/api/v1/_test/boom", headers={"X-Request-Id": "boom-1"})
    assert resp.status_code == 500
    body = resp.json()
    assert body == {
        "code": "INTERNAL_ERROR",
        "message": "Internal server error",
        "request_id": "boom-1",
    }
    assert resp.headers["x-request-id"] == "boom-1"
    assert resp.headers["x-api-version"] == "v1"
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert "secret boom detail" not in resp.text


def test_unhandled_exception_log_and_response_share_generated_request_id(
    caplog: pytest.LogCaptureFixture,
) -> None:
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/api/v1/_test/boom",
        "headers": [],
        "query_string": b"",
        "scheme": "http",
        "server": ("testserver", 80),
    }
    request = StarletteRequest(scope)
    with caplog.at_level(logging.ERROR):
        response = asyncio.run(unhandled_exception_handler(request, RuntimeError("boom")))
    body = json.loads(response.body)
    assert body["request_id"] == response.headers["x-request-id"]
    records = [r for r in caplog.records if r.getMessage() == "unhandled exception"]
    assert records and records[0].request_id == body["request_id"]


def test_cursor_roundtrip_preserves_microseconds_utc() -> None:
    dt = datetime(2026, 12, 26, 8, 9, 10, 123456, tzinfo=timezone.utc)
    item_id = uuid.uuid4()
    token = encode_cursor(dt, item_id)
    assert "=" not in token
    assert "+" not in token
    assert "/" not in token

    decoded_dt, decoded_id = decode_cursor(token)
    assert decoded_dt == dt
    assert decoded_dt.tzinfo == timezone.utc
    assert decoded_dt.microsecond == 123456
    assert decoded_id == item_id

    shifted = datetime(
        2026, 1, 2, 3, 4, 5, 6, tzinfo=timezone(timedelta(hours=8))
    )
    normalized_dt, _ = decode_cursor(encode_cursor(shifted, item_id))
    assert normalized_dt == shifted
    assert normalized_dt.tzinfo == timezone.utc


@pytest.mark.parametrize(
    "bad_cursor",
    [
        "",
        "not-base64!!",
        "Zm9v",
        "e30",
        "eyJ0Ijoibm90LWEtZGF0ZSIsImkiOiJ4In0",
        "eyJ0IjoiMjAyNi0xMi0yNlQwMDowMDowMCIsImkiOiIwMDAwMDAwMC0wMDAwLTAwMDAtMDAwMC0wMDAwMDAwMDAwMDAifQ",
    ],
)
def test_invalid_cursor_raises_app_error(bad_cursor: str) -> None:
    with pytest.raises(AppError) as exc_info:
        decode_cursor(bad_cursor)
    assert exc_info.value.code == "INVALID_CURSOR"
    assert exc_info.value.status_code == 400
