# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Integration tests for platform credentials, tenant BYOK and secret resolution."""

import base64
import os
import uuid
from collections.abc import Iterator
from types import ModuleType
from typing import Any

import pytest
from fastapi.testclient import TestClient
from redis import Redis
from sqlalchemy import text

from app.core.config import get_settings
from app.main import create_app

REDIS_DB15 = "redis://127.0.0.1:6379/15"
TEST_EMAIL_DOMAIN = "@example.test"
PASSWORD = "CorrectHorse!1"
ADMIN_EMAIL = "platform-admin@example.test"
PROVIDER_CODE_PREFIX = "m3-"
ENC_KEY = base64.b64encode(bytes(range(32))).decode("ascii")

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
    "PLATFORM_ADMIN_EMAILS": ADMIN_EMAIL,
    "PLATFORM_ADMIN_BOOTSTRAP_TOKEN": "test-admin-bootstrap-token",
    "CREDENTIAL_ENC_KEY": ENC_KEY,
}

MASKED_FIELDS = {"id", "name", "status", "provider_id", "last4"}


def _clear_redis_keys() -> None:
    client = Redis.from_url(REDIS_DB15, decode_responses=True)
    try:
        keys = list(client.scan_iter(match=f"rl:*{TEST_EMAIL_DOMAIN}*"))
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


@pytest.fixture()
def cred_client(pg_url: str, app_db: ModuleType) -> Iterator[TestClient]:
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


def _user(client: TestClient) -> tuple[dict[str, str], dict[str, Any]]:
    email = _email()
    user = _register(client, email)
    return _headers(_login(client, email)), user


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
    client: TestClient, admin_headers: dict[str, str], **overrides: Any
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "code": _code(),
        "name": "Mock Provider",
        "adapter": "llm_mock",
        **overrides,
    }
    resp = client.post("/api/v1/admin/providers", json=payload, headers=admin_headers)
    assert resp.status_code == 201, resp.text
    body: dict[str, Any] = resp.json()
    return body


def _create_tenant(
    client: TestClient, tokens: dict[str, Any], *, name: str, type_: str = "team"
) -> str:
    resp = client.post(
        "/api/v1/tenants",
        json={"name": name, "type": type_},
        headers=_headers(tokens),
    )
    assert resp.status_code == 201, resp.text
    tid: str = resp.json()["id"]
    return tid


