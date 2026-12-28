# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Integration tests for route resolution, tie-break, capabilities and preview."""

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from types import ModuleType
from typing import Any

import pytest
from fastapi.testclient import TestClient
from route_test_support import (
    _admin,
    _create_model,
    _create_price,
    _create_provider,
    _create_route,
    _create_team,
    _headers,
    _preview,
    _resolve,
)
from sqlalchemy import text

import app.modules.v1.generation.route_resolver as route_resolver
from app.core.errors import AppError


def test_resolve_priority_skips_disabled_and_tenant_overrides_global(
    route_client: TestClient,
) -> None:
    headers, _ = _admin(route_client)
    p1 = _create_provider(route_client, headers, config={"timeout_s": 5})
    m1 = _create_model(
        route_client, headers,
        p1["id"],
        model_key="m1",
        defaults={"temperature": 0.7},
        params_schema={"type": "object", "properties": {"temperature": {"type": "number"}}},
    )
    _create_price(route_client, headers, m1["id"], unit_price="1.5", credit_rate="10")
    p2 = _create_provider(route_client, headers)
    m2 = _create_model(route_client, headers, p2["id"], model_key="m2")
    _create_price(route_client, headers, m2["id"], unit_price="2", credit_rate="20")
    p_off = _create_provider(route_client, headers, enabled=False)
    m_off_provider = _create_model(route_client, headers, p_off["id"], model_key="m-off-p")
    _create_price(route_client, headers, m_off_provider["id"])
    p_model_off = _create_provider(route_client, headers)
    m_off_model = _create_model(
        route_client, headers, p_model_off["id"], model_key="m-off-m", enabled=False
    )
    _create_price(route_client, headers, m_off_model["id"])

    kind, purpose = "llm", "script_structure"
    _create_route(route_client, headers, m2["id"], kind=kind, purpose=purpose, priority=20)
    _create_route(route_client, headers, m1["id"], kind=kind, purpose=purpose, priority=10)
    _create_route(
        route_client, headers, m_off_provider["id"], kind=kind, purpose=purpose, priority=30
    )
    _create_route(
        route_client, headers, m_off_model["id"], kind=kind, purpose=purpose, priority=40
    )
    tenant = _create_team(route_client, headers, type_="enterprise")

    candidates = _resolve(tenant, kind, purpose, {"temperature": 0.1})
    assert [str(c.provider_model_id) for c in candidates] == [m1["id"], m2["id"]]
    first = candidates[0]
    assert first.provider_id == uuid.UUID(p1["id"])
    assert first.provider_code == p1["code"]
    assert first.adapter == "llm_mock"
    assert first.provider_config == {"timeout_s": 5}
    assert first.model_key == "m1"
    assert first.params == {"temperature": 0.1}
    assert first.capabilities == {}
    assert first.unit_price == Decimal("1.500000")
    assert first.credit_rate == Decimal("10.000000")
    assert first.currency == "CNY"
    assert first.credential_id is None

    entries = _preview(tenant, kind, purpose, {"temperature": 0.1})
    assert [(e["status"], e["priority"]) for e in entries] == [
        ("candidate", 10),
        ("candidate", 20),
        ("skipped", 30),
        ("skipped", 40),
    ]
    assert entries[0]["params"] == {"temperature": 0.1}
    assert entries[0]["model_key"] == "m1"
    assert "provider disabled" in entries[2]["skip_reason"]
    assert "provider_model disabled" in entries[3]["skip_reason"]

    # Tenant chain completely overrides the global chain.
    tenant_headers = _headers({"access_token": headers["Authorization"].split(" ")[1]}, tenant)
    put = route_client.put(
        "/api/v1/tenants/current/model-routes",
        json={
            "kind": kind,
            "purpose": purpose,
            "routes": [
                {"provider_model_id": m2["id"], "priority": 5, "params": {"temperature": 0.9}}
            ],
        },
        headers=tenant_headers,
    )
    assert put.status_code == 200, put.text
    from app.core.db import with_tenant

    with with_tenant(tenant) as session:
        rls_candidates = route_resolver.resolve_candidates(session, tenant, kind, purpose, {})
    assert [str(c.provider_model_id) for c in rls_candidates] == [m2["id"]]
    assert rls_candidates[0].params == {"temperature": 0.9}
    tenant_candidates = _resolve(tenant, kind, purpose, {})
    assert [str(c.provider_model_id) for c in tenant_candidates] == [m2["id"]]
    assert tenant_candidates[0].params == {"temperature": 0.9}

    global_entries = _preview(None, kind, purpose)
    assert [e["provider_code"] for e in global_entries if e["status"] == "candidate"] == [
        p1["code"],
        p2["code"],
    ]
    preview_resp = route_client.get(
        "/api/v1/admin/model-routes/preview",
        params={"kind": kind, "purpose": purpose, "tenant_id": tenant},
        headers=headers,
    )
    assert preview_resp.status_code == 200, preview_resp.text
    body = preview_resp.json()
    assert len(body) == 1 and body[0]["status"] == "candidate"
    assert body[0]["provider_model_id"] == m2["id"]
    assert body[0]["params"] == {"temperature": 0.9}
    assert Decimal(str(body[0]["unit_price"])) == Decimal("2")
    assert body[0]["credential_id"] is None and body[0]["credential_source"] is None
    assert body[0]["route_id"] == put.json()[0]["id"]


