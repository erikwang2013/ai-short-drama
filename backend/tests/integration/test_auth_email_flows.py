# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Integration tests for email verification, password reset and email change flows."""

import os
import re
import uuid
from collections.abc import Iterator
from types import ModuleType
from typing import Any

import pytest
from fastapi.testclient import TestClient
from redis import Redis
from sqlalchemy import text

from app.core.config import get_settings
from app.core.mail import CaptureMailer, set_mailer
from app.core.security import hash_token
from app.main import create_app

REDIS_DB15 = "redis://127.0.0.1:6379/15"
TEST_EMAIL_DOMAIN = "@example.test"
PASSWORD = "CorrectHorse!1"
NEW_PASSWORD = "NewCorrectHorse!2"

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
def capture_mailer() -> Iterator[CaptureMailer]:
    capture = CaptureMailer()
    set_mailer(capture)
    try:
        yield capture
    finally:
        set_mailer(None)


@pytest.fixture()
def email_client(
    pg_url: str, app_db: ModuleType, capture_mailer: CaptureMailer
) -> Iterator[TestClient]:
    saved = {key: os.environ.get(key) for key in ENV}
    os.environ.update(ENV)
    get_settings.cache_clear()
    _clear_redis_keys()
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


def _token_from(html_body: str) -> str:
    match = re.search(r"[?&]token=([A-Za-z0-9_\-]+)", html_body)
    assert match is not None, html_body
    return match.group(1)


def test_verify_email_register_mail_single_use(
    email_client: TestClient,
    capture_mailer: CaptureMailer,
    app_db: ModuleType,
) -> None:
    email = _email()
    registered = _register(email_client, email, display_name="<b>Eve</b>")
    user_id = registered["id"]

    assert len(capture_mailer.sent) == 1
    msg = capture_mailer.sent[0]
    assert msg.to == email
    assert "verify" in msg.subject.lower()
    assert "&lt;b&gt;Eve&lt;/b&gt;" in msg.html
    assert "<b>Eve</b>" not in msg.html
    raw = _token_from(msg.html)

    stored = _rows(
        app_db,
        "SELECT purpose, token_hash, used_at FROM erik_auth_token WHERE user_id = :uid",
        uid=user_id,
    )
    assert len(stored) == 1
    assert stored[0].purpose == "verify_email"
    assert stored[0].token_hash == hash_token(raw)
    assert stored[0].used_at is None
    assert (
        _scalar(app_db, "SELECT email_verified_at FROM erik_app_user WHERE id = :uid", uid=user_id)
        is None
    )

    verified = email_client.post("/api/v1/auth/verify-email", json={"token": raw})
    assert verified.status_code == 200, verified.text
    assert (
        _scalar(app_db, "SELECT email_verified_at FROM erik_app_user WHERE id = :uid", uid=user_id)
        is not None
    )

    audits = _rows(
        app_db,
        "SELECT action, target_type, target_id, meta FROM erik_audit_log "
        "WHERE actor_id = :uid AND action = 'auth.email_verified'",
        uid=user_id,
    )
    assert len(audits) == 1
    assert audits[0].target_type == "user"
    assert str(audits[0].target_id) == user_id
    assert raw not in str(audits[0].meta)

    reuse = email_client.post("/api/v1/auth/verify-email", json={"token": raw})
    assert reuse.status_code == 400
    assert reuse.json()["code"] == "INVALID_TOKEN"

    tokens = _login(email_client, email)
    already = email_client.post(
        "/api/v1/auth/verify-email/resend", headers=_auth_headers(tokens)
    )
    assert already.status_code == 409
    assert already.json()["code"] == "EMAIL_ALREADY_VERIFIED"