def test_byok_requires_feature_and_secret_is_write_only(
    cred_client: TestClient, app_db: ModuleType
) -> None:
    admin_headers, _admin_user = _admin(cred_client)
    provider = _create_provider(cred_client, admin_headers)
    email = _email()
    user = _register(cred_client, email)
    tokens = _login(cred_client, email)
    team_id = _create_tenant(cred_client, tokens, name="BYOK Team")
    team_headers = _headers(tokens, team_id)
    secret = "sk-live-very-secret-value-1234567890wxyz"
    payload = {
        "provider_id": provider["id"],
        "name": "Team key",
        "secret": secret,
        "extra": {"region": "cn"},
    }
    path = "/api/v1/tenants/current/provider-credentials"

    denied = cred_client.post(path, json=payload, headers=team_headers)
    assert denied.status_code == 403
    assert denied.json()["code"] == "FORBIDDEN"

    enabled = cred_client.patch(
        "/api/v1/tenants/current",
        json={"settings": {"features": {"byok": True}}},
        headers=team_headers,
    )
    assert enabled.status_code == 200, enabled.text
    assert enabled.json()["features"]["byok"] is True

    created = cred_client.post(path, json=payload, headers=team_headers)
    assert created.status_code == 201, created.text
    body = created.json()
    assert secret not in created.text
    assert set(body) == MASKED_FIELDS
    assert body["name"] == "Team key" and body["status"] == "active"
    assert body["provider_id"] == provider["id"]
    assert body["last4"] == secret[-4:] and len(body["last4"]) <= 4

    stored = _rows(
        app_db,
        "SELECT tenant_id, provider_id, name, secret_cipher, key_version, extra, "
        "status, created_by FROM erik_provider_credential WHERE id = :id",
        id=body["id"],
    )
    assert len(stored) == 1
    row = stored[0]
    assert str(row.tenant_id) == team_id and str(row.provider_id) == provider["id"]
    assert secret not in row.secret_cipher and row.secret_cipher != secret
    assert row.secret_cipher.startswith("v1:")
    assert row.key_version == 1 and row.extra == {"region": "cn"}
    assert row.status == "active" and str(row.created_by) == user["id"]

    listed = cred_client.get(path, headers=team_headers)
    assert listed.status_code == 200
    assert [c["id"] for c in listed.json()] == [body["id"]]
    assert secret not in listed.text
    assert set(listed.json()[0]) == MASKED_FIELDS

    from app.core.db import with_tenant
    from app.modules.v1.generation import credential_service

    provider_id = uuid.UUID(provider["id"])
    with with_tenant(team_id) as session:
        cred = credential_service.get_active_credential(
            session, uuid.UUID(team_id), provider_id
        )
        assert cred is not None and str(cred.id) == body["id"]
        assert credential_service.decrypt_credential(cred) == secret
        masked = credential_service.credential_masked(cred)
        assert set(masked) == MASKED_FIELDS
        assert str(masked["id"]) == body["id"]
        assert masked["last4"] == secret[-4:]
        assert secret not in str(masked)

    editor_email = _email()
    editor = _register(cred_client, editor_email)
    editor_tokens = _login(cred_client, editor_email)
    with app_db.engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO erik_tenant_member (tenant_id, user_id, role) "
                "VALUES (:t, :u, 'editor')"
            ),
            {"t": team_id, "u": editor["id"]},
        )
    editor_headers = _headers(editor_tokens, team_id)
    assert cred_client.get(path, headers=editor_headers).status_code == 200
    assert cred_client.post(path, json=payload, headers=editor_headers).status_code == 403
    assert (
        cred_client.delete(f"{path}/{body['id']}", headers=editor_headers).status_code == 403
    )

    revoked = cred_client.delete(f"{path}/{body['id']}", headers=team_headers)
    assert revoked.status_code == 204
    with with_tenant(team_id) as session:
        assert (
            credential_service.get_active_credential(session, uuid.UUID(team_id), provider_id)
            is None
        )
    assert (
        _scalar(
            app_db,
            "SELECT status FROM erik_provider_credential WHERE id = :id",
            id=body["id"],
        )
        == "revoked"
    )

    audits = _rows(
        app_db,
        "SELECT action, actor_id, target_id, meta FROM erik_audit_log "
        "WHERE tenant_id = :t AND action LIKE 'model.credential.%' ORDER BY id",
        t=team_id,
    )
    assert [a.action for a in audits] == [
        "model.credential.create",
        "model.credential.revoke",
    ]
    for audit_row in audits:
        assert str(audit_row.actor_id) == user["id"]
        assert str(audit_row.target_id) == body["id"]
        assert secret not in str(audit_row.meta)
        assert "cipher" not in str(audit_row.meta) and "@" not in str(audit_row.meta)
        assert audit_row.meta["provider_id"] == provider["id"]
    assert audits[0].meta["status"] == "active"
    assert audits[1].meta["status"] == "revoked"


