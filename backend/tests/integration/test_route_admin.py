# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Integration tests for admin model-route CRUD, guard, audit and preview."""

import uuid
from decimal import Decimal
from types import ModuleType
from typing import Any

import pytest
from fastapi.testclient import TestClient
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
    _preview,
    _register,
    _resolve,
    _rows,
    _scalar,
)

from app.core.errors import AppError


def test_admin_model_routes_crud_guard_duplicates_and_preview(
    route_client: TestClient, app_db: ModuleType
) -> None:
    assert route_client.get("/api/v1/admin/model-routes").status_code == 401
    user_email = _email()
    _register(route_client, user_email)
    user_headers = _headers(_login(route_client, user_email))
    guard_attempts: tuple[tuple[str, str, dict[str, Any] | None], ...] = (
        ("GET", "/api/v1/admin/model-routes", None),
        (
            "POST",
            "/api/v1/admin/model-routes",
            {
                "kind": "llm",
                "purpose": "x",
                "provider_model_id": str(uuid.uuid4()),
                "priority": 1,
            },
        ),
        ("PATCH", f"/api/v1/admin/model-routes/{uuid.uuid4()}", {"priority": 2}),
        ("DELETE", f"/api/v1/admin/model-routes/{uuid.uuid4()}", None),
        ("GET", "/api/v1/admin/model-routes/preview?kind=llm&purpose=x", None),
    )
    for method, path, body in guard_attempts:
        resp = route_client.request(method, path, json=body, headers=user_headers)
        assert resp.status_code == 403, (method, path, resp.text)
        assert resp.json()["code"] == "FORBIDDEN"

    admin_headers, admin = _admin(route_client)
    admin_tenant_id = _admin_tenant_id(app_db, admin["id"])
    provider = _create_provider(route_client, admin_headers)
    model = _create_model(
        route_client, admin_headers,
        provider["id"],
        model_key="route-target",
        capabilities={"max_chars": 100},
        defaults={"temperature": 0.7, "size": "16:9"},
        params_schema={
            "type": "object",
            "properties": {"temperature": {"type": "number"}, "size": {"type": "string"}},
        },
    )
    _create_price(route_client, admin_headers, model["id"], unit_price="2", credit_rate="20")
    other_provider = _create_provider(route_client, admin_headers)
    other_model = _create_model(
        route_client, admin_headers, other_provider["id"], model_key="other", kind="keyframe"
    )
    _create_price(route_client, admin_headers, other_model["id"])
    tenant = _create_team(route_client, admin_headers, type_="enterprise")
    kind, purpose = "llm", "admin_route_purpose"

    global_route = _create_route(
        route_client, admin_headers,
        model["id"],
        kind=kind,
        purpose=purpose,
        priority=10,
        params={"temperature": 0.5},
    )
    assert global_route["tenant_id"] is None and global_route["params"] == {"temperature": 0.5}
    dup_global = route_client.post(
        "/api/v1/admin/model-routes",
        json={
            "kind": kind,
            "purpose": purpose,
            "provider_model_id": model["id"],
            "priority": 10,
        },
        headers=admin_headers,
    )
    assert dup_global.status_code == 409 and dup_global.json()["code"] == "CONFLICT"
    tenant_route = _create_route(
        route_client, admin_headers,
        model["id"],
        kind=kind,
        purpose=purpose,
        priority=10,
        tenant_id=tenant,
        params={"temperature": 0.2},
    )
    assert tenant_route["tenant_id"] == tenant
    dup_tenant = route_client.post(
        "/api/v1/admin/model-routes",
        json={
            "kind": kind,
            "purpose": purpose,
            "provider_model_id": model["id"],
            "priority": 10,
            "tenant_id": tenant,
        },
        headers=admin_headers,
    )
    assert dup_tenant.status_code == 409
    missing_model = route_client.post(
        "/api/v1/admin/model-routes",
        json={
            "kind": kind,
            "purpose": purpose,
            "provider_model_id": str(uuid.uuid4()),
            "priority": 77,
        },
        headers=admin_headers,
    )
    assert missing_model.status_code == 404 and missing_model.json()["code"] == "NOT_FOUND"
    mismatch = route_client.post(
        "/api/v1/admin/model-routes",
        json={
            "kind": kind,
            "purpose": purpose,
            "provider_model_id": other_model["id"],
            "priority": 78,
        },
        headers=admin_headers,
    )
    assert mismatch.status_code == 422
    bad_payloads = (
        {"kind": "audio", "purpose": purpose, "provider_model_id": model["id"], "priority": 79},
        {"kind": kind, "purpose": "  ", "provider_model_id": model["id"], "priority": 79},
        {
            "kind": kind,
            "purpose": purpose,
            "provider_model_id": model["id"],
            "priority": "high",
        },
        {
            "kind": kind,
            "purpose": purpose,
            "provider_model_id": model["id"],
            "priority": 79,
            "params": [1, 2],
        },
        {
            "kind": kind,
            "purpose": purpose,
            "provider_model_id": model["id"],
            "priority": 79,
            "id": str(uuid.uuid4()),
        },
        {
            "kind": kind,
            "purpose": purpose,
            "provider_model_id": model["id"],
            "priority": 79,
            "created_at": "2026-01-01T00:00:00Z",
        },
    )
    for payload in bad_payloads:
        bad = route_client.post(
            "/api/v1/admin/model-routes", json=payload, headers=admin_headers
        )
        assert bad.status_code == 422, (payload, bad.text)
    listed = route_client.get("/api/v1/admin/model-routes", headers=admin_headers)
    assert listed.status_code == 200
    assert {global_route["id"], tenant_route["id"]} <= {r["id"] for r in listed.json()}

    # Preview: merged params, unit price and credential presence.
    platform_cred = route_client.post(
        "/api/v1/admin/credentials",
        json={
            "provider_id": provider["id"],
            "name": "Route platform key",
            "secret": "sk-route-platform-secret-1234567890",
        },
        headers=admin_headers,
    )
    assert platform_cred.status_code == 201, platform_cred.text
    platform_cred_id = platform_cred.json()["id"]
    preview = route_client.get(
        "/api/v1/admin/model-routes/preview",
        params={"kind": kind, "purpose": purpose},
        headers=admin_headers,
    )
    assert preview.status_code == 200, preview.text
    entries = preview.json()
    assert len(entries) == 1 and entries[0]["status"] == "candidate"
    assert entries[0]["params"] == {"temperature": 0.5, "size": "16:9"}
    assert Decimal(str(entries[0]["unit_price"])) == Decimal("2")
    assert Decimal(str(entries[0]["credit_rate"])) == Decimal("20")
    assert entries[0]["currency"] == "CNY"
    assert entries[0]["provider_code"] == provider["code"]
    assert entries[0]["adapter"] == "llm_mock"
    assert entries[0]["credential_id"] == platform_cred_id
    assert entries[0]["credential_source"] == "platform"

    tenant_preview = route_client.get(
        "/api/v1/admin/model-routes/preview",
        params={"kind": kind, "purpose": purpose, "tenant_id": tenant},
        headers=admin_headers,
    )
    assert tenant_preview.status_code == 200, tenant_preview.text
    tenant_entries = tenant_preview.json()
    assert len(tenant_entries) == 1
    assert tenant_entries[0]["params"] == {"temperature": 0.2, "size": "16:9"}
    assert tenant_entries[0]["credential_source"] == "platform"
    tenant_cred = route_client.post(
        "/api/v1/tenants/current/provider-credentials",
        json={
            "provider_id": provider["id"],
            "name": "Route tenant key",
            "secret": "sk-route-tenant-secret-1234567890",
        },
        headers={**admin_headers, "X-Tenant-Id": tenant},
    )
    assert tenant_cred.status_code == 201, tenant_cred.text
    tenant_cred_id = tenant_cred.json()["id"]
    tenant_preview2 = route_client.get(
        "/api/v1/admin/model-routes/preview",
        params={"kind": kind, "purpose": purpose, "tenant_id": tenant},
        headers=admin_headers,
    )
    assert tenant_preview2.json()[0]["credential_id"] == tenant_cred_id
    assert tenant_preview2.json()[0]["credential_source"] == "tenant"
    resolved = _resolve(tenant, kind, purpose, {})
    assert len(resolved) == 1 and str(resolved[0].credential_id) == tenant_cred_id
    assert resolved[0].params == {"temperature": 0.2, "size": "16:9"}

    updated = route_client.patch(
        f"/api/v1/admin/model-routes/{global_route['id']}",
        json={"params": {"temperature": 0.9}, "priority": 15, "enabled": False},
        headers=admin_headers,
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["params"] == {"temperature": 0.9}
    assert updated.json()["priority"] == 15 and updated.json()["enabled"] is False
    conflict_patch = route_client.patch(
        f"/api/v1/admin/model-routes/{tenant_route['id']}",
        json={"priority": 15, "tenant_id": None},
        headers=admin_headers,
    )
    assert conflict_patch.status_code == 409 and conflict_patch.json()["code"] == "CONFLICT"
    bad_patches: tuple[dict[str, Any], ...] = (
        {},
        {"priority": None},
        {"kind": "audio"},
        {"params": None},
        {"enabled": None},
        {"id": str(uuid.uuid4())},
        {"created_at": "2026-01-01T00:00:00Z"},
    )
    for patch in bad_patches:
        resp = route_client.patch(
            f"/api/v1/admin/model-routes/{global_route['id']}",
            json=patch,
            headers=admin_headers,
        )
        assert resp.status_code == 422, (patch, resp.text)
    missing = route_client.patch(
        f"/api/v1/admin/model-routes/{uuid.uuid4()}",
        json={"priority": 1},
        headers=admin_headers,
    )
    assert missing.status_code == 404 and missing.json()["code"] == "NOT_FOUND"

    deleted = route_client.delete(
        f"/api/v1/admin/model-routes/{tenant_route['id']}", headers=admin_headers
    )
    assert deleted.status_code == 204
    assert (
        _scalar(
            app_db,
            "SELECT count(*) FROM erik_model_route WHERE id = :id",
            id=tenant_route["id"],
        )
        == 0
    )
    gone = route_client.delete(
        f"/api/v1/admin/model-routes/{tenant_route['id']}", headers=admin_headers
    )
    assert gone.status_code == 404

    audits = _rows(
        app_db,
        "SELECT action, target_id, meta FROM erik_audit_log "
        "WHERE tenant_id = :t AND action LIKE 'model.route.%' ORDER BY created_at, id",
        t=admin_tenant_id,
    )
    assert [a.action for a in audits] == [
        "model.route.create",
        "model.route.create",
        "model.route.update",
        "model.route.delete",
    ]
    assert str(audits[0].target_id) == global_route["id"]
    assert str(audits[1].target_id) == tenant_route["id"]
    assert str(audits[2].target_id) == global_route["id"]
    assert str(audits[3].target_id) == tenant_route["id"]
    assert audits[0].meta["tenant_id"] is None
    assert audits[1].meta["tenant_id"] == tenant
    assert audits[2].meta["fields"] == ["enabled", "params", "priority"]
    assert audits[3].meta["provider_model_id"] == model["id"]
    for row in audits:
        assert "@" not in str(row.meta) and "http" not in str(row.meta)
        assert "sk-route" not in str(row.meta)

    # Disabled routes drop out of the resolution chain and preview.
    assert _preview(None, kind, purpose) == []
    with pytest.raises(AppError) as disabled_missing:
        _resolve(tenant, kind, purpose, {})
    assert disabled_missing.value.code == "NO_ROUTE"