def test_verify_email_resend_expired_and_wrong_purpose(
    email_client: TestClient,
    capture_mailer: CaptureMailer,
    app_db: ModuleType,
) -> None:
    email = _email()
    registered = _register(email_client, email)
    user_id = registered["id"]
    tokens = _login(email_client, email)

    assert email_client.post("/api/v1/auth/verify-email/resend").status_code == 401
    capture_mailer.clear()
    resend = email_client.post(
        "/api/v1/auth/verify-email/resend", headers=_auth_headers(tokens)
    )
    assert resend.status_code == 200, resend.text
    assert len(capture_mailer.sent) == 1
    assert capture_mailer.sent[0].to == email
    fresh = _token_from(capture_mailer.sent[0].html)

    with app_db.engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE erik_auth_token SET expires_at = now() - interval '1 minute' "
                "WHERE user_id = :uid"
            ),
            {"uid": user_id},
        )
    expired = email_client.post("/api/v1/auth/verify-email", json={"token": fresh})
    assert expired.status_code == 400
    assert expired.json()["code"] == "INVALID_TOKEN"

    from app.modules.v1.auth import service

    reset_raw = service.issue_token(uuid.UUID(user_id), "reset_password")
    wrong_purpose = email_client.post(
        "/api/v1/auth/verify-email", json={"token": reset_raw}
    )
    assert wrong_purpose.status_code == 400
    assert wrong_purpose.json()["code"] == "INVALID_TOKEN"


def test_forgot_password_identical_response(
    email_client: TestClient,
    capture_mailer: CaptureMailer,
    app_db: ModuleType,
) -> None:
    email = _email()
    registered = _register(email_client, email, display_name="Fay")
    user_id = registered["id"]
    capture_mailer.clear()

    known = email_client.post("/api/v1/auth/forgot-password", json={"email": email})
    assert known.status_code == 200
    assert len(capture_mailer.sent) == 1
    msg = capture_mailer.sent[0]
    assert msg.to == email
    assert "reset" in msg.subject.lower()
    assert "Fay" in msg.html
    raw = _token_from(msg.html)

    unknown = email_client.post(
        "/api/v1/auth/forgot-password", json={"email": _email()}
    )
    assert unknown.status_code == known.status_code
    assert unknown.json() == known.json()
    assert len(capture_mailer.sent) == 1

    audits = _rows(
        app_db,
        "SELECT action, meta FROM erik_audit_log "
        "WHERE actor_id = :uid AND action = 'auth.password_reset_requested'",
        uid=user_id,
    )
    assert len(audits) == 1
    assert raw not in str(audits[0].meta)

    stored = _rows(
        app_db,
        "SELECT purpose, token_hash FROM erik_auth_token "
        "WHERE user_id = :uid AND purpose = 'reset_password'",
        uid=user_id,
    )
    assert len(stored) == 1
    assert stored[0].token_hash == hash_token(raw)

    upper = email_client.post(
        "/api/v1/auth/forgot-password", json={"email": f"  {email.upper()} "}
    )
    assert upper.status_code == 200
    assert upper.json() == known.json()


