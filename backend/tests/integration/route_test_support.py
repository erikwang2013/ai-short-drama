# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Shared helpers for model-route integration tests."""

import base64
import uuid
from types import ModuleType
from typing import Any

from fastapi.testclient import TestClient
from redis import Redis
from sqlalchemy import text

import app.modules.v1.generation.route_resolver as route_resolver

REDIS_DB15 = "redis://127.0.0.1:6379/15"
TEST_EMAIL_DOMAIN = "@example.test"
PASSWORD = "CorrectHorse!1"
ADMIN_EMAIL = "platform-admin@example.test"
PROVIDER_CODE_PREFIX = "m4-"
ENC_KEY = base64.b64encode(bytes(range(32))).decode("ascii")

ENV = {
    "APP_ENV": "test",
    "REDIS_URL": REDIS_DB15,
    "RABBITMQ_URL": "amqp://app:app@127.0.0.1:5672//",
    "S3_ENDPOINT": "http://127.0.0.1:9000",
    "S3_ACCESS_KEY": "test",
    "S3_SECRET_KEY": "test",
    "S3_BUCKET": "media",
    "MEDIA_SIGN_SECRET": "test-sign-secret",
    "JWT_SECRET": "test-jwt-secret-0123456789abcdef0123456789abcdef",
    "APP_BASE_URL": "https://drama.example.test",
    "PLATFORM_ADMIN_EMAILS": ADMIN_EMAIL,
    "PLATFORM_ADMIN_BOOTSTRAP_TOKEN": "test-admin-bootstrap-token",
    "CREDENTIAL_ENC_KEY": ENC_KEY,
}


def _clear_redis_keys() -> None:
    client = Redis.from_url(REDIS_DB15, decode_responses=True)
    try:
        keys = list(client.scan_iter(match=f"rl:*{TEST_EMAIL_DOMAIN}*"))
        keys += list(client.scan_iter(match="routes:*"))
        keys += list(client.scan_iter(match="ent:*"))
        if keys:
            client.delete(*keys)
    finally:
        client.close()


def _cleanup(app_db: ModuleType) -> None:
    with app_db.engine.begin() as conn:
        conn.execute(
            text("DELETE FROM erik_provider WHERE code LIKE :prefix"),
            {"prefix": f"{PROVIDER_CODE_PREFIX}%"},
        )
        conn.execute(
            text(
                "DELETE FROM erik_tenant WHERE id IN ("
                "SELECT tm.tenant_id FROM erik_tenant_member tm "
                "JOIN erik_app_user u ON u.id = tm.user_id "
                "WHERE u.email LIKE :pattern OR u.pending_email LIKE :pattern)"
            ),
            {"pattern": f"%{TEST_EMAIL_DOMAIN}"},
        )
        conn.execute(
            text(
                "DELETE FROM erik_app_user "
                "WHERE email LIKE :pattern OR pending_email LIKE :pattern"
            ),
            {"pattern": f"%{TEST_EMAIL_DOMAIN}"},
        )


def _email() -> str:
    return f"user-{uuid.uuid4().hex}{TEST_EMAIL_DOMAIN}"


def _code() -> str:
    return f"{PROVIDER_CODE_PREFIX}{uuid.uuid4().hex[:12]}"


def _register(client: TestClient, email: str) -> dict[str, Any]:
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": PASSWORD, "display_name": "Test User"},
        headers={"X-Admin-Bootstrap-Token": "test-admin-bootstrap-token"},
    )
    assert resp.status_code == 201, resp.text
    body: dict[str, Any] = resp.json()
    return body


def _login(client: TestClient, email: str) -> dict[str, Any]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert resp.status_code == 200, resp.text
    body: dict[str, Any] = resp.json()
    return body


def _headers(tokens: dict[str, Any], tenant_id: str | None = None) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    if tenant_id is not None:
        headers["X-Tenant-Id"] = tenant_id
    return headers