def test_priority_tie_break_is_deterministic_by_created_at_then_id(
    route_client: TestClient, app_db: ModuleType
) -> None:
    headers, _ = _admin(route_client)
    provider = _create_provider(route_client, headers)
    m1 = _create_model(route_client, headers, provider["id"], model_key="tie-1")
    m2 = _create_model(route_client, headers, provider["id"], model_key="tie-2")
    _create_price(route_client, headers, m1["id"])
    _create_price(route_client, headers, m2["id"])
    tenant = _create_team(route_client, headers)
    kind = "llm"
    insert_sql = text(
        "INSERT INTO erik_model_route (id, tenant_id, kind, purpose, provider_model_id, params, "
        "priority, enabled, created_at) VALUES (:id, NULL, :k, :p, :pm, '{}'::jsonb, :pr, "
        "true, :ts)"
    )
    later = datetime(2026, 1, 2, tzinfo=timezone.utc)
    earlier = datetime(2026, 1, 1, tzinfo=timezone.utc)
    with app_db.engine.begin() as conn:
        conn.execute(
            insert_sql,
            {
                "id": str(uuid.uuid4()),
                "k": kind,
                "p": "tie_by_time",
                "pm": m1["id"],
                "pr": 7,
                "ts": later,
            },
        )
        conn.execute(
            insert_sql,
            {
                "id": str(uuid.uuid4()),
                "k": kind,
                "p": "tie_by_time",
                "pm": m2["id"],
                "pr": 7,
                "ts": earlier,
            },
        )
    by_time = _resolve(tenant, kind, "tie_by_time", {})
    assert [str(c.provider_model_id) for c in by_time] == [m2["id"], m1["id"]]

    low, high = sorted([str(uuid.uuid4()), str(uuid.uuid4())])
    same = datetime(2026, 1, 3, tzinfo=timezone.utc)
    with app_db.engine.begin() as conn:
        conn.execute(
            insert_sql,
            {"id": high, "k": kind, "p": "tie_by_id", "pm": m1["id"], "pr": 7, "ts": same},
        )
        conn.execute(
            insert_sql,
            {"id": low, "k": kind, "p": "tie_by_id", "pm": m2["id"], "pr": 7, "ts": same},
        )
    by_id = _resolve(tenant, kind, "tie_by_id", {})
    assert [str(c.provider_model_id) for c in by_id] == [m2["id"], m1["id"]]


