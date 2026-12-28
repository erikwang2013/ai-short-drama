# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Regression tests for auth concurrency, logout tenant context, reset and mail fixes."""

import os
import re
import threading
import uuid
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from types import ModuleType
from typing import Any

import pytest
from fastapi.testclient import TestClient
from redis import Redis
from sqlalchemy import text

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.mail import CaptureMailer, set_mailer
from app.main import create_app

REDIS_DB15 = "redis://127.0.0.1:6379/15"
TEST_EMAIL_DOMAIN = "@example.test"
PASSWORD = "CorrectHorse!1"
NEW_PASSWORD = "NewCorrectHorse!2"
NEWER_PASSWORD = "NewestCorrectHorse!3"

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
}


def _clear_redis_keys() -> None:
    client = Redis.from_url(REDIS_DB15, decode_responses=True)
    try:
        keys = list(client.scan_iter(match="rl:token:*"))
        keys += list(client.scan_iter(match=f"rl:login:*{TEST_EMAIL_DOMAIN}*"))
        keys += list(client.scan_iter(match="rl:pwcheck:*"))
        if keys:
            client.delete(*keys)
    finally:
        client.close()


@pytest.fixture()
def auth_fixes_client(
    pg_url: str, app_db: ModuleType
) -> Iterator[tuple[TestClient, CaptureMailer]]:
    saved = {key: os.environ.get(key) for key in ENV}
    os.environ.update(ENV)
    get_settings.cache_clear()
    _clear_redis_keys()
    mailer = CaptureMailer()
    set_mailer(mailer)
    client = TestClient(create_app())
    try:
        yield client, mailer
    finally:
        set_mailer(None)
        with app_db.engine.begin() as conn:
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
        _clear_redis_keys()
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        get_settings.cache_clear()


def _email() -> str:
    return f"user-{uuid.uuid4().hex}{TEST_EMAIL_DOMAIN}"


def _register(
    client: TestClient, email: str, display_name: str = "Test User"
) -> dict[str, Any]:
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": PASSWORD, "display_name": display_name},
    )
    assert resp.status_code == 201, resp.text
    body: dict[str, Any] = resp.json()
    return body


def _login(client: TestClient, email: str, password: str = PASSWORD) -> dict[str, Any]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    body: dict[str, Any] = resp.json()
    return body


def _headers(tokens: dict[str, Any], tenant_id: str | None = None) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    if tenant_id is not None:
        headers["X-Tenant-Id"] = tenant_id
    return headers


def _scalar(app_db: ModuleType, sql: str, **params: Any) -> Any:
    with app_db.engine.connect() as conn:
        return conn.execute(text(sql), params).scalar()


def _rows(app_db: ModuleType, sql: str, **params: Any) -> list[Any]:
    with app_db.engine.connect() as conn:
        return list(conn.execute(text(sql), params).all())


def _token_from(html_body: str) -> str:
    match = re.search(r"[?&]token=([A-Za-z0-9_\-]+)", html_body)
    assert match is not None, html_body
    return match.group(1)


def test_concurrent_refresh_rotates_once_and_loser_gets_invalid_token(
    auth_fixes_client: tuple[TestClient, CaptureMailer], app_db: ModuleType
) -> None:
    from app.modules.v1.auth import service

    client, _mailer = auth_fixes_client
    email = _email()
    _register(client, email)
    tokens = _login(client, email)
    user_id = _scalar(app_db, "SELECT id FROM erik_app_user WHERE email = :email", email=email)

    barrier = threading.Barrier(2)

    def _attempt(_: int) -> tuple[str, Any]:
        barrier.wait()
        try:
            return ("ok", service.refresh(tokens["refresh_token"]))
        except AppError as exc:
            return ("err", (exc.code, exc.status_code))

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(_attempt, range(2)))

    winners = [result for result in results if result[0] == "ok"]
    losers = [result for result in results if result[0] == "err"]
    assert len(winners) == 1, results
    assert len(losers) == 1, results
    assert losers[0][1] == ("INVALID_TOKEN", 401)

    # Only the winner's replacement session is live; the loser minted nothing.
    assert (
        _scalar(
            app_db,
            "SELECT count(*) FROM erik_user_session WHERE user_id = :uid",
            uid=user_id,
        )
        == 2
    )
    assert (
        _scalar(
            app_db,
            "SELECT count(*) FROM erik_user_session WHERE user_id = :uid AND revoked_at IS NULL",
            uid=user_id,
        )
        == 1
    )
    assert (
        _scalar(
            app_db,
            "SELECT count(*) FROM erik_audit_log "
            "WHERE actor_id = :uid AND action = 'auth.token_reused'",
            uid=user_id,
        )
        == 0
    )

    new_refresh = winners[0][1].refresh_token
    refreshed = client.post("/api/v1/auth/refresh", json={"refresh_token": new_refresh})
    assert refreshed.status_code == 200, refreshed.text


