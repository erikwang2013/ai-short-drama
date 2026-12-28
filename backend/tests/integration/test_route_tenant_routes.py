# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Integration tests for tenant route chains and route-chain cache behavior."""

import uuid
from types import ModuleType
from typing import Any

import pytest
from fastapi.testclient import TestClient
from redis import Redis
from redis.exceptions import RedisError
from route_test_support import (
    _admin,
    _admin_tenant_id,
    _create_model,
    _create_price,
    _create_provider,
    _create_route,
    _create_team,
    _email,
    _headers,
    _login,
    _register,
    _resolve,
    _rows,
    _scalar,
)
from sqlalchemy import text

import app.modules.v1.generation.route_cache as route_cache
import app.modules.v1.generation.route_resolver as route_resolver
from app.core.errors import AppError


def test_tenant_routes_feature_gate_replacement_isolation_and_audit(
    route_client: TestClient, app_db: ModuleType
) -> None:
    headers, admin = _admin(route_client)
    provider = _create_provider(route_client, headers)
    m1 = _create_model(route_client, headers, provider["id"], model_key="tenant-1")
    m2 = _create_model(route_client, headers, provider["id"], model_key="tenant-2")
    _create_price(route_client, headers, m1["id"])
    _create_price(route_client, headers, m2["id"])

    team = _create_team(route_client, headers, type_="team")
    team_headers = {**headers, "X-Tenant-Id": team}
    path = "/api/v1/tenants/current/model-routes"
    chain: dict[str, Any] = {
        "kind": "llm",
        "purpose": "storyboard",
        "routes": [{"provider_model_id": m1["id"], "priority": 10}],
    }
    denied_get = route_client.get(path, headers=team_headers)
    assert denied_get.status_code == 403 and denied_get.json()["code"] == "FORBIDDEN"
    denied_put = route_client.put(path, json=chain, headers=team_headers)
    assert denied_put.status_code == 403 and denied_put.json()["code"] == "FORBIDDEN"
    assert (
        _scalar(app_db, "SELECT count(*) FROM erik_model_route WHERE tenant_id = :t", t=team) == 0
    )

    enabled = route_client.patch(
        "/api/v1/tenants/current",
        json={"settings": {"features": {"custom_model_route": True}}},
        headers=team_headers,
    )
    assert enabled.status_code == 200, enabled.text
    missing = route_client.put(
        path,
        json={
            "kind": "llm",
            "purpose": "storyboard",
            "routes": [{"provider_model_id": str(uuid.uuid4()), "priority": 10}],
        },
        headers=team_headers,
    )
    assert missing.status_code == 404 and missing.json()["code"] == "NOT_FOUND"
    mismatch = route_client.put(
        path,
        json={
            "kind": "video",
            "purpose": "storyboard",
            "routes": [{"provider_model_id": m1["id"], "priority": 10}],
        },
        headers=team_headers,
    )
    assert mismatch.status_code == 422
    dup = route_client.put(
        path,
        json={
            "kind": "llm",
            "purpose": "storyboard",
            "routes": [
                {"provider_model_id": m1["id"], "priority": 10},
                {"provider_model_id": m2["id"], "priority": 10},
            ],
        },
        headers=team_headers,
    )
    assert dup.status_code == 409 and dup.json()["code"] == "CONFLICT"
    assert (
        _scalar(app_db, "SELECT count(*) FROM erik_model_route WHERE tenant_id = :t", t=team) == 0
    )
    bad_item = route_client.put(
        path,
        json={
            "kind": "llm",
            "purpose": "storyboard",
            "routes": [
                {"provider_model_id": m1["id"], "priority": 10, "id": str(uuid.uuid4())}
            ],
        },
        headers=team_headers,
    )
    assert bad_item.status_code == 422
    blank = route_client.put(
        path, json={"kind": "llm", "purpose": "   ", "routes": []}, headers=team_headers
    )
    assert blank.status_code == 422

    created = route_client.put(
        path,
        json={
            "kind": "llm",
            "purpose": "storyboard",
            "routes": [
                {"provider_model_id": m2["id"], "priority": 20, "params": {"temperature": 0.4}},
                {"provider_model_id": m1["id"], "priority": 10, "params": {"temperature": 0.2}},
            ],
        },
        headers=team_headers,
    )
    assert created.status_code == 200, created.text
    created_body = created.json()
    assert [r["priority"] for r in created_body] == [10, 20]
    assert [r["provider_model_id"] for r in created_body] == [m1["id"], m2["id"]]
    assert all(r["tenant_id"] == team for r in created_body)
    listed = route_client.get(path, headers=team_headers)
    assert listed.status_code == 200
    assert [r["id"] for r in listed.json()] == [r["id"] for r in created_body]
    resolved = _resolve(team, "llm", "storyboard", {})
    assert [str(c.provider_model_id) for c in resolved] == [m1["id"], m2["id"]]
    assert resolved[0].params == {"temperature": 0.2}

    editor_email = _email()
    editor = _register(route_client, editor_email)
    editor_tokens = _login(route_client, editor_email)
    with app_db.engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO erik_tenant_member (tenant_id, user_id, role) "
                "VALUES (:t, :u, 'editor')"
            ),
            {"t": team, "u": editor["id"]},
        )
    editor_headers = _headers(editor_tokens, team)
    assert route_client.get(path, headers=editor_headers).status_code == 200
    assert route_client.put(path, json=chain, headers=editor_headers).status_code == 403

    replaced = route_client.put(
        path,
        json={
            "kind": "llm",
            "purpose": "storyboard",
            "routes": [{"provider_model_id": m2["id"], "priority": 1}],
        },
        headers=team_headers,
    )
    assert replaced.status_code == 200, replaced.text
    assert len(replaced.json()) == 1 and replaced.json()[0]["provider_model_id"] == m2["id"]
    listed = route_client.get(path, headers=team_headers).json()
    assert [r["provider_model_id"] for r in listed] == [m2["id"]]
    assert [str(c.provider_model_id) for c in _resolve(team, "llm", "storyboard", {})] == [
        m2["id"]
    ]
    cleared = route_client.put(
        path, json={"kind": "llm", "purpose": "storyboard", "routes": []}, headers=team_headers
    )
    assert cleared.status_code == 200 and cleared.json() == []
    assert route_client.get(path, headers=team_headers).json() == []

    other = _create_team(route_client, headers, type_="enterprise")
    assert route_client.get(path, headers={**headers, "X-Tenant-Id": other}).json() == []
    with pytest.raises(AppError) as other_missing:
        _resolve(other, "llm", "storyboard", {})
    assert other_missing.value.code == "NO_ROUTE"

    audits = _rows(
        app_db,
        "SELECT action, actor_id, meta FROM erik_audit_log "
        "WHERE tenant_id = :t AND action LIKE 'model.route.%' ORDER BY created_at, id",
        t=team,
    )
    assert [a.action for a in audits] == [
        "model.route.tenant_update",
        "model.route.tenant_update",
        "model.route.tenant_update",
    ]
    for row in audits:
        assert str(row.actor_id) == admin["id"]
        assert "@" not in str(row.meta) and "http" not in str(row.meta)
    assert audits[0].meta["count"] == 2 and audits[0].meta["kind"] == "llm"
    assert audits[1].meta["count"] == 1
    assert audits[2].meta["count"] == 0