def test_reset_password_revokes_sessions_and_tokens(
    email_client: TestClient,
    capture_mailer: CaptureMailer,
    app_db: ModuleType,
) -> None:
    email = _email()
    registered = _register(email_client, email)
    user_id = registered["id"]
    first = _login(email_client, email)
    second = _login(email_client, email)

    capture_mailer.clear()
    forgot = email_client.post("/api/v1/auth/forgot-password", json={"email": email})
    assert forgot.status_code == 200
    raw = _token_from(capture_mailer.sent[0].html)

    with app_db.engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE erik_auth_token SET expires_at = now() - interval '1 minute' "
                "WHERE user_id = :uid"
            ),
            {"uid": user_id},
        )
    expired = email_client.post(
        "/api/v1/auth/reset-password",
        json={"token": raw, "new_password": NEW_PASSWORD},
    )
    assert expired.status_code == 400
    assert expired.json()["code"] == "INVALID_TOKEN"

    capture_mailer.clear()
    again = email_client.post("/api/v1/auth/forgot-password", json={"email": email})
    assert again.status_code == 200
    raw = _token_from(capture_mailer.sent[0].html)

    weak = email_client.post(
        "/api/v1/auth/reset-password", json={"token": raw, "new_password": "short"}
    )
    assert weak.status_code == 422

    reset = email_client.post(
        "/api/v1/auth/reset-password",
        json={"token": raw, "new_password": NEW_PASSWORD},
    )
    assert reset.status_code == 200, reset.text

    user = _rows(
        app_db,
        "SELECT auth_version, password_changed_at, password_hash "
        "FROM erik_app_user WHERE id = :uid",
        uid=user_id,
    )[0]
    assert user.auth_version == 2
    assert user.password_changed_at is not None
    assert user.password_hash.startswith("$argon2id$")

    assert (
        _scalar(
            app_db,
            "SELECT count(*) FROM erik_user_session WHERE user_id = :uid AND revoked_at IS NULL",
            uid=user_id,
        )
        == 0
    )
    for tokens in (first, second):
        assert (
            email_client.post(
                "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
            ).status_code
            == 401
        )
        assert email_client.get("/api/v1/me", headers=_auth_headers(tokens)).status_code == 401

    old_login = email_client.post(
        "/api/v1/auth/login", json={"email": email, "password": PASSWORD}
    )
    assert old_login.status_code == 401
    assert _login(email_client, email, NEW_PASSWORD)["access_token"]

    reuse = email_client.post(
        "/api/v1/auth/reset-password",
        json={"token": raw, "new_password": "AnotherPass!3"},
    )
    assert reuse.status_code == 400
    assert reuse.json()["code"] == "INVALID_TOKEN"

    audits = _rows(
        app_db,
        "SELECT action, meta FROM erik_audit_log "
        "WHERE actor_id = :uid AND action = 'auth.password_reset'",
        uid=user_id,
    )
    assert len(audits) == 1
    meta_text = str(audits[0].meta)
    assert raw not in meta_text
    assert NEW_PASSWORD not in meta_text


def test_password_change_rate_limited_before_password_verify(
    email_client: TestClient,
    capture_mailer: CaptureMailer,
    app_db: ModuleType,
) -> None:
    email = _email()
    registered = _register(email_client, email)
    user_id = registered["id"]
    tokens = _login(email_client, email)
    headers = _auth_headers(tokens)
    for _ in range(10):
        wrong = email_client.post(
            "/api/v1/me/password",
            json={"current_password": "WrongPass!1", "new_password": NEW_PASSWORD},
            headers=headers,
        )
        assert wrong.status_code == 403
        assert wrong.json()["code"] == "INVALID_PASSWORD"
    blocked = email_client.post(
        "/api/v1/me/password",
        json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        headers=headers,
    )
    assert blocked.status_code == 429
    assert blocked.json()["code"] == "RATE_LIMITED"
    assert int(blocked.headers["retry-after"]) >= 1
    assert (
        _scalar(app_db, "SELECT auth_version FROM erik_app_user WHERE id = :uid", uid=user_id)
        == 1
    )


def test_change_password_requires_current_password(
    email_client: TestClient,
    capture_mailer: CaptureMailer,
    app_db: ModuleType,
) -> None:
    email = _email()
    registered = _register(email_client, email)
    user_id = registered["id"]
    tokens = _login(email_client, email)
    headers = _auth_headers(tokens)

    assert (
        email_client.post(
            "/api/v1/me/password",
            json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        ).status_code
        == 401
    )
    missing = email_client.post(
        "/api/v1/me/password", json={"new_password": NEW_PASSWORD}, headers=headers
    )
    assert missing.status_code == 403
    assert missing.json()["code"] == "INVALID_PASSWORD"
    wrong = email_client.post(
        "/api/v1/me/password",
        json={"current_password": "WrongPass!1", "new_password": NEW_PASSWORD},
        headers=headers,
    )
    assert wrong.status_code == 403
    assert wrong.json()["code"] == "INVALID_PASSWORD"
    assert (
        _scalar(app_db, "SELECT auth_version FROM erik_app_user WHERE id = :uid", uid=user_id)
        == 1
    )
    assert (
        _scalar(
            app_db,
            "SELECT count(*) FROM erik_audit_log "
            "WHERE actor_id = :uid AND action = 'auth.password_changed'",
            uid=user_id,
        )
        == 0
    )

    changed = email_client.post(
        "/api/v1/me/password",
        json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        headers=headers,
    )
    assert changed.status_code == 200, changed.text
    assert (
        _scalar(app_db, "SELECT auth_version FROM erik_app_user WHERE id = :uid", uid=user_id)
        == 2
    )
    assert (
        _scalar(
            app_db,
            "SELECT password_changed_at FROM erik_app_user WHERE id = :uid",
            uid=user_id,
        )
        is not None
    )
    assert (
        _scalar(
            app_db,
            "SELECT count(*) FROM erik_user_session WHERE user_id = :uid AND revoked_at IS NULL",
            uid=user_id,
        )
        == 0
    )
    assert email_client.get("/api/v1/me", headers=headers).status_code == 401
    assert (
        email_client.post(
            "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
        ).status_code
        == 401
    )
    assert (
        email_client.post(
            "/api/v1/auth/login", json={"email": email, "password": PASSWORD}
        ).status_code
        == 401
    )
    assert _login(email_client, email, NEW_PASSWORD)["access_token"]

    audits = _rows(
        app_db,
        "SELECT meta FROM erik_audit_log "
        "WHERE actor_id = :uid AND action = 'auth.password_changed'",
        uid=user_id,
    )
    assert len(audits) == 1
    assert NEW_PASSWORD not in str(audits[0].meta)