def test_cross_tenant_isolation_via_tenant_header(
    cred_client: TestClient, app_db: ModuleType
) -> None:
    admin_headers, _ = _admin(cred_client)
    provider = _create_provider(cred_client, admin_headers)
    email = _email()
    _register(cred_client, email)
    tokens = _login(cred_client, email)
    team_a = _create_tenant(cred_client, tokens, name="Team A", type_="enterprise")
    team_b = _create_tenant(cred_client, tokens, name="Team B", type_="enterprise")
    headers_a = _headers(tokens, team_a)
    headers_b = _headers(tokens, team_b)
    path = "/api/v1/tenants/current/provider-credentials"

    current_a = cred_client.get("/api/v1/tenants/current", headers=headers_a)
    assert current_a.status_code == 200
    assert current_a.json()["features"]["byok"] is True

    secret_a = "tenant-a-secret-value-000011112222"
    secret_b = "tenant-b-secret-value-333344445555"
    resp_a = cred_client.post(
        path,
        json={"provider_id": provider["id"], "name": "A key", "secret": secret_a},
        headers=headers_a,
    )
    assert resp_a.status_code == 201, resp_a.text
    id_a = resp_a.json()["id"]

    listed_b = cred_client.get(path, headers=headers_b)
    assert listed_b.status_code == 200
    assert listed_b.json() == []
    cross = cred_client.delete(f"{path}/{id_a}", headers=headers_b)
    assert cross.status_code == 404
    assert cross.json()["code"] == "NOT_FOUND"
    assert (
        _scalar(
            app_db,
            "SELECT status FROM erik_provider_credential WHERE id = :id",
            id=id_a,
        )
        == "active"
    )

    resp_b = cred_client.post(
        path,
        json={"provider_id": provider["id"], "name": "B key", "secret": secret_b},
        headers=headers_b,
    )
    assert resp_b.status_code == 201, resp_b.text
    assert [c["id"] for c in cred_client.get(path, headers=headers_a).json()] == [id_a]
    assert [c["id"] for c in cred_client.get(path, headers=headers_b).json()] == [
        resp_b.json()["id"]
    ]

    from app.core.db import SessionLocal, with_tenant
    from app.modules.v1.generation import credential_service
    from app.modules.v1.generation.models import Provider

    with SessionLocal() as session:
        provider_row = session.get(Provider, uuid.UUID(provider["id"]))
    assert provider_row is not None
    with with_tenant(team_a) as session:
        assert (
            credential_service.resolve_credential_secret(
                session, uuid.UUID(team_a), provider_row
            )
            == secret_a
        )
    with with_tenant(team_b) as session:
        assert (
            credential_service.resolve_credential_secret(
                session, uuid.UUID(team_b), provider_row
            )
            == secret_b
        )


