# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Integration tests for platform-admin provider/model/price CRUD and effective pricing."""

import os
import uuid
from collections.abc import Iterator
from datetime import datetime, timezone
from decimal import Decimal
from types import ModuleType
from typing import Any

import pytest
from fastapi.testclient import TestClient
from redis import Redis
from sqlalchemy import text

from app.core.config import get_settings
from app.core.errors import AppError
from app.main import create_app

REDIS_DB15 = "redis://127.0.0.1:6379/15"
TEST_EMAIL_DOMAIN = "@example.test"
PASSWORD = "CorrectHorse!1"
ADMIN_EMAIL = "platform-admin@example.test"
PROVIDER_CODE_PREFIX = "m2-"

ENV = {
    "APP_ENV": "test",
    "REDIS_URL": REDIS_DB15,
    "RABBITMQ_URL": "amqp://guest:guest@127.0.0.1:5672//",
    "S3_ENDPOINT": "http://127.0.0.1:9000",
    "S3_ACCESS_KEY": "test",
    "S3_SECRET_KEY": "test",
    "S3_BUCKET": "media",
    "MEDIA_SIGN_SECRET": "test-sign-secret",
    "JWT_SECRET": "test-jwt-secret-0123456789abcdef0123456789abcdef",
    "APP_BASE_URL": "https://drama.example.test",
    "PLATFORM_ADMIN_EMAILS": f" {ADMIN_EMAIL.upper()} , other-admin@example.test ",
    "PLATFORM_ADMIN_BOOTSTRAP_TOKEN": "test-admin-bootstrap-token",
}


def _clear_redis_keys() -> None:
    client = Redis.from_url(REDIS_DB15, decode_responses=True)
    try:
        keys = list(client.scan_iter(match=f"rl:*{TEST_EMAIL_DOMAIN}*"))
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


@pytest.fixture()
def model_client(pg_url: str, app_db: ModuleType) -> Iterator[TestClient]:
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


def _email() -> str:
    return f"user-{uuid.uuid4().hex}{TEST_EMAIL_DOMAIN}"


def _code() -> str:
    return f"{PROVIDER_CODE_PREFIX}{uuid.uuid4().hex[:12]}"


def _register(
    client: TestClient, email: str, display_name: str = "Test User"
) -> dict[str, Any]:
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": PASSWORD, "display_name": display_name},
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


def _bearer(tokens: dict[str, Any]) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def _admin(client: TestClient) -> tuple[dict[str, str], dict[str, Any]]:
    user = _register(client, ADMIN_EMAIL, "Platform Admin")
    return _bearer(_login(client, ADMIN_EMAIL)), user


def _user(client: TestClient) -> tuple[dict[str, str], dict[str, Any]]:
    email = _email()
    user = _register(client, email)
    return _bearer(_login(client, email)), user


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


def _model_audits(
    app_db: ModuleType, tenant_id: str, action: str | None = None
) -> list[Any]:
    if action is not None:
        return _rows(
            app_db,
            "SELECT action, target_id, meta FROM erik_audit_log "
            "WHERE tenant_id = :t AND action = :a ORDER BY id",
            t=tenant_id,
            a=action,
        )
    return _rows(
        app_db,
        "SELECT action, target_id, meta FROM erik_audit_log "
        "WHERE tenant_id = :t AND action LIKE 'model.%' ORDER BY id",
        t=tenant_id,
    )


def _assert_meta_clean(rows: list[Any], *forbidden: str) -> None:
    for row in rows:
        meta_text = str(row.meta)
        assert "@" not in meta_text, row.meta
        for token in forbidden:
            assert token not in meta_text, (token, row.meta)