def test_email_change_requires_password_and_sends_two_emails(
    email_client: TestClient,
    capture_mailer: CaptureMailer,
    app_db: ModuleType,
) -> None:
    email = _email()
    new_email = _email()
    registered = _register(email_client, email, display_name="Gina <script>")
    user_id = registered["id"]
    tokens = _login(email_client, email)
    headers = _auth_headers(tokens)
    capture_mailer.clear()

    missing = email_client.post(
        "/api/v1/me/email-change", json={"new_email": new_email}, headers=headers
    )
    assert missing.status_code == 403
    assert missing.json()["code"] == "INVALID_PASSWORD"

    wrong = email_client.post(
        "/api/v1/me/email-change",
        json={"new_email": new_email, "current_password": "WrongPass!1"},
        headers=headers,
    )
    assert wrong.status_code == 403
    assert wrong.json()["code"] == "INVALID_PASSWORD"
    assert capture_mailer.sent == []
    assert (
        _scalar(app_db, "SELECT pending_email FROM erik_app_user WHERE id = :uid", uid=user_id)
        is None
    )

    other = _email()
    _register(email_client, other)
    capture_mailer.clear()
    taken = email_client.post(
        "/api/v1/me/email-change",
        json={"new_email": other, "current_password": PASSWORD},
        headers=headers,
    )
    assert taken.status_code == 409
    assert taken.json()["code"] == "EMAIL_TAKEN"
    assert capture_mailer.sent == []

    same = email_client.post(
        "/api/v1/me/email-change",
        json={"new_email": email, "current_password": PASSWORD},
        headers=headers,
    )
    assert same.status_code == 400
    assert capture_mailer.sent == []

    ok = email_client.post(
        "/api/v1/me/email-change",
        json={"new_email": new_email, "current_password": PASSWORD},
        headers=headers,
    )
    assert ok.status_code == 200, ok.text
    assert len(capture_mailer.sent) == 2
    old_mail = [m for m in capture_mailer.sent if m.to == email]
    new_mail = [m for m in capture_mailer.sent if m.to == new_email]
    assert len(old_mail) == 1
    assert len(new_mail) == 1
    assert "Gina &lt;script&gt;" in new_mail[0].html
    assert "<script>" not in new_mail[0].html
    assert new_email in old_mail[0].html
    raw = _token_from(new_mail[0].html)

    user = _rows(
        app_db,
        "SELECT email, pending_email, auth_version FROM erik_app_user WHERE id = :uid",
        uid=user_id,
    )[0]
    assert user.email == email
    assert user.pending_email == new_email
    assert user.auth_version == 1

    audits = _rows(
        app_db,
        "SELECT action, meta FROM erik_audit_log "
        "WHERE actor_id = :uid AND action = 'auth.email_change_requested'",
        uid=user_id,
    )
    assert len(audits) == 1
    assert raw not in str(audits[0].meta)
    assert new_email not in str(audits[0].meta)


