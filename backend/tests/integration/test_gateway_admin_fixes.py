# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Integration regression tests for gateway catalog, allowlist, probe and tenant locks."""

import threading
import uuid
from decimal import Decimal
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient
from route_test_support import (
    _admin,
    _code,
    _create_model,
    _create_price,
    _create_provider,
    _create_team,
)
from sqlalchemy import event, text

from app.providers.registry import ADAPTERS


def test_catalog_single_price_query_and_latest_effective_price(
    route_client: TestClient, app_db: ModuleType
) -> None:
    from app.modules.v1.generation import route_admin

    headers, _ = _admin(route_client)
    provider = _create_provider(route_client, headers)
    models = [
        _create_model(route_client, headers, provider["id"], model_key=f"catalog-{i}")
        for i in range(3)
    ]
    for idx, model in enumerate(models):
        _create_price(
            route_client,
            headers,
            model["id"],
            unit_price=str(Decimal("1") + idx),
        )
    future = route_client.post(
        "/api/v1/admin/model-prices",
        json={
            "provider_model_id": models[0]["id"],
            "unit": "request",
            "unit_price": "99",
            "credit_rate": "1",
            "currency": "CNY",
            "effective_from": "2099-01-01T00:00:00+00:00",
        },
        headers=headers,
    )
    assert future.status_code == 201, future.text

    price_statements: list[str] = []

    def _capture(
        conn: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        lowered = statement.lower()
        if "model_price" in lowered and lowered.lstrip().startswith("select"):
            price_statements.append(statement)

    event.listen(app_db.engine, "before_cursor_execute", _capture)
    try:
        catalog = route_admin.list_model_catalog("llm")
    finally:
        event.remove(app_db.engine, "before_cursor_execute", _capture)
    assert len(price_statements) == 1
    by_key = {(item.provider_code, item.model_key): item for item in catalog}
    first = by_key[(provider["code"], "catalog-0")]
    assert Decimal(first.unit_price) == Decimal("1")
    assert by_key[(provider["code"], "catalog-1")].model_key == "catalog-1"


def test_provider_base_url_allowlist_create_update_and_preset(
    route_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.modules.v1.generation import schemas, service

    headers, _ = _admin(route_client)
    monkeypatch.setattr(
        schemas,
        "validate_public_url",
        lambda url, resolver=None: ("stub", "93.184.216.34"),
    )
    monkeypatch.setattr(
        service,
        "get_settings",
        lambda: SimpleNamespace(PROVIDER_BASE_URL_ALLOWLIST="api.exact.test, .allowed.example"),
    )

    allowed = _create_provider(
        route_client,
        headers,
        base_url="https://api.exact.test/v1",
    )
    assert allowed["base_url"] == "https://api.exact.test/v1"
    _create_provider(route_client, headers, base_url="https://allowed.example/v1")
    sub = _create_provider(route_client, headers, base_url="https://sub.allowed.example/v1")

    denied = route_client.post(
        "/api/v1/admin/providers",
        json={
            "code": _code(),
            "name": "Denied",
            "adapter": "llm_mock",
            "base_url": "https://evil.test/v1",
        },
        headers=headers,
    )
    assert denied.status_code == 422, denied.text
    body = denied.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert "evil.test" in body["message"]
    assert "PROVIDER_BASE_URL_ALLOWLIST" in body["message"]

    denied_update = route_client.patch(
        f"/api/v1/admin/providers/{allowed['id']}",
        json={"base_url": "https://evil.test/v1"},
        headers=headers,
    )
    assert denied_update.status_code == 422
    assert denied_update.json()["code"] == "VALIDATION_ERROR"
    providers = route_client.get("/api/v1/admin/providers", headers=headers).json()
    assert next(p for p in providers if p["id"] == allowed["id"])["base_url"] == (
        "https://api.exact.test/v1"
    )
    updated = route_client.patch(
        f"/api/v1/admin/providers/{sub['id']}",
        json={"base_url": "https://api.exact.test/v2"},
        headers=headers,
    )
    assert updated.status_code == 200, updated.text

    presets = route_client.get("/api/v1/admin/provider-presets", headers=headers).json()
    preset = presets[0]
    preset_denied = route_client.post(
        "/api/v1/admin/providers",
        json={
            "code": _code(),
            "name": preset["name"],
            "adapter": preset["adapter"],
            "base_url": preset["base_url"],
            "credential_ref": preset["credential_ref"],
        },
        headers=headers,
    )
    assert preset_denied.status_code == 422
    assert preset_denied.json()["code"] == "VALIDATION_ERROR"

    monkeypatch.setattr(
        service,
        "get_settings",
        lambda: SimpleNamespace(PROVIDER_BASE_URL_ALLOWLIST=""),
    )
    open_provider = _create_provider(route_client, headers, base_url="https://anything.test/v1")
    assert open_provider["base_url"] == "https://anything.test/v1"


def test_provider_probe_uses_adapter_metadata_and_sanitizes_errors(
    route_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.modules.v1.generation import service

    headers, _ = _admin(route_client)
    base_url = "https://93.184.216.34/v1"

    class _StructuralMockAdapter:
        is_mock = True
        supported_kinds = {"llm"}

        def __init__(self, runtime: Any) -> None:
            raise AssertionError("mock adapter must not be constructed by probe")

    def _no_http(timeout_s: float = 5.0) -> Any:
        raise AssertionError("mock probe must not open HTTP")

    monkeypatch.setitem(ADAPTERS, "custom_mock", _StructuralMockAdapter)
    monkeypatch.setattr(service, "SafeHttpClient", _no_http)
    mock_provider = _create_provider(
        route_client,
        headers,
        adapter="custom_mock",
        base_url=base_url,
    )
    mock_probe = route_client.post(
        f"/api/v1/admin/providers/{mock_provider['id']}/test", headers=headers
    )
    assert mock_probe.status_code == 200
    assert mock_probe.json() == {"ok": True}

    secret = "probe-secret-value-98765"
    monkeypatch.setenv("V12_PROBE_SECRET", secret)
    seen: list[str | None] = []

    class _RealPingAdapter:
        is_mock = False
        supported_kinds = {"llm"}

        def __init__(self, runtime: Any) -> None:
            self.runtime = runtime

        def ping(self) -> None:
            seen.append(self.runtime.secret)
            raise RuntimeError(f"upstream failed {self.runtime.secret} " + "x" * 600 + " tail")

    monkeypatch.setitem(ADAPTERS, "custom_ping", _RealPingAdapter)
    # Restore the real client for the ping path (it raises inside ping, no network).
    import app.providers.http as http_module

    monkeypatch.setattr(service, "SafeHttpClient", http_module.SafeHttpClient)
    ping_provider = _create_provider(
        route_client,
        headers,
        adapter="custom_ping",
        base_url=base_url,
        credential_ref="env:V12_PROBE_SECRET",
    )
    ping_probe = route_client.post(
        f"/api/v1/admin/providers/{ping_provider['id']}/test", headers=headers
    )
    assert ping_probe.status_code == 200
    ping_body = ping_probe.json()
    assert seen == [secret]
    assert ping_body["ok"] is False
    assert secret not in ping_body["error"]
    assert "***" in ping_body["error"]
    assert len(ping_body["error"]) <= 500

    class _FakeResponse:
        status_code = 401
        text = ""

        def json(self) -> dict[str, Any]:
            return {"error": {"message": f"bad key {secret} " + "y" * 600}}

    class _FakeHttp:
        def __init__(self, timeout_s: float = 5.0) -> None:
            self.timeout_s = timeout_s

        def __enter__(self) -> "_FakeHttp":
            return self

        def __exit__(self, *args: Any) -> bool:
            return False

        def get(self, url: str) -> _FakeResponse:
            return _FakeResponse()

    class _RealNoPingAdapter:
        is_mock = False
        supported_kinds = {"llm"}

        def __init__(self, runtime: Any) -> None:
            self.runtime = runtime

    monkeypatch.setitem(ADAPTERS, "custom_http", _RealNoPingAdapter)
    monkeypatch.setattr(service, "SafeHttpClient", _FakeHttp)
    http_provider = _create_provider(
        route_client,
        headers,
        adapter="custom_http",
        base_url=base_url,
        credential_ref="env:V12_PROBE_SECRET",
    )
    http_probe = route_client.post(
        f"/api/v1/admin/providers/{http_provider['id']}/test", headers=headers
    )
    assert http_probe.status_code == 200
    http_body = http_probe.json()
    assert http_body["ok"] is False
    assert http_body["error"].startswith("HTTP 401:")
    assert secret not in http_body["error"]
    assert "***" in http_body["error"]
    assert len(http_body["error"]) <= 500


def test_tenant_route_put_locks_tenant_row_and_concurrent_puts_stay_atomic(
    route_client: TestClient, app_db: ModuleType
) -> None:
    from app.modules.v1.generation import route_admin, schemas

    headers, admin = _admin(route_client)
    provider = _create_provider(route_client, headers)
    m1 = _create_model(route_client, headers, provider["id"], model_key="lock-1")
    m2 = _create_model(route_client, headers, provider["id"], model_key="lock-2")
    _create_price(route_client, headers, m1["id"])
    _create_price(route_client, headers, m2["id"])
    team = _create_team(route_client, headers, type_="team")
    enabled = route_client.patch(
        "/api/v1/tenants/current",
        json={"settings": {"features": {"custom_model_route": True}}},
        headers={**headers, "X-Tenant-Id": team},
    )
    assert enabled.status_code == 200, enabled.text
    purpose = f"lock_purpose_{uuid.uuid4().hex[:8]}"
    payload_a = schemas.ModelRouteChainPut.model_validate(
        {
            "kind": "llm",
            "purpose": purpose,
            "routes": [
                {"provider_model_id": m1["id"], "priority": 10},
                {"provider_model_id": m2["id"], "priority": 20},
            ],
        }
    )
    payload_b = schemas.ModelRouteChainPut.model_validate(
        {
            "kind": "llm",
            "purpose": purpose,
            "routes": [{"provider_model_id": m2["id"], "priority": 30}],
        }
    )
    tenant_uuid = uuid.UUID(team)
    actor_uuid = uuid.UUID(admin["id"])
    route_admin.set_tenant_routes(tenant_uuid, actor_uuid, payload_b)

    errors: list[BaseException] = []
    lock_thread = threading.Thread(
        target=lambda: _run_set_tenant_routes(tenant_uuid, actor_uuid, payload_a, errors)
    )
    with app_db.engine.connect() as conn:
        tx = conn.begin()
        conn.execute(text("SELECT id FROM erik_tenant WHERE id = :tid FOR UPDATE"), {"tid": team})
        lock_thread.start()
        lock_thread.join(timeout=0.5)
        assert lock_thread.is_alive()
        tx.commit()
    lock_thread.join(timeout=20)
    assert not lock_thread.is_alive()
    assert errors == []
    rows = _chain_rows(app_db, team, purpose)
    assert rows == [(m1["id"], 10), (m2["id"], 20)]

    barrier = threading.Barrier(2, timeout=15)
    concurrent_errors: list[BaseException] = []
    concurrent_results: list[int] = []

    def _worker(payload: Any) -> None:
        try:
            barrier.wait()
            result = route_admin.set_tenant_routes(tenant_uuid, actor_uuid, payload)
            concurrent_results.append(len(result))
        except BaseException as exc:  # noqa: BLE001 - asserted empty below
            concurrent_errors.append(exc)

    threads = [
        threading.Thread(target=_worker, args=(payload_a,)),
        threading.Thread(target=_worker, args=(payload_b,)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)
    assert all(not thread.is_alive() for thread in threads)
    assert concurrent_errors == []
    assert sorted(concurrent_results) == [1, 2]
    final_rows = _chain_rows(app_db, team, purpose)
    assert final_rows in (
        [(m1["id"], 10), (m2["id"], 20)],
        [(m2["id"], 30)],
    )


def _run_set_tenant_routes(
    tenant_id: uuid.UUID,
    actor_id: uuid.UUID,
    payload: Any,
    errors: list[BaseException],
) -> None:
    from app.modules.v1.generation import route_admin

    try:
        route_admin.set_tenant_routes(tenant_id, actor_id, payload)
    except BaseException as exc:  # noqa: BLE001 - asserted empty by caller
        errors.append(exc)


def _chain_rows(app_db: ModuleType, tenant_id: str, purpose: str) -> list[tuple[str, int]]:
    with app_db.engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT provider_model_id, priority FROM erik_model_route "
                "WHERE tenant_id = :t AND kind = 'llm' AND purpose = :p "
                "ORDER BY priority"
            ),
            {"t": tenant_id, "p": purpose},
        ).all()
    return [(str(row.provider_model_id), int(row.priority)) for row in rows]