def test_refresh_reuse_after_rotation_still_revokes_sessions(
    auth_fixes_client: tuple[TestClient, CaptureMailer], app_db: ModuleType
) -> None:
    client, _mailer = auth_fixes_client
    email = _email()
    _register(client, email)
    first = _login(client, email)
    rotated = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": first["refresh_token"]}
    )
    assert rotated.status_code == 200
    replay = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": first["refresh_token"]}
    )
    assert replay.status_code == 401
    assert replay.json()["code"] == "TOKEN_REUSED"
    user_id = _scalar(app_db, "SELECT id FROM erik_app_user WHERE email = :email", email=email)
    assert (
        _scalar(
            app_db,
            "SELECT count(*) FROM erik_user_session WHERE user_id = :uid AND revoked_at IS NULL",
            uid=user_id,
        )
        == 0
    )


def test_logout_revokes_session_and_audits_under_header_tenant(
    auth_fixes_client: tuple[TestClient, CaptureMailer], app_db: ModuleType
) -> None:
    client, _mailer = auth_fixes_client
    email = _email()
    owner = _register(client, email)
    tokens = _login(client, email)
    created = client.post(
        "/api/v1/tenants",
        json={"name": "Acme Studio", "type": "team"},
        headers=_headers(tokens),
    )
    assert created.status_code == 201, created.text
    team_id = created.json()["id"]
    personal_id = _scalar(
        app_db,
        "SELECT t.id FROM erik_tenant t JOIN erik_tenant_member tm ON tm.tenant_id = t.id "
        "WHERE tm.user_id = :uid AND t.type = 'personal'",
        uid=owner["id"],
    )

    logged_out = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": tokens["refresh_token"]},
        headers=_headers(tokens, team_id),
    )
    assert logged_out.status_code == 204, logged_out.text
    assert (
        _scalar(
            app_db,
            "SELECT count(*) FROM erik_user_session WHERE user_id = :uid AND revoked_at IS NULL",
            uid=owner["id"],
        )
        == 0
    )
    logout_tenants = _rows(
        app_db,
        "SELECT tenant_id FROM erik_audit_log WHERE actor_id = :uid AND action = 'auth.logout'",
        uid=owner["id"],
    )
    assert [str(row.tenant_id) for row in logout_tenants] == [team_id]

    # The access token stays a stateless JWT; sessions list reflects revocation.
    listed = client.get("/api/v1/auth/sessions", headers=_headers(tokens))
    assert listed.status_code == 200
    assert listed.json() == []

    # A non-member/unknown tenant header must not prevent revoking the session.
    second = _login(client, email)
    bogus = str(uuid.uuid4())
    still_logged_out = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": second["refresh_token"]},
        headers=_headers(second, bogus),
    )
    assert still_logged_out.status_code == 204
    assert (
        _scalar(
            app_db,
            "SELECT count(*) FROM erik_user_session WHERE user_id = :uid AND revoked_at IS NULL",
            uid=owner["id"],
        )
        == 0
    )
    logout_tenants = _rows(
        app_db,
        "SELECT tenant_id FROM erik_audit_log WHERE actor_id = :uid AND action = 'auth.logout' "
        "ORDER BY id",
        uid=owner["id"],
    )
    assert [str(row.tenant_id) for row in logout_tenants] == [team_id, str(personal_id)]


