# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Auth core integration tests: register, login, sessions, refresh rotation, rate limit."""

import os
import time
import uuid
from collections.abc import Iterator
from types import ModuleType
from typing import Any

import jwt
import pytest
from fastapi.testclient import TestClient
from redis import Redis
from sqlalchemy import text

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import decode_token
from app.main import create_app

REDIS_DB15 = "redis://127.0.0.1:6379/15"
TEST_EMAIL_DOMAIN = "@example.test"
PASSWORD = "CorrectHorse!1"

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
}


@pytest.fixture()
def auth_client(pg_url: str, app_db: ModuleType) -> Iterator[TestClient]:
    saved = {key: os.environ.get(key) for key in ENV}
    os.environ.update(ENV)
    get_settings.cache_clear()
    client = TestClient(create_app())
    try:
        yield client
    finally:
        with app_db.engine.begin() as conn:
            conn.execute(
                text(
                    "DELETE FROM erik_tenant WHERE id IN ("
                    "SELECT tm.tenant_id FROM erik_tenant_member tm "
                    "JOIN erik_app_user u ON u.id = tm.user_id "
                    "WHERE u.email LIKE :pattern)"
                ),
                {"pattern": f"%{TEST_EMAIL_DOMAIN}"},
            )
            conn.execute(
                text("DELETE FROM erik_app_user WHERE email LIKE :pattern"),
                {"pattern": f"%{TEST_EMAIL_DOMAIN}"},
            )
        redis_client = Redis.from_url(REDIS_DB15, decode_responses=True)
        try:
            keys = list(redis_client.scan_iter(match=f"rl:*{TEST_EMAIL_DOMAIN}*"))
            if keys:
                redis_client.delete(*keys)
        finally:
            redis_client.close()
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        get_settings.cache_clear()


def _email() -> str:
    return f"user-{uuid.uuid4().hex}{TEST_EMAIL_DOMAIN}"


def _register(
    client: TestClient,
    email: str,
    password: str = PASSWORD,
    display_name: str = "Test User",
) -> dict[str, Any]:
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "display_name": display_name},
    )
    assert resp.status_code == 201, resp.text
    body: dict[str, Any] = resp.json()
    return body


def _login(client: TestClient, email: str, password: str = PASSWORD) -> dict[str, Any]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    body: dict[str, Any] = resp.json()
    return body


def _auth_headers(tokens: dict[str, Any]) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def _scalar(app_db: ModuleType, sql: str, **params: Any) -> Any:
    with app_db.engine.connect() as conn:
        return conn.execute(text(sql), params).scalar()


def _rows(app_db: ModuleType, sql: str, **params: Any) -> list[Any]:
    with app_db.engine.connect() as conn:
        return list(conn.execute(text(sql), params).all())


