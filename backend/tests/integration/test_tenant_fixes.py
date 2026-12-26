# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Regression tests for tenant settings merge, invite cleanup and supersede fixes."""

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
        keys = list(client.scan_iter(match=f"rl:login:*{TEST_EMAIL_DOMAIN}*"))
        keys += list(client.scan_iter(match="rl:invite:*"))
        keys += list(client.scan_iter(match="rl:invite_accept:*"))
        keys += list(client.scan_iter(match="rl:pwcheck:*"))
        keys += list(client.scan_iter(match="ent:*"))
        if keys:
            client.delete(*keys)
    finally:
        client.close()


@pytest.fixture()
def tenant_fixes_client(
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


def _scalar(app_db: ModuleType, sql: str, **params: Any) -> Any:
    with app_db.engine.connect() as conn:
        return conn.execute(text(sql), params).scalar()


def _create_team(client: TestClient, tokens: dict[str, Any]) -> str:
    resp = client.post(
        "/api/v1/tenants", json={"name": "Acme Studio"}, headers=_headers(tokens)
    )
    assert resp.status_code == 201, resp.text
    tid: str = resp.json()["id"]
    return tid


def _invite_token(mailer: CaptureMailer) -> str:
    invite_mails = [m for m in mailer.sent if "/invites/" in m.html]
    assert len(invite_mails) >= 1, mailer.sent
    match = re.search(r"/invites/([A-Za-z0-9_\-]+)", invite_mails[-1].html)
    assert match is not None, invite_mails[-1].html
    return match.group(1)


class _FailingMailer:
    def send(self, to: str, subject: str, html: str) -> None:
        raise RuntimeError("smtp unavailable")


def test_settings_patch_merges_sections_and_rejects_invalid(
    tenant_fixes_client: tuple[TestClient, CaptureMailer], app_db: ModuleType
) -> None:
    client, _mailer = tenant_fixes_client
    owner_email = _email()
    _register(client, owner_email)
    tokens = _login(client, owner_email)
    team_id = _create_team(client, tokens)
    team_headers = _headers(tokens, team_id)

    warm = client.get("/api/v1/tenants/current", headers=team_headers)
    assert warm.status_code == 200
    assert warm.json()["limits"]["seats"] == 10

    first = client.patch(
        "/api/v1/tenants/current",
        json={
            "settings": {
                "limits": {"seats": 20},
                "flow": {"auto_advance": True},
                "moderation": {"level": "strict"},
            }
        },
        headers=team_headers,
    )
    assert first.status_code == 200, first.text
    assert first.json()["limits"]["seats"] == 20
    assert first.json()["flow"]["auto_advance"] is True
    assert first.json()["settings"]["moderation"]["level"] == "strict"

    warmed = client.get("/api/v1/tenants/current", headers=team_headers)
    assert warmed.status_code == 200
    assert warmed.json()["limits"]["seats"] == 20
    assert warmed.json()["limits"]["concurrency"] == 4

    second = client.patch(
        "/api/v1/tenants/current",
        json={"settings": {"limits": {"concurrency": 8}}},
        headers=team_headers,
    )
    assert second.status_code == 200, second.text
    body = second.json()
    assert body["limits"]["seats"] == 20
    assert body["limits"]["concurrency"] == 8
    assert body["flow"]["auto_advance"] is True
    assert body["flow"]["checkpoints"] == ["keyframe_review", "final_review"]
    assert body["settings"]["moderation"]["level"] == "strict"
    assert body["settings"]["moderation"]["manual_review"] is True
    assert body["features"]["studio_mode"] is True

    # Entitlements cache version was invalidated: a fresh GET sees merged values.
    fetched = client.get("/api/v1/tenants/current", headers=team_headers)
    assert fetched.status_code == 200
    assert fetched.json()["limits"]["seats"] == 20
    assert fetched.json()["limits"]["concurrency"] == 8

    third = client.patch(
        "/api/v1/tenants/current",
        json={"settings": {"moderation": {"review_sla_hours": 48}}},
        headers=team_headers,
    )
    assert third.status_code == 200, third.text
    assert third.json()["settings"]["moderation"]["level"] == "strict"
    assert third.json()["settings"]["moderation"]["review_sla_hours"] == 48

    for bad_payload in (
        {"settings": {"limits": {"seats": -5}}},
        {"settings": {"limits": {"concurrency": 9, "seats": "ten"}}},
        {"settings": {"unknown_section": {}}},
    ):
        bad = client.patch(
            "/api/v1/tenants/current", json=bad_payload, headers=team_headers
        )
        assert bad.status_code == 422, (bad_payload, bad.text)
        assert bad.json()["code"] == "VALIDATION_ERROR"

    after_bad = client.get("/api/v1/tenants/current", headers=team_headers).json()
    assert after_bad["limits"]["seats"] == 20
    assert after_bad["limits"]["concurrency"] == 8
    assert after_bad["settings"]["moderation"]["level"] == "strict"
    assert after_bad["settings"]["moderation"]["review_sla_hours"] == 48
    assert (
        _scalar(
            app_db,
            "SELECT settings->'limits'->>'seats' FROM erik_tenant WHERE id = :t",
            t=team_id,
        )
        == "20"
    )
    assert (
        _scalar(
            app_db,
            "SELECT settings->'limits'->>'concurrency' FROM erik_tenant WHERE id = :t",
            t=team_id,
        )
        == "8"
    )


def test_new_invite_supersedes_pending_invite_for_same_email(
    tenant_fixes_client: tuple[TestClient, CaptureMailer], app_db: ModuleType
) -> None:
    client, mailer = tenant_fixes_client
    owner_email = _email()
    _register(client, owner_email)
    owner_tokens = _login(client, owner_email)
    team_id = _create_team(client, owner_tokens)
    team_headers = _headers(owner_tokens, team_id)
    invitee_email = _email()
    mailer.clear()

    first = client.post(
        "/api/v1/tenants/current/members",
        json={"email": f"  {invitee_email.upper()} ", "role": "viewer"},
        headers=team_headers,
    )
    assert first.status_code == 201, first.text
    old_token = _invite_token(mailer)
    mailer.clear()

    second = client.post(
        "/api/v1/tenants/current/members",
        json={"email": invitee_email, "role": "editor"},
        headers=team_headers,
    )
    assert second.status_code == 201, second.text
    new_token = _invite_token(mailer)
    assert new_token != old_token
    assert (
        _scalar(
            app_db,
            "SELECT count(*) FROM erik_tenant_invite WHERE tenant_id = :t AND accepted_at IS NULL",
            t=team_id,
        )
        == 1
    )
    assert (
        _scalar(
            app_db,
            "SELECT count(*) FROM erik_tenant_invite WHERE tenant_id = :t AND token_hash = :h",
            t=team_id,
            h=hash_token(new_token),
        )
        == 1
    )
    assert (
        _scalar(
            app_db,
            "SELECT count(*) FROM erik_tenant_invite WHERE tenant_id = :t AND token_hash = :h",
            t=team_id,
            h=hash_token(old_token),
        )
        == 0
    )

    _register(client, invitee_email)
    invitee_tokens = _login(client, invitee_email)
    stale = client.post(
        f"/api/v1/invites/{old_token}/accept", headers=_headers(invitee_tokens)
    )
    assert stale.status_code == 404
    assert stale.json()["code"] == "INVITE_NOT_FOUND"
    accepted = client.post(
        f"/api/v1/invites/{new_token}/accept", headers=_headers(invitee_tokens)
    )
    assert accepted.status_code == 200, accepted.text
    assert accepted.json() == {"tenant_id": team_id, "role": "editor"}


def test_invite_send_failure_compensates_and_retry_works(
    tenant_fixes_client: tuple[TestClient, CaptureMailer], app_db: ModuleType
) -> None:
    client, mailer = tenant_fixes_client
    owner_email = _email()
    _register(client, owner_email)
    owner_tokens = _login(client, owner_email)
    team_id = _create_team(client, owner_tokens)
    team_headers = _headers(owner_tokens, team_id)
    invitee_email = _email()
    mailer.clear()

    first = client.post(
        "/api/v1/tenants/current/members",
        json={"email": invitee_email, "role": "viewer"},
        headers=team_headers,
    )
    assert first.status_code == 201, first.text
    old_token = _invite_token(mailer)

    set_mailer(_FailingMailer())
    try:
        failed = client.post(
            "/api/v1/tenants/current/members",
            json={"email": invitee_email, "role": "editor"},
            headers=team_headers,
        )
    finally:
        set_mailer(mailer)
    assert failed.status_code == 502
    assert failed.json()["code"] == "EMAIL_SEND_FAILED"
    assert (
        _scalar(
            app_db,
            "SELECT count(*) FROM erik_tenant_invite WHERE tenant_id = :t AND accepted_at IS NULL",
            t=team_id,
        )
        == 0
    )

    mailer.clear()
    retried = client.post(
        "/api/v1/tenants/current/members",
        json={"email": invitee_email, "role": "editor"},
        headers=team_headers,
    )
    assert retried.status_code == 201, retried.text
    fresh_token = _invite_token(mailer)
    assert fresh_token != old_token

    _register(client, invitee_email)
    invitee_tokens = _login(client, invitee_email)
    stale = client.post(
        f"/api/v1/invites/{old_token}/accept", headers=_headers(invitee_tokens)
    )
    assert stale.status_code == 404
    accepted = client.post(
        f"/api/v1/invites/{fresh_token}/accept", headers=_headers(invitee_tokens)
    )
    assert accepted.status_code == 200, accepted.text
    assert accepted.json() == {"tenant_id": team_id, "role": "editor"}


def test_remove_member_cleans_pending_invites_for_email(
    tenant_fixes_client: tuple[TestClient, CaptureMailer], app_db: ModuleType
) -> None:
    client, mailer = tenant_fixes_client
    owner_email = _email()
    owner = _register(client, owner_email)
    owner_tokens = _login(client, owner_email)
    team_id = _create_team(client, owner_tokens)
    team_headers = _headers(owner_tokens, team_id)
    member_email = _email()

    invite = client.post(
        "/api/v1/tenants/current/members",
        json={"email": member_email, "role": "editor"},
        headers=team_headers,
    )
    assert invite.status_code == 201, invite.text
    raw = _invite_token(mailer)
    member = _register(client, member_email)
    member_tokens = _login(client, member_email)
    accepted = client.post(
        f"/api/v1/invites/{raw}/accept", headers=_headers(member_tokens)
    )
    assert accepted.status_code == 200, accepted.text

    # A pending invite for the member's email (mixed-case legacy row) exists
    # when the member is removed.
    pending_raw = "pending-invite-token-for-removed-member"
    with app_db.engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO erik_tenant_invite "
                "(tenant_id, email, role, token_hash, expires_at, created_by) "
                "VALUES (:t, :email, 'viewer', :h, now() + interval '7 days', :by)"
            ),
            {
                "t": team_id,
                "email": member_email.upper(),
                "h": hash_token(pending_raw),
                "by": owner["id"],
            },
        )

    removed = client.delete(
        f"/api/v1/tenants/current/members/{member['id']}", headers=team_headers
    )
    assert removed.status_code == 204, removed.text
    assert (
        _scalar(
            app_db,
            "SELECT count(*) FROM erik_tenant_invite WHERE tenant_id = :t "
            "AND lower(email) = :email AND accepted_at IS NULL",
            t=team_id,
            email=member_email,
        )
        == 0
    )

    fresh_tokens = _login(client, member_email)
    gone = client.post(
        f"/api/v1/invites/{pending_raw}/accept", headers=_headers(fresh_tokens)
    )
    assert gone.status_code == 404
    assert gone.json()["code"] == "INVITE_NOT_FOUND"
