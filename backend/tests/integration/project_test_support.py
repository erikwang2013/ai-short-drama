# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Shared helpers for project integration tests."""

import uuid
from datetime import datetime
from types import ModuleType
from typing import Any

from fastapi.testclient import TestClient
from route_test_support import PASSWORD, TEST_EMAIL_DOMAIN
from sqlalchemy import text


def email() -> str:
    return f"user-{uuid.uuid4().hex}{TEST_EMAIL_DOMAIN}"


def register(client: TestClient, addr: str, display_name: str = "Test User") -> dict[str, Any]:
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": addr, "password": PASSWORD, "display_name": display_name},
        headers={"X-Admin-Bootstrap-Token": "test-admin-bootstrap-token"},
    )
    assert resp.status_code == 201, resp.text
    body: dict[str, Any] = resp.json()
    return body


def login(client: TestClient, addr: str) -> dict[str, Any]:
    resp = client.post("/api/v1/auth/login", json={"email": addr, "password": PASSWORD})
    assert resp.status_code == 200, resp.text
    body: dict[str, Any] = resp.json()
    return body


def headers(tokens: dict[str, Any], tenant_id: str | None = None) -> dict[str, str]:
    out = {"Authorization": f"Bearer {tokens['access_token']}"}
    if tenant_id is not None:
        out["X-Tenant-Id"] = tenant_id
    return out


def rows(app_db: ModuleType, sql: str, **params: Any) -> list[Any]:
    with app_db.engine.connect() as conn:
        return list(conn.execute(text(sql), params).all())


def scalar(app_db: ModuleType, sql: str, **params: Any) -> Any:
    with app_db.engine.connect() as conn:
        return conn.execute(text(sql), params).scalar()


def create_team(client: TestClient, tokens: dict[str, Any], name: str = "P1 Studio") -> str:
    resp = client.post(
        "/api/v1/tenants", json={"name": name, "type": "team"}, headers=headers(tokens)
    )
    assert resp.status_code == 201, resp.text
    tid: str = resp.json()["id"]
    return tid


def owner_team(
    client: TestClient, suffix: str = "Owner"
) -> tuple[dict[str, Any], dict[str, Any], str]:
    addr = email()
    user = register(client, addr, f"{suffix} User")
    tokens = login(client, addr)
    team_id = create_team(client, tokens, f"{suffix} Studio")
    return user, tokens, team_id


def add_tenant_member(app_db: ModuleType, tenant_id: str, user_id: str, role: str) -> None:
    with app_db.engine.begin() as conn:
        conn.execute(
            text("INSERT INTO erik_tenant_member (tenant_id, user_id, role) VALUES (:t, :u, :r)"),
            {"t": tenant_id, "u": user_id, "r": role},
        )


def member(
    client: TestClient, app_db: ModuleType, team_id: str, role: str
) -> tuple[dict[str, Any], dict[str, Any], str]:
    addr = email()
    user = register(client, addr)
    tokens = login(client, addr)
    add_tenant_member(app_db, team_id, str(user["id"]), role)
    return user, tokens, addr


def project(client: TestClient, hdrs: dict[str, str], name: str, **extra: Any) -> dict[str, Any]:
    resp = client.post("/api/v1/projects", json={"name": name, **extra}, headers=hdrs)
    assert resp.status_code == 201, resp.text
    body: dict[str, Any] = resp.json()
    return body


def audits(app_db: ModuleType, tenant_id: str, action: str) -> list[Any]:
    return rows(
        app_db,
        "SELECT action, actor_id, target_type, target_id, meta FROM erik_audit_log "
        "WHERE tenant_id = :t AND action = :a ORDER BY id",
        t=tenant_id,
        a=action,
    )


def dt(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def expect(resp: Any, status: int, code: str | None = None) -> None:
    assert resp.status_code == status, resp.text
    if code is not None:
        assert resp.json()["code"] == code, resp.text


def assert_clean(meta: Any) -> None:
    from app.core.audit import assert_payload_clean

    assert_payload_clean(meta)