def test_register_creates_personal_tenant(
    auth_client: TestClient, app_db: ModuleType
) -> None:
    email = _email()
    body = _register(auth_client, email, display_name="Alice")
    assert body["email"] == email
    assert body["display_name"] == "Alice"
    assert "password" not in body
    assert "password_hash" not in body

    user_id = body["id"]
    user = _rows(
        app_db,
        "SELECT email, password_hash, auth_version, status FROM erik_app_user WHERE id = :id",
        id=user_id,
    )[0]
    assert user.email == email
    assert user.password_hash.startswith("$argon2id$")
    assert user.auth_version == 1
    assert user.status == "active"

    tenant = _rows(
        app_db,
        "SELECT t.id, t.type, t.plan_code, tm.role FROM erik_tenant t "
        "JOIN erik_tenant_member tm ON tm.tenant_id = t.id WHERE tm.user_id = :uid",
        uid=user_id,
    )[0]
    assert tenant.type == "personal"
    assert tenant.plan_code == "personal_free"
    assert tenant.role == "owner"

    billing = _rows(
        app_db,
        "SELECT credit_balance FROM erik_billing_account WHERE tenant_id = :tid",
        tid=tenant.id,
    )[0]
    assert float(billing.credit_balance) == 0.0

    audits = _rows(
        app_db,
        "SELECT action FROM erik_audit_log WHERE tenant_id = :tid AND actor_id = :uid",
        tid=tenant.id,
        uid=user_id,
    )
    assert [row.action for row in audits] == ["auth.register"]

    duplicate = auth_client.post(
        "/api/v1/auth/register",
        json={"email": email.upper(), "password": PASSWORD, "display_name": "Alice 2"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == "EMAIL_TAKEN"


def test_login_and_me(auth_client: TestClient, app_db: ModuleType) -> None:
    email = _email()
    _register(auth_client, email, display_name="Bob")
    tokens = _login(auth_client, email)
    assert tokens["token_type"] == "bearer"
    assert tokens["access_token"]
    assert tokens["refresh_token"]

    me = auth_client.get("/api/v1/me", headers=_auth_headers(tokens))
    assert me.status_code == 200
    assert me.json()["email"] == email
    assert me.json()["display_name"] == "Bob"

    assert auth_client.get("/api/v1/me").status_code == 401

    bad = auth_client.post(
        "/api/v1/auth/login", json={"email": email, "password": "wrong-password"}
    )
    assert bad.status_code == 401
    assert bad.json()["code"] == "INVALID_CREDENTIALS"

    unknown = auth_client.post(
        "/api/v1/auth/login", json={"email": _email(), "password": "wrong-password"}
    )
    assert unknown.status_code == 401
    assert unknown.json()["code"] == "INVALID_CREDENTIALS"

    actions = [
        row.action
        for row in _rows(
            app_db,
            "SELECT action FROM erik_audit_log WHERE actor_id = :uid ORDER BY id",
            uid=me.json()["id"],
        )
    ]
    assert "auth.login" in actions
    assert "auth.failed" in actions


def test_refresh_rotation_reuse_detects(
    auth_client: TestClient, app_db: ModuleType
) -> None:
    email = _email()
    _register(auth_client, email)
    first = _login(auth_client, email)

    refreshed = auth_client.post(
        "/api/v1/auth/refresh", json={"refresh_token": first["refresh_token"]}
    )
    assert refreshed.status_code == 200, refreshed.text
    second = refreshed.json()
    assert second["refresh_token"] != first["refresh_token"]
    assert auth_client.get("/api/v1/me", headers=_auth_headers(second)).status_code == 200

    user_id = _scalar(app_db, "SELECT id FROM erik_app_user WHERE email = :email", email=email)
    sessions = _rows(
        app_db,
        "SELECT id, revoked_at, replaced_by FROM erik_user_session WHERE user_id = :uid",
        uid=user_id,
    )
    assert len(sessions) == 2
    old = [row for row in sessions if row.revoked_at is not None][0]
    new = [row for row in sessions if row.revoked_at is None][0]
    assert old.replaced_by == new.id

    replay = auth_client.post(
        "/api/v1/auth/refresh", json={"refresh_token": first["refresh_token"]}
    )
    assert replay.status_code == 401
    assert replay.json()["code"] == "TOKEN_REUSED"

    active = _scalar(
        app_db,
        "SELECT count(*) FROM erik_user_session WHERE user_id = :uid AND revoked_at IS NULL",
        uid=user_id,
    )
    assert active == 0

    after_reuse = auth_client.post(
        "/api/v1/auth/refresh", json={"refresh_token": second["refresh_token"]}
    )
    assert after_reuse.status_code == 401

    actions = [
        row.action
        for row in _rows(
            app_db,
            "SELECT action FROM erik_audit_log WHERE actor_id = :uid ORDER BY id",
            uid=user_id,
        )
    ]
    assert "auth.refresh" in actions
    assert "auth.token_reused" in actions


def test_logout_revokes_session(auth_client: TestClient, app_db: ModuleType) -> None:
    email = _email()
    _register(auth_client, email)
    tokens = _login(auth_client, email)
    user_id = _scalar(app_db, "SELECT id FROM erik_app_user WHERE email = :email", email=email)

    resp = auth_client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": tokens["refresh_token"]},
        headers=_auth_headers(tokens),
    )
    assert resp.status_code == 204

    assert (
        _scalar(
            app_db,
            "SELECT count(*) FROM erik_user_session WHERE user_id = :uid AND revoked_at IS NULL",
            uid=user_id,
        )
        == 0
    )
    assert (
        _scalar(
            app_db,
            "SELECT count(*) FROM erik_user_session "
            "WHERE user_id = :uid AND revoked_at IS NOT NULL",
            uid=user_id,
        )
        == 1
    )

    replay = auth_client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert replay.status_code == 401
    assert auth_client.get("/api/v1/auth/sessions", headers=_auth_headers(tokens)).json() == []


def test_sessions_list_and_revoke(auth_client: TestClient, app_db: ModuleType) -> None:
    email = _email()
    _register(auth_client, email)
    first = _login(auth_client, email)
    second = _login(auth_client, email)
    headers = _auth_headers(first)

    listed = auth_client.get("/api/v1/auth/sessions", headers=headers)
    assert listed.status_code == 200
    sessions = listed.json()
    assert len(sessions) == 2
    for item in sessions:
        assert "refresh_token_hash" not in item
        assert "refresh_token" not in item

    first_sid = str(decode_token(first["refresh_token"], "refresh").sid)
    assert first_sid in {item["id"] for item in sessions}

    revoked = auth_client.delete(f"/api/v1/auth/sessions/{first_sid}", headers=headers)
    assert revoked.status_code == 204
    remaining = auth_client.get("/api/v1/auth/sessions", headers=headers).json()
    assert first_sid not in {item["id"] for item in remaining}
    assert len(remaining) == 1

    other_email = _email()
    _register(auth_client, other_email)
    other = _login(auth_client, other_email)
    other_headers = _auth_headers(other)
    cross = auth_client.delete(
        f"/api/v1/auth/sessions/{remaining[0]['id']}", headers=other_headers
    )
    assert cross.status_code == 404
    assert cross.json()["code"] == "SESSION_NOT_FOUND"
    assert len(auth_client.get("/api/v1/auth/sessions", headers=headers).json()) == 1

    logout_all = auth_client.delete("/api/v1/auth/sessions", headers=headers)
    assert logout_all.status_code == 204
    assert auth_client.get("/api/v1/auth/sessions", headers=headers).json() == []
    assert len(auth_client.get("/api/v1/auth/sessions", headers=other_headers).json()) == 1
    assert (
        auth_client.post(
            "/api/v1/auth/refresh", json={"refresh_token": second["refresh_token"]}
        ).status_code
        == 401
    )


def test_update_me_display_name(
    auth_client: TestClient, app_db: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    email = _email()
    registered = _register(auth_client, email, display_name="Before")
    user_id = registered["id"]
    tokens = _login(auth_client, email)
    headers = _auth_headers(tokens)

    resp = auth_client.patch("/api/v1/me", json={"display_name": "After"}, headers=headers)
    assert resp.status_code == 200
    assert resp.json()["display_name"] == "After"

    me = auth_client.get("/api/v1/me", headers=headers)
    assert me.json()["display_name"] == "After"
    assert (
        _scalar(app_db, "SELECT display_name FROM erik_app_user WHERE email = :email", email=email)
        == "After"
    )

    audits = _rows(
        app_db,
        "SELECT action, target_type, target_id, meta FROM erik_audit_log "
        "WHERE actor_id = :uid AND action = 'auth.profile_update'",
        uid=user_id,
    )
    assert len(audits) == 1
    assert audits[0].target_type == "user"
    assert str(audits[0].target_id) == user_id
    assert "After" not in str(audits[0].meta)

    # Audit failure rolls back the profile change in the same transaction.
    from app.modules.v1.auth import service

    def _boom(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("audit sink down")

    with monkeypatch.context() as patch:
        patch.setattr(service, "audit", _boom)
        with pytest.raises(RuntimeError):
            auth_client.patch("/api/v1/me", json={"display_name": "Broken"}, headers=headers)

    assert (
        _scalar(app_db, "SELECT display_name FROM erik_app_user WHERE email = :email", email=email)
        == "After"
    )
    assert (
        _scalar(
            app_db,
            "SELECT count(*) FROM erik_audit_log WHERE actor_id = :uid "
            "AND action = 'auth.profile_update'",
            uid=user_id,
        )
        == 1
    )

    invalid = auth_client.patch("/api/v1/me", json={"display_name": ""}, headers=headers)
    assert invalid.status_code == 422
    assert (
        _scalar(
            app_db,
            "SELECT count(*) FROM erik_audit_log WHERE actor_id = :uid "
            "AND action = 'auth.profile_update'",
            uid=user_id,
        )
        == 1
    )
    assert auth_client.patch("/api/v1/me", json={"display_name": "Nope"}).status_code == 401


def test_auth_version_bump_invalidates_access_token(
    auth_client: TestClient, app_db: ModuleType
) -> None:
    email = _email()
    _register(auth_client, email)
    tokens = _login(auth_client, email)
    headers = _auth_headers(tokens)
    assert auth_client.get("/api/v1/me", headers=headers).status_code == 200

    with app_db.engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE erik_app_user SET auth_version = auth_version + 1 WHERE email = :email"
            ),
            {"email": email},
        )

    resp = auth_client.get("/api/v1/me", headers=headers)
    assert resp.status_code == 401
    assert resp.json()["code"] == "INVALID_TOKEN"


def test_jwt_rejects_alg_none_and_wrong_audience(auth_client: TestClient) -> None:
    settings = get_settings()
    now = int(time.time())
    claims = {
        "sub": str(uuid.uuid4()),
        "tid": str(uuid.uuid4()),
        "typ": "access",
        "av": 1,
        "iss": settings.JWT_ISSUER,
        "aud": settings.JWT_AUDIENCE,
        "iat": now,
        "exp": now + 900,
    }
    alg_none = jwt.encode(
        claims, key="", algorithm="none", headers={"kid": settings.JWT_KID}
    )
    wrong_audience = jwt.encode(
        {**claims, "aud": "other-service"},
        settings.JWT_SECRET,
        algorithm="HS256",
        headers={"kid": settings.JWT_KID},
    )
    for token in (alg_none, wrong_audience):
        with pytest.raises(AppError) as exc:
            decode_token(token, "access")
        assert exc.value.status_code == 401
        resp = auth_client.get(
            "/api/v1/me", headers={"Authorization": f"Bearer {token}"}
        )
        assert resp.status_code == 401


def test_login_rate_limit_and_progressive_delay(
    auth_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    email = _email()
    _register(auth_client, email)

    from app.modules.v1.auth import service

    delays: list[float] = []
    monkeypatch.setattr(service, "sleep", delays.append)

    for _ in range(5):
        resp = auth_client.post(
            "/api/v1/auth/login", json={"email": email, "password": "WrongPassword1"}
        )
        assert resp.status_code == 401
        assert resp.json()["code"] == "INVALID_CREDENTIALS"

    assert len(delays) == 5
    assert delays[0] > 0
    assert delays == sorted(delays)
    assert delays[-1] > delays[0]

    limited = auth_client.post(
        "/api/v1/auth/login", json={"email": email, "password": PASSWORD}
    )
    assert limited.status_code == 429
    assert limited.json()["code"] == "RATE_LIMITED"
    retry_after = limited.headers.get("retry-after")
    assert retry_after is not None
    assert int(retry_after) >= 1
    assert len(delays) == 5


def test_register_rate_limit_blocks_excessive_attempts(
    auth_client: TestClient, app_db: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.modules.v1.auth import service

    monkeypatch.setattr(service, "REGISTER_MAX_ATTEMPTS", 2)
    for _ in range(2):
        resp = auth_client.post(
            "/api/v1/auth/register",
            json={"email": _email(), "password": PASSWORD, "display_name": "Rate"},
        )
        assert resp.status_code == 201, resp.text
    third = auth_client.post(
        "/api/v1/auth/register",
        json={"email": _email(), "password": PASSWORD, "display_name": "Rate"},
    )
    assert third.status_code == 429, third.text
    assert third.json()["code"] == "RATE_LIMITED"
    assert third.headers.get("retry-after")