def test_platform_credentials_crud_and_admin_guard(
    cred_client: TestClient, app_db: ModuleType
) -> None:
    admin_headers, admin = _admin(cred_client)
    provider = _create_provider(cred_client, admin_headers)
    assert cred_client.get("/api/v1/admin/credentials").status_code == 401
    user_headers, _ = _user(cred_client)
    attempts = (
        ("GET", "/api/v1/admin/credentials", None),
        (
            "POST",
            "/api/v1/admin/credentials",
            {
                "provider_id": provider["id"],
                "name": "Nope",
                "secret": "sk-nope-12345678",
            },
        ),
        ("DELETE", f"/api/v1/admin/credentials/{uuid.uuid4()}", None),
    )
    for method, path, body in attempts:
        resp = cred_client.request(method, path, json=body, headers=user_headers)
        assert resp.status_code == 403, (method, path, resp.text)
        assert resp.json()["code"] == "FORBIDDEN"

    platform_secret = "platform-secret-value-9876543210abcd"
    created = cred_client.post(
        "/api/v1/admin/credentials",
        json={
            "provider_id": provider["id"],
            "name": "Platform key",
            "secret": platform_secret,
            "extra": {"account": "prod"},
        },
        headers=admin_headers,
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert platform_secret not in created.text
    assert set(body) == MASKED_FIELDS
    assert body["last4"] == platform_secret[-4:]
    row = _rows(
        app_db,
        "SELECT tenant_id, secret_cipher, key_version, extra "
        "FROM erik_provider_credential WHERE id = :id",
        id=body["id"],
    )[0]
    assert row.tenant_id is None
    assert platform_secret not in row.secret_cipher
    assert row.secret_cipher.startswith("v1:")
    assert row.key_version == 1 and row.extra == {"account": "prod"}

    bad_payloads = (
        (
            {
                "provider_id": str(uuid.uuid4()),
                "name": "Missing provider",
                "secret": "sk-whatever-123456",
            },
            404,
        ),
        (
            {"provider_id": provider["id"], "name": "Empty secret", "secret": ""},
            422,
        ),
        (
            {
                "provider_id": provider["id"],
                "name": "Extra field",
                "secret": "sk-whatever-123456",
                "id": str(uuid.uuid4()),
            },
            422,
        ),
    )
    for bad_body, expected in bad_payloads:
        bad = cred_client.post(
            "/api/v1/admin/credentials", json=bad_body, headers=admin_headers
        )
        assert bad.status_code == expected, (bad_body, bad.text)

    listed = cred_client.get("/api/v1/admin/credentials", headers=admin_headers)
    assert listed.status_code == 200
    items = listed.json()
    assert any(item["id"] == body["id"] for item in items)
    assert all(set(item) == MASKED_FIELDS for item in items)
    assert platform_secret not in listed.text

    from app.core.db import SessionLocal
    from app.modules.v1.generation import credential_service
    from app.modules.v1.generation.models import Provider

    provider_uuid = uuid.UUID(provider["id"])
    with SessionLocal() as session:
        provider_row = session.get(Provider, provider_uuid)
        cred = credential_service.get_active_credential(
            session, uuid.uuid4(), provider_uuid
        )
        assert cred is not None and str(cred.id) == body["id"]
        assert credential_service.decrypt_credential(cred) == platform_secret
        assert (
            credential_service.resolve_credential_secret(session, None, provider_row)
            == platform_secret
        )

    owner_email = _email()
    _register(cred_client, owner_email)
    owner_tokens = _login(cred_client, owner_email)
    owner_headers = _headers(owner_tokens)
    deny = cred_client.delete(
        f"/api/v1/tenants/current/provider-credentials/{body['id']}",
        headers=owner_headers,
    )
    assert deny.status_code == 404
    assert (
        _scalar(
            app_db,
            "SELECT status FROM erik_provider_credential WHERE id = :id",
            id=body["id"],
        )
        == "active"
    )
    owner_team = _create_tenant(
        cred_client, owner_tokens, name="Owner Ent", type_="enterprise"
    )
    tenant_cred = cred_client.post(
        "/api/v1/tenants/current/provider-credentials",
        json={
            "provider_id": provider["id"],
            "name": "Tenant key",
            "secret": "tenant-only-secret-12345678",
        },
        headers={**owner_headers, "X-Tenant-Id": owner_team},
    )
    assert tenant_cred.status_code == 201, tenant_cred.text
    cross_delete = cred_client.delete(
        f"/api/v1/admin/credentials/{tenant_cred.json()['id']}",
        headers=admin_headers,
    )
    assert cross_delete.status_code == 404
    assert (
        _scalar(
            app_db,
            "SELECT status FROM erik_provider_credential WHERE id = :id",
            id=tenant_cred.json()["id"],
        )
        == "active"
    )

    deleted = cred_client.delete(
        f"/api/v1/admin/credentials/{body['id']}", headers=admin_headers
    )
    assert deleted.status_code == 204
    assert (
        _scalar(
            app_db,
            "SELECT status FROM erik_provider_credential WHERE id = :id",
            id=body["id"],
        )
        == "revoked"
    )
    with SessionLocal() as session:
        assert (
            credential_service.get_active_credential(session, None, provider_uuid) is None
        )
    assert (
        cred_client.delete(
            f"/api/v1/admin/credentials/{body['id']}", headers=admin_headers
        ).status_code
        == 204
    )
    missing = cred_client.delete(
        f"/api/v1/admin/credentials/{uuid.uuid4()}", headers=admin_headers
    )
    assert missing.status_code == 404
    assert missing.json()["code"] == "NOT_FOUND"

    admin_tenant_id = _admin_tenant_id(app_db, admin["id"])
    audits = _rows(
        app_db,
        "SELECT action, target_id, meta FROM erik_audit_log "
        "WHERE tenant_id = :t AND action LIKE 'model.credential.%' ORDER BY id",
        t=admin_tenant_id,
    )
    assert [a.action for a in audits] == [
        "model.credential.create",
        "model.credential.revoke",
    ]
    for audit_row in audits:
        assert str(audit_row.target_id) == body["id"]
        assert platform_secret not in str(audit_row.meta)
        assert "@" not in str(audit_row.meta)
        assert audit_row.meta["provider_id"] == provider["id"]


def test_validation_error_never_echoes_secret(
    cred_client: TestClient, app_db: ModuleType
) -> None:
    admin_headers, admin = _admin(cred_client)
    provider = _create_provider(cred_client, admin_headers)
    email = _email()
    _register(cred_client, email)
    tokens = _login(cred_client, email)
    team_id = _create_tenant(
        cred_client, tokens, name="Validation Team", type_="enterprise"
    )
    tenant_headers = _headers(tokens, team_id)
    oversized = "sk-" + "Z" * 9000
    paths = (
        ("/api/v1/admin/credentials", admin_headers),
        ("/api/v1/tenants/current/provider-credentials", tenant_headers),
    )
    for path, headers in paths:
        for secret in (oversized, "   "):
            resp = cred_client.post(
                path,
                json={"provider_id": provider["id"], "name": "Bad", "secret": secret},
                headers=headers,
            )
            assert resp.status_code == 422, resp.text
            body = resp.json()
            assert body["code"] == "VALIDATION_ERROR"
            assert oversized not in resp.text
            assert "Z" * 64 not in resp.text
            for error in body["details"]["errors"]:
                assert set(error) <= {"type", "loc", "msg"}
                assert "input" not in error and "ctx" not in error

    # An email-looking name must not make audit() reject the credential with a 500.
    odd_name = "ops@example.test"
    created = cred_client.post(
        "/api/v1/admin/credentials",
        json={
            "provider_id": provider["id"],
            "name": odd_name,
            "secret": "sk-valid-secret-12345678",
        },
        headers=admin_headers,
    )
    assert created.status_code == 201, created.text
    admin_tenant_id = _admin_tenant_id(app_db, admin["id"])
    audits = _rows(
        app_db,
        "SELECT meta FROM erik_audit_log WHERE tenant_id = :t "
        "AND action = 'model.credential.create'",
        t=admin_tenant_id,
    )
    assert len(audits) == 1
    assert odd_name not in str(audits[0].meta)


def test_resolve_credential_secret_prefers_byok_then_env_ref(
    cred_client: TestClient, app_db: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    admin_headers, _ = _admin(cred_client)
    env_name = f"M3_PLATFORM_KEY_{uuid.uuid4().hex[:8].upper()}"
    empty_name = f"{env_name}_EMPTY"
    missing_name = f"{env_name}_MISSING"
    platform_secret = "env-platform-secret-abcdef123456"
    monkeypatch.setenv(env_name, platform_secret)
    monkeypatch.setenv(empty_name, "")

    provider = _create_provider(
        cred_client,
        admin_headers,
        adapter="openai_compatible",
        base_url="https://1.1.1.1/v1",
        credential_ref=f"env:{env_name}",
    )
    vault_provider = _create_provider(
        cred_client,
        admin_headers,
        adapter="openai_compatible",
        base_url="https://1.1.1.1/v1",
        credential_ref="vault:secret/data/provider",
    )
    missing_provider = _create_provider(
        cred_client,
        admin_headers,
        adapter="openai_compatible",
        base_url="https://1.1.1.1/v1",
        credential_ref=f"env:{missing_name}",
    )
    empty_provider = _create_provider(
        cred_client,
        admin_headers,
        adapter="openai_compatible",
        base_url="https://1.1.1.1/v1",
        credential_ref=f"env:{empty_name}",
    )

    email = _email()
    _register(cred_client, email)
    tokens = _login(cred_client, email)
    team_id = _create_tenant(cred_client, tokens, name="Resolve Team", type_="enterprise")
    team_headers = _headers(tokens, team_id)
    tenant_secret = "tenant-byok-secret-abcdef123456789"
    platform_managed = "platform-managed-secret-xyz987654"

    from app.core.db import SessionLocal, with_tenant
    from app.modules.v1.generation import credential_service
    from app.modules.v1.generation.models import Provider

    def _provider(pid: str) -> Provider:
        with SessionLocal() as session:
            row = session.get(Provider, uuid.UUID(pid))
            assert row is not None
            return row

    provider_row = _provider(provider["id"])
    vault_row = _provider(vault_provider["id"])
    missing_row = _provider(missing_provider["id"])
    empty_row = _provider(empty_provider["id"])
    team_uuid = uuid.UUID(team_id)
    provider_uuid = uuid.UUID(provider["id"])

    with SessionLocal() as session:
        assert (
            credential_service.resolve_credential_secret(session, team_uuid, provider_row)
            == platform_secret
        )
        assert (
            credential_service.resolve_credential_secret(session, team_uuid, vault_row)
            is None
        )
        assert (
            credential_service.resolve_credential_secret(session, team_uuid, missing_row)
            is None
        )
        assert (
            credential_service.resolve_credential_secret(session, team_uuid, empty_row)
            is None
        )

    created = cred_client.post(
        "/api/v1/tenants/current/provider-credentials",
        json={
            "provider_id": provider["id"],
            "name": "Resolve key",
            "secret": tenant_secret,
        },
        headers=team_headers,
    )
    assert created.status_code == 201, created.text
    cred_id = created.json()["id"]
    assert (
        _scalar(
            app_db,
            "SELECT last_used_at FROM erik_provider_credential WHERE id = :id",
            id=cred_id,
        )
        is None
    )
    with with_tenant(team_id) as session:
        resolved = credential_service.resolve_credential_secret(
            session, team_uuid, provider_row
        )
    assert resolved == tenant_secret
    assert (
        _scalar(
            app_db,
            "SELECT last_used_at FROM erik_provider_credential WHERE id = :id",
            id=cred_id,
        )
        is not None
    )

    platform_cred = cred_client.post(
        "/api/v1/admin/credentials",
        json={
            "provider_id": provider["id"],
            "name": "Platform managed",
            "secret": platform_managed,
        },
        headers=admin_headers,
    )
    assert platform_cred.status_code == 201, platform_cred.text
    platform_cred_id = platform_cred.json()["id"]
    with with_tenant(team_id) as session:
        assert (
            credential_service.resolve_credential_secret(session, team_uuid, provider_row)
            == tenant_secret
        )

    assert (
        cred_client.delete(
            f"/api/v1/tenants/current/provider-credentials/{cred_id}",
            headers=team_headers,
        ).status_code
        == 204
    )
    with with_tenant(team_id) as session:
        active = credential_service.get_active_credential(
            session, team_uuid, provider_uuid
        )
        assert active is not None and str(active.id) == platform_cred_id
        assert (
            credential_service.resolve_credential_secret(session, team_uuid, provider_row)
            == platform_managed
        )

    assert (
        cred_client.delete(
            f"/api/v1/admin/credentials/{platform_cred_id}", headers=admin_headers
        ).status_code
        == 204
    )
    with SessionLocal() as session:
        assert (
            credential_service.resolve_credential_secret(session, team_uuid, provider_row)
            == platform_secret
        )
    monkeypatch.delenv(env_name)
    with SessionLocal() as session:
        assert (
            credential_service.resolve_credential_secret(session, team_uuid, provider_row)
            is None
        )