def test_forgot_password_unknown_does_no_token_or_mail_work(
    auth_fixes_client: tuple[TestClient, CaptureMailer], app_db: ModuleType
) -> None:
    client, mailer = auth_fixes_client
    email = _email()
    registered = _register(client, email)
    mailer.clear()

    known = client.post("/api/v1/auth/forgot-password", json={"email": email})
    assert known.status_code == 200
    assert len(mailer.sent) == 1
    mailer.clear()

    unknown_email = _email()
    unknown = client.post("/api/v1/auth/forgot-password", json={"email": unknown_email})
    assert unknown.status_code == 200
    assert unknown.json() == known.json()
    assert mailer.sent == []
    assert (
        _scalar(
            app_db,
            "SELECT count(*) FROM erik_auth_token t JOIN erik_app_user u ON u.id = t.user_id "
            "WHERE u.email = :email AND t.purpose = 'reset_password'",
            email=unknown_email,
        )
        == 0
    )
    assert (
        _scalar(
            app_db,
            "SELECT count(*) FROM erik_auth_token "
            "WHERE user_id = :uid AND purpose = 'reset_password'",
            uid=registered["id"],
        )
        == 1
    )


def test_reset_and_change_password_invalidate_email_change_tokens(
    auth_fixes_client: tuple[TestClient, CaptureMailer], app_db: ModuleType
) -> None:
    client, mailer = auth_fixes_client
    email = _email()
    new_email = _email()
    registered = _register(client, email)
    user_id = registered["id"]
    tokens = _login(client, email)
    mailer.clear()

    requested = client.post(
        "/api/v1/me/email-change",
        json={"new_email": new_email, "current_password": PASSWORD},
        headers=_headers(tokens),
    )
    assert requested.status_code == 200, requested.text
    change_raw = _token_from(
        [m for m in mailer.sent if m.to == new_email][0].html
    )
    mailer.clear()

    forgot = client.post("/api/v1/auth/forgot-password", json={"email": email})
    assert forgot.status_code == 200
    reset_raw = _token_from(mailer.sent[0].html)
    reset = client.post(
        "/api/v1/auth/reset-password",
        json={"token": reset_raw, "new_password": NEW_PASSWORD},
    )
    assert reset.status_code == 200, reset.text

    user = _rows(
        app_db,
        "SELECT email, pending_email, auth_version FROM erik_app_user WHERE id = :uid",
        uid=user_id,
    )[0]
    assert user.email == email
    assert user.pending_email is None
    assert user.auth_version == 2

    stale_confirm = client.post(
        "/api/v1/me/email-change/confirm", json={"token": change_raw}
    )
    assert stale_confirm.status_code == 400
    assert stale_confirm.json()["code"] == "INVALID_TOKEN"
    assert (
        _scalar(
            app_db,
            "SELECT count(*) FROM erik_auth_token "
            "WHERE user_id = :uid AND purpose = 'change_email' AND used_at IS NULL",
            uid=user_id,
        )
        == 0
    )

    # change_password clears pending_email and invalidates change_email tokens too.
    fresh = _login(client, email, NEW_PASSWORD)
    mailer.clear()
    second_new_email = _email()
    requested_again = client.post(
        "/api/v1/me/email-change",
        json={"new_email": second_new_email, "current_password": NEW_PASSWORD},
        headers=_headers(fresh),
    )
    assert requested_again.status_code == 200, requested_again.text
    change_raw2 = _token_from(
        [m for m in mailer.sent if m.to == second_new_email][0].html
    )
    changed = client.post(
        "/api/v1/me/password",
        json={"current_password": NEW_PASSWORD, "new_password": NEWER_PASSWORD},
        headers=_headers(fresh),
    )
    assert changed.status_code == 200, changed.text
    assert (
        _scalar(app_db, "SELECT pending_email FROM erik_app_user WHERE id = :uid", uid=user_id)
        is None
    )
    stale_confirm2 = client.post(
        "/api/v1/me/email-change/confirm", json={"token": change_raw2}
    )
    assert stale_confirm2.status_code == 400
    assert stale_confirm2.json()["code"] == "INVALID_TOKEN"