def _create_provider(
    client: TestClient,
    headers: dict[str, str],
    *,
    adapter: str = "llm_mock",
    **overrides: Any,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "code": _code(),
        "name": "Mock Provider",
        "adapter": adapter,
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
    model_key: str = "priced-llm",
    kind: str = "llm",
) -> dict[str, Any]:
    resp = client.post(
        f"/api/v1/admin/providers/{provider_id}/models",
        json={"model_key": model_key, "display_name": model_key, "kind": kind},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    body: dict[str, Any] = resp.json()
    return body


def test_platform_admin_guard(
    model_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert model_client.get("/api/v1/admin/providers").status_code == 401
    user_headers, _ = _user(model_client)
    attempts = [
        ("GET", "/api/v1/admin/providers", None),
        (
            "POST",
            "/api/v1/admin/providers",
            {"code": _code(), "name": "Nope", "adapter": "llm_mock"},
        ),
        ("PATCH", f"/api/v1/admin/providers/{uuid.uuid4()}", {"name": "Nope"}),
        ("GET", "/api/v1/admin/model-prices", None),
        (
            "POST",
            "/api/v1/admin/model-prices",
            {
                "provider_model_id": str(uuid.uuid4()),
                "unit": "request",
                "unit_price": 1,
                "credit_rate": 1,
            },
        ),
    ]
    for method, path, body in attempts:
        resp = model_client.request(method, path, json=body, headers=user_headers)
        assert resp.status_code == 403, (method, path, resp.text)
        assert resp.json()["code"] == "FORBIDDEN"

    admin_headers, _ = _admin(model_client)
    ok = model_client.get("/api/v1/admin/providers", headers=admin_headers)
    assert ok.status_code == 200
    assert isinstance(ok.json(), list)

    monkeypatch.setenv("PLATFORM_ADMIN_EMAILS", "")
    get_settings.cache_clear()
    empty = model_client.get("/api/v1/admin/providers", headers=admin_headers)
    assert empty.status_code == 403
    assert empty.json()["code"] == "FORBIDDEN"


def test_provider_crud_validation_duplicate_and_audit(
    model_client: TestClient, app_db: ModuleType
) -> None:
    headers, admin = _admin(model_client)
    code = _code()
    payload = {
        "code": code,
        "name": "Mock LLM",
        "adapter": "llm_mock",
        "base_url": None,
        "credential_ref": None,
        "config": {"timeout_s": 5},
        "enabled": True,
    }
    created = model_client.post("/api/v1/admin/providers", json=payload, headers=headers)
    assert created.status_code == 201, created.text
    provider = created.json()
    assert provider["code"] == code and provider["adapter"] == "llm_mock"
    assert provider["base_url"] is None and provider["credential_ref"] is None
    assert provider["config"] == {"timeout_s": 5} and provider["enabled"] is True
    assert provider["id"] and provider["created_at"] and provider["updated_at"]

    for extra in ({"id": str(uuid.uuid4())}, {"created_at": "2026-01-01T00:00:00Z"}):
        bad = model_client.post(
            "/api/v1/admin/providers",
            json={**payload, "code": _code(), **extra},
            headers=headers,
        )
        assert bad.status_code == 422, bad.text

    unknown = model_client.post(
        "/api/v1/admin/providers",
        json={**payload, "code": _code(), "adapter": "no_such_adapter"},
        headers=headers,
    )
    assert unknown.status_code == 422
    assert unknown.json()["code"] == "INVALID_ADAPTER"

    bad_urls = (
        "http://api.example.com",
        "https://127.0.0.1",
        "https://10.0.0.5",
        "https://169.254.169.254",
        "https://[::1]",
    )
    for bad_url in bad_urls:
        bad = model_client.post(
            "/api/v1/admin/providers",
            json={**payload, "code": _code(), "base_url": bad_url},
            headers=headers,
        )
        assert bad.status_code == 422, (bad_url, bad.text)

    real_code = _code()
    real = model_client.post(
        "/api/v1/admin/providers",
        json={
            "code": real_code,
            "name": "Real LLM",
            "adapter": "openai_compatible",
            "base_url": "https://1.1.1.1/v1",
            "credential_ref": "env:SOME_REF",
            "config": {},
        },
        headers=headers,
    )
    assert real.status_code == 201, real.text
    assert real.json()["base_url"] == "https://1.1.1.1/v1"
    assert real.json()["credential_ref"] == "env:SOME_REF"

    dup = model_client.post("/api/v1/admin/providers", json=payload, headers=headers)
    assert dup.status_code == 409
    assert dup.json()["code"] == "CONFLICT"

    listed = model_client.get("/api/v1/admin/providers", headers=headers)
    assert listed.status_code == 200
    assert {code, real_code} <= {p["code"] for p in listed.json()}

    pid = provider["id"]
    updated = model_client.patch(
        f"/api/v1/admin/providers/{pid}",
        json={"name": "Renamed", "enabled": False, "config": {"timeout_s": 9}},
        headers=headers,
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["name"] == "Renamed"
    assert updated.json()["enabled"] is False
    assert updated.json()["config"] == {"timeout_s": 9}

    bad_patches = (
        {"adapter": "nope"},
        {"base_url": "http://x.test"},
        {},
        {"name": None},
    )
    for bad_patch in bad_patches:
        resp = model_client.patch(
            f"/api/v1/admin/providers/{pid}", json=bad_patch, headers=headers
        )
        assert resp.status_code == 422, (bad_patch, resp.text)
    missing = model_client.patch(
        f"/api/v1/admin/providers/{uuid.uuid4()}",
        json={"name": "X"},
        headers=headers,
    )
    assert missing.status_code == 404
    assert missing.json()["code"] == "NOT_FOUND"

    tenant_id = _admin_tenant_id(app_db, admin["id"])
    create_audits = _model_audits(app_db, tenant_id, "model.provider.create")
    assert len(create_audits) == 2
    assert any(str(row.target_id) == pid for row in create_audits)
    update_audits = _model_audits(app_db, tenant_id, "model.provider.update")
    assert len(update_audits) == 1
    assert str(update_audits[0].target_id) == pid
    assert update_audits[0].meta["fields"] == ["config", "enabled", "name"]
    _assert_meta_clean(create_audits + update_audits, "SOME_REF", "1.1.1.1")


def test_provider_connectivity_probe(
    model_client: TestClient, app_db: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers, admin = _admin(model_client)
    mock = _create_provider(model_client, headers)
    ok = model_client.post(
        f"/api/v1/admin/providers/{mock['id']}/test", headers=headers
    )
    assert ok.status_code == 200
    assert ok.json() == {"ok": True}

    real = _create_provider(
        model_client,
        headers,
        adapter="openai_compatible",
        base_url="https://1.1.1.1/v1",
        credential_ref="env:MISSING_PROVIDER_KEY_XYZ",
    )
    failed = model_client.post(
        f"/api/v1/admin/providers/{real['id']}/test", headers=headers
    )
    assert failed.status_code == 200
    failed_body = failed.json()
    assert failed_body["ok"] is False
    assert "MISSING_PROVIDER_KEY_XYZ" in failed_body["error"]

    missing = model_client.post(
        f"/api/v1/admin/providers/{uuid.uuid4()}/test", headers=headers
    )
    assert missing.status_code == 404

    # A real adapter with a resolved credential surfaces upstream 401 messages.
    from app.modules.v1.generation import service as generation_service

    class _FakeResponse:
        status_code = 401
        text = ""

        def json(self) -> dict[str, Any]:
            return {"error": {"message": "invalid provider key"}}

    class _FakeHttp:
        def __init__(self, **_kwargs: Any) -> None:
            pass

        def __enter__(self) -> "_FakeHttp":
            return self

        def __exit__(self, *_exc: object) -> None:
            pass

        def get(self, _url: str, **_kwargs: Any) -> _FakeResponse:
            return _FakeResponse()

    monkeypatch.setenv("PRESENT_PROVIDER_KEY", "super-secret-token")
    monkeypatch.setattr(generation_service, "SafeHttpClient", _FakeHttp)
    unauthenticated = _create_provider(
        model_client,
        headers,
        adapter="openai_compatible",
        base_url="https://1.1.1.1/v1",
        credential_ref="env:PRESENT_PROVIDER_KEY",
    )
    denied = model_client.post(
        f"/api/v1/admin/providers/{unauthenticated['id']}/test", headers=headers
    )
    assert denied.status_code == 200
    assert denied.json() == {"ok": False, "error": "HTTP 401: invalid provider key"}

    tenant_id = _admin_tenant_id(app_db, admin["id"])
    audits = _model_audits(app_db, tenant_id, "model.provider.test")
    assert len(audits) == 3
    _assert_meta_clean(
        audits, "MISSING_PROVIDER_KEY_XYZ", "PRESENT_PROVIDER_KEY", "super-secret-token"
    )


def test_provider_model_crud_and_snapshot(
    model_client: TestClient, app_db: ModuleType
) -> None:
    headers, admin = _admin(model_client)
    provider = _create_provider(model_client, headers)
    pid = provider["id"]
    params_schema = {"type": "object", "properties": {"temperature": {"type": "number"}}}
    payload = {
        "model_key": "mock-llm-1",
        "display_name": "Mock LLM",
        "kind": "llm",
        "capabilities": {"structured_output": True, "max_duration_s": 60},
        "defaults": {"temperature": 0.7},
        "params_schema": params_schema,
        "enabled": True,
    }
    created = model_client.post(
        f"/api/v1/admin/providers/{pid}/models", json=payload, headers=headers
    )
    assert created.status_code == 201, created.text
    model = created.json()
    assert model["provider_id"] == pid and model["model_key"] == "mock-llm-1"
    assert model["kind"] == "llm"
    assert model["capabilities"] == payload["capabilities"]
    assert model["defaults"] == {"temperature": 0.7}
    assert model["params_schema"] == params_schema
    mid = model["id"]

    bad_payloads = (
        {**payload, "model_key": "k2", "kind": "audio"},
        {
            **payload,
            "model_key": "k3",
            "params_schema": {"type": "object", "required": "nope"},
        },
        {**payload, "model_key": "k4", "id": str(uuid.uuid4())},
    )
    for bad_payload in bad_payloads:
        bad = model_client.post(
            f"/api/v1/admin/providers/{pid}/models", json=bad_payload, headers=headers
        )
        assert bad.status_code == 422, (bad_payload, bad.text)
    dup = model_client.post(
        f"/api/v1/admin/providers/{pid}/models", json=payload, headers=headers
    )
    assert dup.status_code == 409
    assert dup.json()["code"] == "CONFLICT"
    missing_provider = model_client.post(
        f"/api/v1/admin/providers/{uuid.uuid4()}/models", json=payload, headers=headers
    )
    assert missing_provider.status_code == 404

    listed = model_client.get(
        f"/api/v1/admin/providers/{pid}/models", headers=headers
    )
    assert listed.status_code == 200
    assert [m["id"] for m in listed.json()] == [mid]
    assert (
        model_client.get(
            f"/api/v1/admin/providers/{uuid.uuid4()}/models", headers=headers
        ).status_code
        == 404
    )

    updated = model_client.patch(
        f"/api/v1/admin/provider-models/{mid}",
        json={
            "display_name": "Renamed",
            "enabled": False,
            "defaults": {"temperature": 0.2},
        },
        headers=headers,
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["display_name"] == "Renamed"
    assert updated.json()["enabled"] is False
    assert updated.json()["defaults"] == {"temperature": 0.2}
    bad_patches = (
        {"kind": "audio"},
        {"params_schema": {"type": 123}},
        {},
        {"display_name": None},
    )
    for bad_patch in bad_patches:
        resp = model_client.patch(
            f"/api/v1/admin/provider-models/{mid}", json=bad_patch, headers=headers
        )
        assert resp.status_code == 422, (bad_patch, resp.text)
    missing_model = model_client.patch(
        f"/api/v1/admin/provider-models/{uuid.uuid4()}",
        json={"display_name": "X"},
        headers=headers,
    )
    assert missing_model.status_code == 404
    assert missing_model.json()["code"] == "NOT_FOUND"

    from app.core.db import SessionLocal
    from app.modules.v1.generation import service
    from app.modules.v1.generation.models import ProviderModel as OrmProviderModel

    with SessionLocal() as session:
        orm = session.get(OrmProviderModel, uuid.UUID(mid))
        assert orm is not None
        snapshot = service.provider_model_snapshot(orm)
    assert snapshot == {
        "provider_model_id": mid,
        "provider_id": pid,
        "provider_code": provider["code"],
        "adapter": "llm_mock",
        "model_key": "mock-llm-1",
        "display_name": "Renamed",
        "kind": "llm",
        "capabilities": payload["capabilities"],
        "defaults": {"temperature": 0.2},
        "params_schema": params_schema,
        "enabled": False,
    }

    tenant_id = _admin_tenant_id(app_db, admin["id"])
    create_audits = _model_audits(app_db, tenant_id, "model.provider_model.create")
    assert len(create_audits) == 1
    assert str(create_audits[0].target_id) == mid
    update_audits = _model_audits(app_db, tenant_id, "model.provider_model.update")
    assert len(update_audits) == 1
    assert str(update_audits[0].target_id) == mid
    assert update_audits[0].meta["fields"] == ["defaults", "display_name", "enabled"]
    _assert_meta_clean(create_audits + update_audits)


def test_model_prices_versioning_effective_price_and_audit(
    model_client: TestClient, app_db: ModuleType
) -> None:
    headers, admin = _admin(model_client)
    provider = _create_provider(model_client, headers)
    created_model = _create_model(model_client, headers, provider["id"])
    mid = created_model["id"]

    p1_payload = {
        "provider_model_id": mid,
        "unit": "1k_tokens",
        "unit_price": "1.5",
        "credit_rate": "10",
        "currency": "CNY",
        "effective_from": "2020-01-01T00:00:00+00:00",
    }
    p1_resp = model_client.post(
        "/api/v1/admin/model-prices", json=p1_payload, headers=headers
    )
    assert p1_resp.status_code == 201, p1_resp.text
    p1 = p1_resp.json()
    assert p1["provider_model_id"] == mid
    assert Decimal(str(p1["unit_price"])) == Decimal("1.5")
    assert Decimal(str(p1["credit_rate"])) == Decimal("10")
    assert p1["currency"] == "CNY"

    p2_payload = {
        "provider_model_id": mid,
        "unit": "1k_tokens",
        "unit_price": 2,
        "credit_rate": 12.5,
        "effective_from": "2020-06-01T00:00:00+00:00",
    }
    p2_resp = model_client.post(
        "/api/v1/admin/model-prices", json=p2_payload, headers=headers
    )
    assert p2_resp.status_code == 201, p2_resp.text
    p2 = p2_resp.json()

    bad_prices = (
        ({"unit_price": -1}, 422),
        ({"credit_rate": -0.5}, 422),
        ({"provider_model_id": str(uuid.uuid4())}, 404),
        ({"id": str(uuid.uuid4())}, 422),
    )
    for override, expected_status in bad_prices:
        bad = model_client.post(
            "/api/v1/admin/model-prices",
            json={**p1_payload, **override},
            headers=headers,
        )
        assert bad.status_code == expected_status, (override, bad.text)

    from app.core.db import SessionLocal
    from app.modules.v1.generation import service

    model_uuid = uuid.UUID(mid)
    with SessionLocal() as session:
        at_early = datetime(2020, 3, 1, tzinfo=timezone.utc)
        at_boundary = datetime(2020, 6, 1, tzinfo=timezone.utc)
        at_late = datetime(2021, 1, 1, tzinfo=timezone.utc)
        assert str(service.effective_price(session, model_uuid, at=at_early).id) == p1["id"]
        assert (
            str(service.effective_price(session, model_uuid, at=at_boundary).id)
            == p2["id"]
        )
        assert str(service.effective_price(session, model_uuid, at=at_late).id) == p2["id"]
        assert str(service.effective_price(session, model_uuid).id) == p2["id"]
        with pytest.raises(AppError) as before_earliest:
            service.effective_price(
                session,
                model_uuid,
                at=datetime(2019, 12, 31, tzinfo=timezone.utc),
            )
        assert before_earliest.value.code == "NO_PRICE"
        assert before_earliest.value.status_code == 409
        with pytest.raises(AppError) as unpriced:
            service.effective_price(session, uuid.uuid4())
        assert unpriced.value.code == "NO_PRICE"

    updated = model_client.patch(
        f"/api/v1/admin/model-prices/{p1['id']}",
        json={"unit_price": "1.75", "effective_from": "2020-02-01T00:00:00Z"},
        headers=headers,
    )
    assert updated.status_code == 200, updated.text
    assert Decimal(str(updated.json()["unit_price"])) == Decimal("1.75")
    assert updated.json()["effective_from"].startswith("2020-02-01")

    bad_patches = (
        {"unit_price": -1},
        {"credit_rate": "not-a-number"},
        {"provider_model_id": mid},
        {},
        {"unit": None},
    )
    for bad_patch in bad_patches:
        resp = model_client.patch(
            f"/api/v1/admin/model-prices/{p1['id']}", json=bad_patch, headers=headers
        )
        assert resp.status_code == 422, (bad_patch, resp.text)
    missing = model_client.patch(
        f"/api/v1/admin/model-prices/{uuid.uuid4()}",
        json={"unit_price": 1},
        headers=headers,
    )
    assert missing.status_code == 404
    assert missing.json()["code"] == "NOT_FOUND"

    listed = model_client.get(
        f"/api/v1/admin/model-prices?provider_model_id={mid}", headers=headers
    )
    assert listed.status_code == 200
    assert {p["id"] for p in listed.json()} == {p1["id"], p2["id"]}
    empty = model_client.get(
        f"/api/v1/admin/model-prices?provider_model_id={uuid.uuid4()}", headers=headers
    )
    assert empty.status_code == 200
    assert empty.json() == []

    tenant_id = _admin_tenant_id(app_db, admin["id"])
    create_audits = _model_audits(app_db, tenant_id, "model.price.create")
    assert len(create_audits) == 2
    assert {str(row.target_id) for row in create_audits} == {p1["id"], p2["id"]}
    update_audits = _model_audits(app_db, tenant_id, "model.price.update")
    assert len(update_audits) == 1
    assert str(update_audits[0].target_id) == p1["id"]
    assert update_audits[0].meta["fields"] == ["effective_from", "unit_price"]
    _assert_meta_clean(create_audits + update_audits)

def test_admin_bootstrap_token_is_required_for_allowlisted_email(
    model_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    other_admin = "other-admin@example.test"
    payload = {"email": other_admin, "password": PASSWORD, "display_name": "Other Admin"}
    missing = model_client.post("/api/v1/auth/register", json=payload)
    assert missing.status_code == 403
    assert missing.json()["code"] == "INVALID_ADMIN_BOOTSTRAP_TOKEN"
    wrong = model_client.post(
        "/api/v1/auth/register", json=payload, headers={"X-Admin-Bootstrap-Token": "wrong"}
    )
    assert wrong.status_code == 403
    # With the token unconfigured, allowlisted admin emails cannot be registered at all.
    monkeypatch.setenv("PLATFORM_ADMIN_BOOTSTRAP_TOKEN", "")
    get_settings.cache_clear()
    unconfigured = model_client.post(
        "/api/v1/auth/register",
        json=payload,
        headers={"X-Admin-Bootstrap-Token": "anything"},
    )
    assert unconfigured.status_code == 403
    assert unconfigured.json()["code"] == "INVALID_ADMIN_BOOTSTRAP_TOKEN"
    monkeypatch.setenv("PLATFORM_ADMIN_BOOTSTRAP_TOKEN", "test-admin-bootstrap-token")
    get_settings.cache_clear()
    created = model_client.post(
        "/api/v1/auth/register",
        json=payload,
        headers={"X-Admin-Bootstrap-Token": "test-admin-bootstrap-token"},
    )
    assert created.status_code == 201, created.text
    login_resp = model_client.post(
        "/api/v1/auth/login", json={"email": other_admin, "password": PASSWORD}
    )
    assert login_resp.status_code == 200
    headers = {"Authorization": f"Bearer {login_resp.json()['access_token']}"}
    assert model_client.get("/api/v1/admin/providers", headers=headers).status_code == 200


def test_unverified_admin_cannot_access_admin_endpoints(
    model_client: TestClient, app_db: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    other_admin = "other-admin@example.test"
    created = model_client.post(
        "/api/v1/auth/register",
        json={"email": other_admin, "password": PASSWORD, "display_name": "Other Admin"},
        headers={"X-Admin-Bootstrap-Token": "test-admin-bootstrap-token"},
    )
    assert created.status_code == 201, created.text
    # Simulate a legacy account registered before v1.3.4 (email not verified).
    with app_db.engine.begin() as conn:
        conn.execute(
            text("UPDATE erik_app_user SET email_verified_at = NULL WHERE email = :e"),
            {"e": other_admin},
        )
    monkeypatch.setenv("PLATFORM_ADMIN_BOOTSTRAP_TOKEN", "")
    get_settings.cache_clear()
    login_resp = model_client.post(
        "/api/v1/auth/login", json={"email": other_admin, "password": PASSWORD}
    )
    assert login_resp.status_code == 200
    headers = {"Authorization": f"Bearer {login_resp.json()['access_token']}"}
    assert model_client.get("/api/v1/admin/providers", headers=headers).status_code == 403
    with app_db.engine.begin() as conn:
        conn.execute(
            text("UPDATE erik_app_user SET email_verified_at = now() WHERE email = :e"),
            {"e": other_admin},
        )
    assert model_client.get("/api/v1/admin/providers", headers=headers).status_code == 200


def test_existing_unverified_admin_can_verify_with_bootstrap_token(
    model_client: TestClient,
    app_db: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    other_admin = "other-admin@example.test"
    created = model_client.post(
        "/api/v1/auth/register",
        json={"email": other_admin, "password": PASSWORD, "display_name": "Other Admin"},
        headers={"X-Admin-Bootstrap-Token": "test-admin-bootstrap-token"},
    )
    assert created.status_code == 201, created.text
    with app_db.engine.begin() as conn:
        conn.execute(
            text("UPDATE erik_app_user SET email_verified_at = NULL WHERE email = :e"),
            {"e": other_admin},
        )
    monkeypatch.setenv("PLATFORM_ADMIN_BOOTSTRAP_TOKEN", "")
    get_settings.cache_clear()
    tokens = _login(model_client, other_admin)
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    assert model_client.get("/api/v1/admin/providers", headers=headers).status_code == 403

    monkeypatch.setenv("PLATFORM_ADMIN_BOOTSTRAP_TOKEN", "test-admin-bootstrap-token")
    get_settings.cache_clear()
    missing = model_client.post("/api/v1/auth/verify-email/bootstrap", headers=headers)
    assert missing.status_code == 403
    assert missing.json()["code"] == "INVALID_ADMIN_BOOTSTRAP_TOKEN"
    wrong = model_client.post(
        "/api/v1/auth/verify-email/bootstrap",
        headers={**headers, "X-Admin-Bootstrap-Token": "wrong"},
    )
    assert wrong.status_code == 403
    verified = model_client.post(
        "/api/v1/auth/verify-email/bootstrap",
        headers={**headers, "X-Admin-Bootstrap-Token": "test-admin-bootstrap-token"},
    )
    assert verified.status_code == 200, verified.text
    assert model_client.get("/api/v1/admin/providers", headers=headers).status_code == 200
    again = model_client.post(
        "/api/v1/auth/verify-email/bootstrap",
        headers={**headers, "X-Admin-Bootstrap-Token": "test-admin-bootstrap-token"},
    )
    assert again.status_code == 200