def test_email_change_confirm_updates_email_and_bumps_auth_version(
    email_client: TestClient,
    capture_mailer: CaptureMailer,
    app_db: ModuleType,
) -> None:
    email = _email()
    new_email = _email()
    registered = _register(email_client, email)
    user_id = registered["id"]
    tokens = _login(email_client, email)
    headers = _auth_headers(tokens)
    capture_mailer.clear()

    request = email_client.post(
        "/api/v1/me/email-change",
        json={"new_email": new_email, "current_password": PASSWORD},
        headers=headers,
    )
    assert request.status_code == 200
    new_mail = [m for m in capture_mailer.sent if m.to == new_email][0]
    raw = _token_from(new_mail.html)

    wrong_purpose = email_client.post("/api/v1/auth/verify-email", json={"token": raw})
    assert wrong_purpose.status_code == 400

    confirmed = email_client.post("/api/v1/me/email-change/confirm", json={"token": raw})
    assert confirmed.status_code == 200, confirmed.text

    user = _rows(
        app_db,
        "SELECT email, pending_email, auth_version, email_verified_at "
        "FROM erik_app_user WHERE id = :uid",
        uid=user_id,
    )[0]
    assert user.email == new_email
    assert user.pending_email is None
    assert user.auth_version == 2
    assert user.email_verified_at is not None

    assert email_client.get("/api/v1/me", headers=headers).status_code == 401
    assert (
        email_client.post(
            "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
        ).status_code
        == 401
    )
    assert (
        _scalar(
            app_db,
            "SELECT count(*) FROM erik_user_session WHERE user_id = :uid AND revoked_at IS NULL",
            uid=user_id,
        )
        == 0
    )

    assert (
        email_client.post(
            "/api/v1/auth/login", json={"email": email, "password": PASSWORD}
        ).status_code
        == 401
    )
    assert _login(email_client, new_email, PASSWORD)["access_token"]

    reuse = email_client.post("/api/v1/me/email-change/confirm", json={"token": raw})
    assert reuse.status_code == 400
    assert reuse.json()["code"] == "INVALID_TOKEN"

    audits = _rows(
        app_db,
        "SELECT meta FROM erik_audit_log "
        "WHERE actor_id = :uid AND action = 'auth.email_change_confirmed'",
        uid=user_id,
    )
    assert len(audits) == 1
    assert raw not in str(audits[0].meta)


def test_email_change_confirm_conflict_returns_409(
    email_client: TestClient,
    capture_mailer: CaptureMailer,
    app_db: ModuleType,
) -> None:
    email_a = _email()
    target = _email()
    registered = _register(email_client, email_a)
    user_id = registered["id"]
    tokens = _login(email_client, email_a)
    capture_mailer.clear()

    request = email_client.post(
        "/api/v1/me/email-change",
        json={"new_email": target, "current_password": PASSWORD},
        headers=_auth_headers(tokens),
    )
    assert request.status_code == 200
    raw = _token_from([m for m in capture_mailer.sent if m.to == target][0].html)

    _register(email_client, target)
    conflict = email_client.post("/api/v1/me/email-change/confirm", json={"token": raw})
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "EMAIL_TAKEN"

    user = _rows(
        app_db,
        "SELECT email, pending_email, auth_version FROM erik_app_user WHERE id = :uid",
        uid=user_id,
    )[0]
    assert user.email == email_a
    assert user.pending_email == target
    assert user.auth_version == 1


def test_token_endpoints_rate_limited_by_ip(email_client: TestClient) -> None:
    for _ in range(20):
        resp = email_client.post("/api/v1/auth/verify-email", json={"token": "bogus-token"})
        assert resp.status_code == 400
    limited = email_client.post("/api/v1/auth/verify-email", json={"token": "bogus-token"})
    assert limited.status_code == 429
    assert limited.json()["code"] == "RATE_LIMITED"
    assert int(limited.headers["retry-after"]) >= 1

    other = email_client.post(
        "/api/v1/auth/reset-password",
        json={"token": "bogus-token", "new_password": NEW_PASSWORD},
    )
    assert other.status_code == 400