def test_route_cache_hit_invalidation_isolation_and_fail_open(
    route_client: TestClient,
    app_db: ModuleType,
    redis_db15: Redis,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers, admin = _admin(route_client)
    tenant = _admin_tenant_id(app_db, admin["id"])
    p1 = _create_provider(route_client, headers)
    m1 = _create_model(route_client, headers, p1["id"], model_key="cache-1")
    _create_price(route_client, headers, m1["id"])
    p2 = _create_provider(route_client, headers)
    m2 = _create_model(route_client, headers, p2["id"], model_key="cache-2")
    _create_price(route_client, headers, m2["id"])
    kind, purpose = "llm", "cache_purpose"
    _create_route(route_client, headers, m1["id"], kind=kind, purpose=purpose, priority=20)

    first = _resolve(tenant, kind, purpose, {})
    assert [str(c.provider_model_id) for c in first] == [m1["id"]]
    cache_key = f"routes:{tenant}:{kind}:{purpose}"
    assert redis_db15.exists(cache_key)
    ttl = redis_db15.ttl(cache_key)
    assert 0 < ttl <= 60

    direct_id = str(uuid.uuid4())
    with app_db.engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO erik_model_route (id, tenant_id, kind, purpose, provider_model_id, "
                "params, priority, enabled) VALUES (:id, NULL, :k, :p, :pm, "
                "'{}'::jsonb, 5, true)"
            ),
            {"id": direct_id, "k": kind, "p": purpose, "pm": m2["id"]},
        )
    cached = _resolve(tenant, kind, purpose, {})
    assert [str(c.provider_model_id) for c in cached] == [m1["id"]]

    patched = route_client.patch(
        f"/api/v1/admin/model-routes/{direct_id}",
        json={"priority": 1},
        headers=headers,
    )
    assert patched.status_code == 200, patched.text
    assert redis_db15.get("routes:ver:global") is not None
    fresh = _resolve(tenant, kind, purpose, {})
    assert [str(c.provider_model_id) for c in fresh] == [m2["id"], m1["id"]]

    team_b = _create_team(route_client, headers, type_="enterprise")
    team_b_headers = {**headers, "X-Tenant-Id": team_b}
    b_global = _resolve(team_b, kind, purpose, {})
    assert [str(c.provider_model_id) for c in b_global] == [m2["id"], m1["id"]]
    put = route_client.put(
        "/api/v1/tenants/current/model-routes",
        json={
            "kind": kind,
            "purpose": purpose,
            "routes": [{"provider_model_id": m1["id"], "priority": 1}],
        },
        headers=team_b_headers,
    )
    assert put.status_code == 200, put.text
    assert redis_db15.exists(f"routes:ver:{team_b}")
    b_tenant = _resolve(team_b, kind, purpose, {})
    assert [str(c.provider_model_id) for c in b_tenant] == [m1["id"]]
    assert redis_db15.exists(f"routes:{team_b}:{kind}:{purpose}")
    a_chain = _resolve(tenant, kind, purpose, {})
    assert [str(c.provider_model_id) for c in a_chain] == [m2["id"], m1["id"]]

    other = _create_team(route_client, headers, type_="team")
    other_chain = _resolve(other, kind, purpose, {})
    assert [str(c.provider_model_id) for c in other_chain] == [m2["id"], m1["id"]]
    deleted = route_client.delete(f"/api/v1/admin/model-routes/{direct_id}", headers=headers)
    assert deleted.status_code == 204
    after_delete = _resolve(other, kind, purpose, {})
    assert [str(c.provider_model_id) for c in after_delete] == [m1["id"]]

    def _boom() -> Any:
        raise RedisError("redis down")

    monkeypatch.setattr(route_cache, "_redis", _boom)
    fallback = _resolve(other, kind, purpose, {})
    assert [str(c.provider_model_id) for c in fallback] == [m1["id"]]
    route_resolver.invalidate_route_cache(None)


def test_empty_route_chain_negative_cached_and_versioned(
    route_client: TestClient,
    app_db: ModuleType,
    redis_db15: Redis,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers, admin = _admin(route_client)
    tenant = _admin_tenant_id(app_db, admin["id"])
    kind, purpose = "llm", f"empty_{uuid.uuid4().hex[:8]}"
    real_loader = route_cache._load_chain_rows
    calls = 0

    def _spy(session: Any, tid: Any, k: str, p: str) -> Any:
        nonlocal calls
        calls += 1
        return real_loader(session, tid, k, p)

    def _no_route() -> None:
        with pytest.raises(AppError) as exc_info:
            _resolve(tenant, kind, purpose, {})
        assert exc_info.value.code == "NO_ROUTE"

    monkeypatch.setattr(route_cache, "_load_chain_rows", _spy)
    _no_route()
    cache_key = f"routes:{tenant}:{kind}:{purpose}"
    assert redis_db15.exists(cache_key)
    ttl = redis_db15.ttl(cache_key)
    assert 0 < ttl <= 10
    _no_route()
    assert calls == 1
    route_resolver.invalidate_route_cache(None)
    _no_route()
    assert calls == 2
    route_resolver.invalidate_route_cache(None)