def test_capability_skip_preview_no_route_and_invalid_params(
    route_client: TestClient,
) -> None:
    headers, _ = _admin(route_client)
    provider = _create_provider(route_client, headers)
    schema: dict[str, Any] = {
        "type": "object",
        "properties": {
            "duration": {"type": "integer", "minimum": 1, "maximum": 60},
            "aspect": {"type": "string"},
            "ref_images": {"type": "array"},
            "text": {"type": "string"},
        },
    }
    short = _create_model(
        route_client, headers,
        provider["id"],
        model_key="short-video",
        kind="video",
        capabilities={
            "max_duration_s": 10,
            "aspects": ["16:9"],
            "max_ref_images": 1,
            "max_chars": 5,
        },
        defaults={"duration": 5},
        params_schema=schema,
    )
    _create_price(route_client, headers, short["id"], unit_price="3", credit_rate="30")
    long = _create_model(
        route_client, headers,
        provider["id"],
        model_key="long-video",
        kind="video",
        capabilities={"max_duration_s": 30},
        params_schema=schema,
    )
    _create_price(route_client, headers, long["id"], unit_price="5", credit_rate="50")
    tenant = _create_team(route_client, headers)
    kind, purpose = "video", "main_shot"
    _create_route(route_client, headers, short["id"], kind=kind, purpose=purpose, priority=10)
    _create_route(route_client, headers, long["id"], kind=kind, purpose=purpose, priority=20)

    candidates = _resolve(tenant, kind, purpose, {"duration": 20})
    assert [str(c.provider_model_id) for c in candidates] == [long["id"]]
    assert candidates[0].params == {"duration": 20}
    entries = _preview(tenant, kind, purpose, {"duration": 20})
    assert [e["status"] for e in entries] == ["skipped", "candidate"]
    assert "duration" in entries[0]["skip_reason"]
    assert "max_duration_s" in entries[0]["skip_reason"]
    assert entries[0]["priority"] == 10 and entries[0]["model_key"] == "short-video"
    assert entries[1]["params"] == {"duration": 20}
    assert Decimal(str(entries[1]["unit_price"])) == Decimal("5")

    assert len(_resolve(tenant, kind, purpose, {})) == 2
    refs = _resolve(tenant, kind, purpose, {"duration": 8, "ref_images": ["a", "b"]})
    assert [str(c.provider_model_id) for c in refs] == [long["id"]]
    aspect = _resolve(tenant, kind, purpose, {"duration": 8, "aspect": "1:1"})
    assert [str(c.provider_model_id) for c in aspect] == [long["id"]]
    text_skip = _resolve(tenant, kind, purpose, {"duration": 8, "text": "123456"})
    assert [str(c.provider_model_id) for c in text_skip] == [long["id"]]

    with pytest.raises(AppError) as exc_info:
        _resolve(tenant, kind, purpose, {"duration": 40})
    assert exc_info.value.code == "NO_ROUTE"
    assert exc_info.value.status_code == 409
    all_skipped = _preview(tenant, kind, purpose, {"duration": 40})
    assert all(e["status"] == "skipped" and e["skip_reason"] for e in all_skipped)
    assert len(all_skipped) == 2

    with pytest.raises(AppError) as invalid:
        _resolve(tenant, kind, purpose, {"bogus": 1})
    assert invalid.value.code == "INVALID_PARAMS"
    assert invalid.value.status_code == 422
    preview_invalid = _preview(tenant, kind, purpose, {"bogus": 1})
    assert [e["status"] for e in preview_invalid] == ["skipped", "skipped"]
    assert all("invalid request params" in e["skip_reason"] for e in preview_invalid)

    with pytest.raises(AppError) as missing:
        _resolve(tenant, "llm", "no_such_purpose", {})
    assert missing.value.code == "NO_ROUTE" and missing.value.status_code == 409
    assert _preview(tenant, "llm", "no_such_purpose") == []