def _admin(client: TestClient) -> tuple[dict[str, str], dict[str, Any]]:
    user = _register(client, ADMIN_EMAIL)
    return _headers(_login(client, ADMIN_EMAIL)), user


def _scalar(app_db: ModuleType, sql: str, **params: Any) -> Any:
    with app_db.engine.connect() as conn:
        return conn.execute(text(sql), params).scalar()


def _rows(app_db: ModuleType, sql: str, **params: Any) -> list[Any]:
    with app_db.engine.connect() as conn:
        return list(conn.execute(text(sql), params).all())


def _admin_tenant_id(app_db: ModuleType, user_id: str) -> str:
    return str(
        _scalar(
            app_db,
            "SELECT tenant_id FROM erik_tenant_member WHERE user_id = :u LIMIT 1",
            u=user_id,
        )
    )


def _create_provider(
    client: TestClient, headers: dict[str, str], **overrides: Any
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "code": _code(),
        "name": "Mock Provider",
        "adapter": "llm_mock",
        **overrides,
    }
    resp = client.post("/api/v1/admin/providers", json=payload, headers=headers)
    assert resp.status_code == 201, resp.text
    body: dict[str, Any] = resp.json()
    return body


def _create_model(
    client: TestClient,
    headers: dict[str, str],
    provider_id: str,
    *,
    model_key: str = "mock-llm",
    kind: str = "llm",
    **overrides: Any,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model_key": model_key,
        "display_name": model_key,
        "kind": kind,
        **overrides,
    }
    resp = client.post(
        f"/api/v1/admin/providers/{provider_id}/models", json=payload, headers=headers
    )
    assert resp.status_code == 201, resp.text
    body: dict[str, Any] = resp.json()
    return body


def _create_price(
    client: TestClient,
    headers: dict[str, str],
    model_id: str,
    *,
    unit: str = "request",
    unit_price: str = "1.5",
    credit_rate: str = "10",
    currency: str = "CNY",
) -> dict[str, Any]:
    payload = {
        "provider_model_id": model_id,
        "unit": unit,
        "unit_price": unit_price,
        "credit_rate": credit_rate,
        "currency": currency,
        "effective_from": "2020-01-01T00:00:00+00:00",
    }
    resp = client.post("/api/v1/admin/model-prices", json=payload, headers=headers)
    assert resp.status_code == 201, resp.text
    body: dict[str, Any] = resp.json()
    return body


def _create_route(
    client: TestClient,
    headers: dict[str, str],
    model_id: str,
    *,
    kind: str = "llm",
    purpose: str = "script_structure",
    priority: int = 100,
    tenant_id: str | None = None,
    params: dict[str, Any] | None = None,
    enabled: bool = True,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "kind": kind,
        "purpose": purpose,
        "provider_model_id": model_id,
        "priority": priority,
        "params": params or {},
        "enabled": enabled,
    }
    if tenant_id is not None:
        payload["tenant_id"] = tenant_id
    resp = client.post("/api/v1/admin/model-routes", json=payload, headers=headers)
    assert resp.status_code == 201, resp.text
    body: dict[str, Any] = resp.json()
    return body


def _create_team(
    client: TestClient, headers: dict[str, str], *, type_: str = "team"
) -> str:
    resp = client.post(
        "/api/v1/tenants",
        json={"name": f"Route Team {uuid.uuid4().hex[:8]}", "type": type_},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    tid: str = resp.json()["id"]
    return tid


def _resolve(
    tenant_id: str, kind: str, purpose: str, params: dict[str, Any] | None = None
) -> list[Any]:
    from app.core.db import SessionLocal

    with SessionLocal() as session:
        return route_resolver.resolve_candidates(session, tenant_id, kind, purpose, params or {})


def _preview(
    tenant_id: str | None,
    kind: str,
    purpose: str,
    params: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    from app.core.db import SessionLocal

    with SessionLocal() as session:
        return route_resolver.preview_route(session, tenant_id, kind, purpose, params)
