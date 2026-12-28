# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Integration tests for tenants, invites, RBAC permission matrix and member lifecycle."""

import os
import re
import uuid
from collections.abc import Iterator
from datetime import datetime, timezone
from types import ModuleType
from typing import Any

import pytest
from fastapi.testclient import TestClient
from redis import Redis
from sqlalchemy import event, text

from app.core.config import get_settings
from app.core.mail import CaptureMailer, set_mailer
from app.core.security import hash_token
from app.main import create_app

REDIS_DB15 = "redis://127.0.0.1:6379/15"
TEST_EMAIL_DOMAIN = "@example.test"
PASSWORD = "CorrectHorse!1"
APP_BASE_URL = "https://drama.example.test"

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
    "APP_BASE_URL": APP_BASE_URL,
}


def _clear_redis_keys() -> None:
    client = Redis.from_url(REDIS_DB15, decode_responses=True)
    try:
        keys = list(client.scan_iter(match=f"rl:login:*{TEST_EMAIL_DOMAIN}*"))
        keys += list(client.scan_iter(match="rl:invite:*"))
        keys += list(client.scan_iter(match="rl:invite_accept:*"))
        keys += list(client.scan_iter(match="ent:*"))
        if keys:
            client.delete(*keys)
    finally:
        client.close()


@pytest.fixture()
def tenant_client(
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


def _rows(app_db: ModuleType, sql: str, **params: Any) -> list[Any]:
    with app_db.engine.connect() as conn:
        return list(conn.execute(text(sql), params).all())


def _create_team(
    client: TestClient,
    tokens: dict[str, Any],
    name: str = "Acme Studio",
    type_: str = "team",
) -> str:
    resp = client.post(
        "/api/v1/tenants", json={"name": name, "type": type_}, headers=_headers(tokens)
    )
    assert resp.status_code == 201, resp.text
    tid: str = resp.json()["id"]
    return tid


def _invite_token(mailer: CaptureMailer) -> str:
    invite_mails = [m for m in mailer.sent if "/invites/" in m.html]
    assert len(invite_mails) == 1, mailer.sent
    match = re.search(r"/invites/([A-Za-z0-9_\-]+)", invite_mails[0].html)
    assert match is not None, invite_mails[0].html
    return match.group(1)


def _invite_and_accept(
    client: TestClient,
    mailer: CaptureMailer,
    owner_tokens: dict[str, Any],
    team_id: str,
    email: str,
    role: str,
) -> tuple[str, dict[str, Any]]:
    resp = client.post(
        "/api/v1/tenants/current/members",
        json={"email": email, "role": role},
        headers=_headers(owner_tokens, team_id),
    )
    assert resp.status_code == 201, resp.text
    raw = _invite_token(mailer)
    user = _register(client, email)
    tokens = _login(client, email)
    accepted = client.post(f"/api/v1/invites/{raw}/accept", headers=_headers(tokens))
    assert accepted.status_code == 200, accepted.text
    mailer.clear()
    return str(user["id"]), tokens


def test_non_admin_cannot_manage_tenant_or_members(
    tenant_client: tuple[TestClient, CaptureMailer], app_db: ModuleType
) -> None:
    client, mailer = tenant_client
    owner_email = _email()
    owner = _register(client, owner_email)
    owner_tokens = _login(client, owner_email)
    team_id = _create_team(client, owner_tokens)
    editor_email = _email()
    _editor_id, editor_tokens = _invite_and_accept(
        client, mailer, owner_tokens, team_id, editor_email, "editor"
    )
    audited_actions = (
        "'tenant.update', 'tenant.invite.create', "
        "'tenant.member.role_update', 'tenant.member.remove'"
    )
    audit_before = _scalar(
        app_db,
        f"SELECT count(*) FROM erik_audit_log WHERE tenant_id = :t "
        f"AND action IN ({audited_actions})",
        t=team_id,
    )

    assert client.get(
        "/api/v1/tenants/current", headers=_headers(editor_tokens, team_id)
    ).status_code == 200
    members = client.get(
        "/api/v1/tenants/current/members", headers=_headers(editor_tokens, team_id)
    )
    assert members.status_code == 200
    assert {m["role"] for m in members.json()} == {"owner", "editor"}

    role_change = client.patch(
        f"/api/v1/tenants/current/members/{owner['id']}",
        json={"role": "viewer"},
        headers=_headers(editor_tokens, team_id),
    )
    assert role_change.status_code == 403
    assert role_change.json()["code"] == "FORBIDDEN"
    invite = client.post(
        "/api/v1/tenants/current/members",
        json={"email": _email(), "role": "viewer"},
        headers=_headers(editor_tokens, team_id),
    )
    assert invite.status_code == 403
    assert invite.json()["code"] == "FORBIDDEN"
    remove = client.delete(
        f"/api/v1/tenants/current/members/{owner['id']}",
        headers=_headers(editor_tokens, team_id),
    )
    assert remove.status_code == 403
    rename = client.patch(
        "/api/v1/tenants/current",
        json={"name": "Hijacked"},
        headers=_headers(editor_tokens, team_id),
    )
    assert rename.status_code == 403

    assert _scalar(app_db, "SELECT name FROM erik_tenant WHERE id = :t", t=team_id) == "Acme Studio"
    assert (
        _scalar(
            app_db,
            "SELECT role FROM erik_tenant_member WHERE tenant_id = :t AND user_id = :u",
            t=team_id,
            u=owner["id"],
        )
        == "owner"
    )
    assert (
        _scalar(
            app_db,
            "SELECT count(*) FROM erik_audit_log WHERE tenant_id = :t "
            f"AND action IN ({audited_actions})",
            t=team_id,
        )
        == audit_before
    )


def test_self_escalation_and_owner_protection(
    tenant_client: tuple[TestClient, CaptureMailer], app_db: ModuleType
) -> None:
    client, mailer = tenant_client
    owner_email = _email()
    owner = _register(client, owner_email)
    owner_tokens = _login(client, owner_email)
    team_id = _create_team(client, owner_tokens)
    admin_email = _email()
    admin_id, admin_tokens = _invite_and_accept(
        client, mailer, owner_tokens, team_id, admin_email, "admin"
    )

    escalate = client.patch(
        f"/api/v1/tenants/current/members/{admin_id}",
        json={"role": "owner"},
        headers=_headers(admin_tokens, team_id),
    )
    assert escalate.status_code == 403
    assert escalate.json()["code"] == "FORBIDDEN"
    demote_owner = client.patch(
        f"/api/v1/tenants/current/members/{owner['id']}",
        json={"role": "viewer"},
        headers=_headers(admin_tokens, team_id),
    )
    assert demote_owner.status_code == 403
    assert demote_owner.json()["code"] == "FORBIDDEN"
    assert (
        _scalar(
            app_db,
            "SELECT role FROM erik_tenant_member WHERE tenant_id = :t AND user_id = :u",
            t=team_id,
            u=admin_id,
        )
        == "admin"
    )
    assert _scalar(app_db, "SELECT auth_version FROM erik_app_user WHERE id = :u", u=admin_id) == 1
    assert (
        _scalar(
            app_db,
            "SELECT count(*) FROM erik_audit_log WHERE tenant_id = :t "
            "AND action = 'tenant.member.role_update'",
            t=team_id,
        )
        == 0
    )

    # An owner can promote a second owner; the new owner's old token is revoked.
    promote = client.patch(
        f"/api/v1/tenants/current/members/{admin_id}",
        json={"role": "owner"},
        headers=_headers(owner_tokens, team_id),
    )
    assert promote.status_code == 200, promote.text
    assert promote.json()["role"] == "owner"
    assert client.get("/api/v1/me", headers=_headers(admin_tokens)).status_code == 401
    admin_tokens = _login(client, admin_email)
    demote = client.patch(
        f"/api/v1/tenants/current/members/{owner['id']}",
        json={"role": "admin"},
        headers=_headers(admin_tokens, team_id),
    )
    assert demote.status_code == 200, demote.text
    assert demote.json()["role"] == "admin"


def test_last_owner_cannot_be_removed_or_demoted(
    tenant_client: tuple[TestClient, CaptureMailer], app_db: ModuleType
) -> None:
    client, _mailer = tenant_client
    email = _email()
    user = _register(client, email)
    tokens = _login(client, email)
    team_id = _create_team(client, tokens)
    headers = _headers(tokens, team_id)

    remove = client.delete(f"/api/v1/tenants/current/members/{user['id']}", headers=headers)
    assert remove.status_code == 409
    assert remove.json()["code"] == "LAST_OWNER"
    demote = client.patch(
        f"/api/v1/tenants/current/members/{user['id']}",
        json={"role": "admin"},
        headers=headers,
    )
    assert demote.status_code == 409
    assert demote.json()["code"] == "LAST_OWNER"

    assert (
        _scalar(
            app_db,
            "SELECT role FROM erik_tenant_member WHERE tenant_id = :t AND user_id = :u",
            t=team_id,
            u=user["id"],
        )
        == "owner"
    )
    assert (
        _scalar(app_db, "SELECT count(*) FROM erik_tenant_member WHERE tenant_id = :t", t=team_id)
        == 1
    )
    assert (
        _scalar(app_db, "SELECT auth_version FROM erik_app_user WHERE id = :u", u=user["id"])
        == 1
    )
    assert (
        _scalar(
            app_db,
            "SELECT count(*) FROM erik_audit_log WHERE tenant_id = :t AND action IN "
            "('tenant.member.remove', 'tenant.member.role_update')",
            t=team_id,
        )
        == 0
    )
    assert client.get("/api/v1/tenants/current", headers=headers).status_code == 200


def test_demote_and_remove_revoke_target_access_token(
    tenant_client: tuple[TestClient, CaptureMailer], app_db: ModuleType
) -> None:
    client, mailer = tenant_client
    owner_email = _email()
    _register(client, owner_email)
    owner_tokens = _login(client, owner_email)
    team_id = _create_team(client, owner_tokens)
    target_email = _email()
    target_id, target_tokens = _invite_and_accept(
        client, mailer, owner_tokens, team_id, target_email, "editor"
    )
    team_headers = _headers(owner_tokens, team_id)

    demoted = client.patch(
        f"/api/v1/tenants/current/members/{target_id}",
        json={"role": "viewer"},
        headers=team_headers,
    )
    assert demoted.status_code == 200, demoted.text
    assert demoted.json()["role"] == "viewer"
    assert _scalar(app_db, "SELECT auth_version FROM erik_app_user WHERE id = :u", u=target_id) == 2
    assert client.get("/api/v1/me", headers=_headers(target_tokens)).status_code == 401
    refresh = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": target_tokens["refresh_token"]}
    )
    assert refresh.status_code == 401
    assert (
        _scalar(
            app_db,
            "SELECT count(*) FROM erik_user_session WHERE user_id = :u AND revoked_at IS NULL",
            u=target_id,
        )
        == 0
    )
    fresh = _login(client, target_email)
    assert client.get("/api/v1/me", headers=_headers(fresh)).status_code == 200
    current = client.get("/api/v1/tenants/current", headers=_headers(fresh, team_id))
    assert current.status_code == 200
    assert current.json()["name"] == "Acme Studio"

    removed = client.delete(
        f"/api/v1/tenants/current/members/{target_id}", headers=team_headers
    )
    assert removed.status_code == 204
    assert client.get("/api/v1/me", headers=_headers(fresh)).status_code == 401
    assert _scalar(app_db, "SELECT auth_version FROM erik_app_user WHERE id = :u", u=target_id) == 3
    assert (
        _scalar(
            app_db,
            "SELECT count(*) FROM erik_tenant_member WHERE tenant_id = :t AND user_id = :u",
            t=team_id,
            u=target_id,
        )
        == 0
    )

    audits = _rows(
        app_db,
        "SELECT action, target_id, meta FROM erik_audit_log WHERE tenant_id = :t AND action IN "
        "('tenant.member.role_update', 'tenant.member.remove') ORDER BY id",
        t=team_id,
    )
    assert [a.action for a in audits] == ["tenant.member.role_update", "tenant.member.remove"]
    assert all(str(a.target_id) == target_id for a in audits)
    assert audits[0].meta["old_role"] == "editor" and audits[0].meta["new_role"] == "viewer"
    for audit_row in audits:
        assert target_email not in str(audit_row.meta)
        assert PASSWORD not in str(audit_row.meta)

    again = _login(client, target_email)
    gone = client.get("/api/v1/tenants/current", headers=_headers(again, team_id))
    assert gone.status_code == 404


def test_invite_stores_hash_only_and_accept_creates_member(
    tenant_client: tuple[TestClient, CaptureMailer], app_db: ModuleType
) -> None:
    client, mailer = tenant_client
    owner_email = _email()
    owner = _register(client, owner_email)
    owner_tokens = _login(client, owner_email)
    team_id = _create_team(client, owner_tokens, name="Studio <script>")
    mailer.clear()
    invitee_email = _email()

    created = client.post(
        "/api/v1/tenants/current/members",
        json={"email": f"  {invitee_email.upper()} ", "role": "editor"},
        headers=_headers(owner_tokens, team_id),
    )
    assert created.status_code == 201, created.text
    invite = created.json()
    assert invite["email"] == invitee_email
    assert invite["role"] == "editor"
    assert invite["expires_at"]

    invite_mails = [m for m in mailer.sent if "/invites/" in m.html]
    assert len(invite_mails) == 1
    msg = invite_mails[0]
    assert msg.to == invitee_email
    assert "invite" in msg.subject.lower()
    assert "Studio &lt;script&gt;" in msg.html
    assert "<script>" not in msg.html
    raw = _invite_token(mailer)
    assert f"{APP_BASE_URL}/invites/{raw}" in msg.html
    assert raw not in str(created.json())

    stored = _rows(app_db, "SELECT * FROM erik_tenant_invite WHERE id = :id", id=invite["id"])
    assert len(stored) == 1
    row = stored[0]
    assert row.email == invitee_email and row.role == "editor"
    assert row.token_hash == hash_token(raw)
    assert row.accepted_at is None
    assert str(row.created_by) == owner["id"]
    assert row.expires_at > datetime.now(timezone.utc)
    for value in row:
        assert value != raw
        if isinstance(value, str):
            assert raw not in value
    assert (
        _scalar(app_db, "SELECT count(*) FROM erik_tenant_invite WHERE token_hash = :raw", raw=raw)
        == 0
    )

    create_audit = _rows(
        app_db,
        "SELECT target_id, meta FROM erik_audit_log WHERE tenant_id = :t "
        "AND action = 'tenant.invite.create'",
        t=team_id,
    )
    assert len(create_audit) == 1
    assert str(create_audit[0].target_id) == invite["id"]
    assert create_audit[0].meta["role"] == "editor"
    assert raw not in str(create_audit[0].meta)
    assert invitee_email not in str(create_audit[0].meta)

    bad_role = client.post(
        "/api/v1/tenants/current/members",
        json={"email": _email(), "role": "owner"},
        headers=_headers(owner_tokens, team_id),
    )
    assert bad_role.status_code == 422

    invitee = _register(client, invitee_email)
    invitee_tokens = _login(client, invitee_email)
    accepted = client.post(f"/api/v1/invites/{raw}/accept", headers=_headers(invitee_tokens))
    assert accepted.status_code == 200, accepted.text
    assert accepted.json() == {"tenant_id": team_id, "role": "editor"}
    members = _rows(
        app_db,
        "SELECT role FROM erik_tenant_member WHERE tenant_id = :t AND user_id = :u",
        t=team_id,
        u=invitee["id"],
    )
    assert len(members) == 1 and members[0].role == "editor"
    accept_audit = _rows(
        app_db,
        "SELECT actor_id, target_id, meta FROM erik_audit_log WHERE tenant_id = :t "
        "AND action = 'tenant.invite.accept'",
        t=team_id,
    )
    assert len(accept_audit) == 1
    assert str(accept_audit[0].actor_id) == invitee["id"]
    assert str(accept_audit[0].target_id) == invite["id"]
    assert raw not in str(accept_audit[0].meta)
    assert invitee_email not in str(accept_audit[0].meta)

    reuse = client.post(f"/api/v1/invites/{raw}/accept", headers=_headers(invitee_tokens))
    assert reuse.status_code == 409
    assert reuse.json()["code"] == "INVITE_ALREADY_ACCEPTED"
    already = client.post(
        "/api/v1/tenants/current/members",
        json={"email": invitee_email, "role": "viewer"},
        headers=_headers(owner_tokens, team_id),
    )
    assert already.status_code == 409
    assert already.json()["code"] == "ALREADY_MEMBER"

    current = client.get("/api/v1/tenants/current", headers=_headers(invitee_tokens, team_id))
    assert current.status_code == 200
    assert current.json()["id"] == team_id


def test_invite_accept_rejects_wrong_email_expired_and_invalid(
    tenant_client: tuple[TestClient, CaptureMailer], app_db: ModuleType
) -> None:
    client, mailer = tenant_client
    owner_email = _email()
    _register(client, owner_email)
    owner_tokens = _login(client, owner_email)
    team_id = _create_team(client, owner_tokens)
    invitee_email = _email()
    other_email = _email()
    resp = client.post(
        "/api/v1/tenants/current/members",
        json={"email": invitee_email, "role": "viewer"},
        headers=_headers(owner_tokens, team_id),
    )
    assert resp.status_code == 201
    raw = _invite_token(mailer)
    invite_id = resp.json()["id"]

    assert client.post(f"/api/v1/invites/{raw}/accept").status_code == 401

    _register(client, other_email)
    other_tokens = _login(client, other_email)
    mismatch = client.post(f"/api/v1/invites/{raw}/accept", headers=_headers(other_tokens))
    assert mismatch.status_code == 403
    assert mismatch.json()["code"] == "INVITE_EMAIL_MISMATCH"

    with app_db.engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE erik_tenant_invite SET expires_at = now() - interval '1 minute' "
                "WHERE id = :id"
            ),
            {"id": invite_id},
        )
    _register(client, invitee_email)
    invitee_tokens = _login(client, invitee_email)
    expired = client.post(f"/api/v1/invites/{raw}/accept", headers=_headers(invitee_tokens))
    assert expired.status_code == 400
    assert expired.json()["code"] == "INVITE_EXPIRED"

    missing = client.post(
        "/api/v1/invites/not-a-real-token/accept", headers=_headers(invitee_tokens)
    )
    assert missing.status_code == 404
    assert missing.json()["code"] == "INVITE_NOT_FOUND"

    assert (
        _scalar(
            app_db,
            "SELECT count(*) FROM erik_tenant_member WHERE tenant_id = :t AND user_id IN "
            "(SELECT id FROM erik_app_user WHERE email IN (:e1, :e2))",
            t=team_id,
            e1=invitee_email,
            e2=other_email,
        )
        == 0
    )
    assert (
        _scalar(app_db, "SELECT accepted_at FROM erik_tenant_invite WHERE id = :id", id=invite_id)
        is None
    )


def test_invite_accept_lookup_works_under_rls_role(
    tenant_client: tuple[TestClient, CaptureMailer], app_db: ModuleType
) -> None:
    client, mailer = tenant_client
    owner_email = _email()
    _register(client, owner_email)
    owner_tokens = _login(client, owner_email)
    team_id = _create_team(client, owner_tokens)
    invitee_email = _email()
    resp = client.post(
        "/api/v1/tenants/current/members",
        json={"email": invitee_email, "role": "editor"},
        headers=_headers(owner_tokens, team_id),
    )
    assert resp.status_code == 201, resp.text
    invite_id = resp.json()["id"]
    raw = _invite_token(mailer)
    invitee = _register(client, invitee_email)
    invitee_tokens = _login(client, invitee_email)
    token_hash = hash_token(raw)

    # Under app_rls without a tenant GUC, direct tenant_invite access sees nothing;
    # the SECURITY DEFINER function returns the row and is executable by app_rls.
    with app_db.engine.begin() as conn:
        conn.execute(text("SET LOCAL ROLE app_rls"))
        direct = conn.execute(
            text("SELECT count(*) FROM erik_tenant_invite WHERE token_hash = :h"),
            {"h": token_hash},
        ).scalar_one()
        found = conn.execute(
            text("SELECT id, tenant_id FROM lookup_invite_by_hash(:h)"),
            {"h": token_hash},
        ).one_or_none()
    assert direct == 0
    assert found is not None
    assert str(found.id) == invite_id and str(found.tenant_id) == team_id

    # Force every transaction on the app connection to run as app_rls (the runtime
    # role), so any privileged direct read of tenant_invite would return 0 rows.
    def _force_app_rls(conn: Any) -> None:
        conn.exec_driver_sql("SET LOCAL ROLE app_rls")

    event.listen(app_db.engine, "begin", _force_app_rls)
    try:
        accepted = client.post(
            f"/api/v1/invites/{raw}/accept", headers=_headers(invitee_tokens)
        )
    finally:
        event.remove(app_db.engine, "begin", _force_app_rls)
    assert accepted.status_code == 200, accepted.text
    assert accepted.json() == {"tenant_id": team_id, "role": "editor"}
    assert (
        _scalar(
            app_db,
            "SELECT role FROM erik_tenant_member WHERE tenant_id = :t AND user_id = :u",
            t=team_id,
            u=invitee["id"],
        )
        == "editor"
    )


def test_non_member_tenant_header_returns_404(
    tenant_client: tuple[TestClient, CaptureMailer], app_db: ModuleType
) -> None:
    client, _mailer = tenant_client
    owner_email = _email()
    _register(client, owner_email)
    owner_tokens = _login(client, owner_email)
    team_id = _create_team(client, owner_tokens)
    other_email = _email()
    _register(client, other_email)
    other_tokens = _login(client, other_email)
    headers = _headers(other_tokens, team_id)
    fake_user = str(uuid.uuid4())

    assert client.get("/api/v1/tenants/current", headers=headers).status_code == 404
    assert client.get("/api/v1/tenants/current/members", headers=headers).status_code == 404
    assert (
        client.patch(
            "/api/v1/tenants/current", json={"name": "X"}, headers=headers
        ).status_code
        == 404
    )
    assert (
        client.patch(
            f"/api/v1/tenants/current/members/{fake_user}",
            json={"role": "viewer"},
            headers=headers,
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/v1/tenants/current/members",
            json={"email": _email(), "role": "viewer"},
            headers=headers,
        ).status_code
        == 404
    )
    for bad in ("not-a-uuid", str(uuid.uuid4())):
        resp = client.get("/api/v1/tenants/current", headers=_headers(other_tokens, bad))
        assert resp.status_code == 404
        assert resp.json()["code"] == "NOT_FOUND"

    own = client.get("/api/v1/tenants/current", headers=_headers(other_tokens))
    assert own.status_code == 200
    assert own.json()["plan_code"] == "personal_free"


def test_tenant_lifecycle_entitlements_and_plan_list(
    tenant_client: tuple[TestClient, CaptureMailer], app_db: ModuleType
) -> None:
    client, _mailer = tenant_client
    plans = client.get("/api/v1/plans")
    assert plans.status_code == 200
    by_code = {p["code"]: p for p in plans.json()}
    assert {"personal_free", "personal_pro", "team_studio", "enterprise"} <= set(by_code)
    team_plan = by_code["team_studio"]
    assert team_plan["features"]["studio_mode"] is True
    assert team_plan["features"]["batch_rerun"] is True
    assert team_plan["features"]["quick_mode"] is False
    assert team_plan["limits"] == {
        "seats": 10,
        "concurrency": 4,
        "storage_gb": 200,
        "max_upload_mb": 200,
        "max_shots_per_episode": 80,
        "max_script_chars": 30000,
        "max_queued_tasks": 20,
        "daily_credit_cap": 3000,
        "api_rpm": 0,
    }
    enterprise = by_code["enterprise"]
    assert enterprise["features"]["export_audit"] is True
    assert enterprise["features"]["api"] is True
    assert enterprise["features"]["sso"] is True
    assert enterprise["limits"]["seats"] == -1
    assert enterprise["limits"]["api_rpm"] == 600
    assert by_code["personal_free"]["features"]["quick_mode"] is True
    assert by_code["personal_free"]["limits"]["seats"] == 1
    assert by_code["personal_free"]["limits"]["max_upload_mb"] == 200

    email = _email()
    owner = _register(client, email, display_name="Owner <b>")
    tokens = _login(client, email)
    assert (
        client.post(
            "/api/v1/tenants",
            json={"name": "Nope", "type": "personal"},
            headers=_headers(tokens),
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/tenants", json={"name": "   "}, headers=_headers(tokens)
        ).status_code
        == 422
    )
    assert client.post("/api/v1/tenants", json={"name": "Anon"}).status_code == 401

    created = client.post("/api/v1/tenants", json={"name": "Acme Studio"}, headers=_headers(tokens))
    assert created.status_code == 201, created.text
    team = created.json()
    team_id = team["id"]
    assert team["name"] == "Acme Studio" and team["type"] == "team"
    assert team["plan_code"] == "team_studio" and team["status"] == "active"
    assert team["features"]["studio_mode"] is True
    assert team["limits"]["seats"] == 10
    assert team["flow"] == {
        "checkpoints": ["keyframe_review", "final_review"],
        "approval_levels": 1,
        "auto_advance": False,
        "auto_pass_on_review_timeout": False,
    }
    assert team["settings"] == {
        "moderation": {"level": "standard", "manual_review": True, "review_sla_hours": 24},
        "ui": {"hide_state_machine": False, "hide_versions": False, "wizard": False},
    }
    assert team["created_at"]

    assert (
        _scalar(
            app_db,
            "SELECT count(*) FROM erik_tenant_member "
            "WHERE tenant_id = :t AND user_id = :u AND role = 'owner'",
            t=team_id,
            u=owner["id"],
        )
        == 1
    )
    assert (
        _scalar(app_db, "SELECT count(*) FROM erik_billing_account WHERE tenant_id = :t", t=team_id)
        == 1
    )
    create_audits = _rows(
        app_db,
        "SELECT actor_id, target_id, meta FROM erik_audit_log WHERE tenant_id = :t "
        "AND action = 'tenant.create'",
        t=team_id,
    )
    assert len(create_audits) == 1
    assert str(create_audits[0].actor_id) == owner["id"]
    assert str(create_audits[0].target_id) == team_id
    assert create_audits[0].meta == {"type": "team", "plan_code": "team_studio"}

    ent = client.post(
        "/api/v1/tenants", json={"name": "Ent Co", "type": "enterprise"}, headers=_headers(tokens)
    )
    assert ent.status_code == 201
    assert ent.json()["plan_code"] == "enterprise"
    assert ent.json()["flow"]["checkpoints"] == [
        "script_confirm",
        "storyboard_confirm",
        "keyframe_review",
        "video_review",
        "final_review",
    ]

    personal = client.get("/api/v1/tenants/current", headers=_headers(tokens))
    assert personal.status_code == 200
    assert personal.json()["plan_code"] == "personal_free"
    assert personal.json()["flow"]["auto_advance"] is True
    current = client.get("/api/v1/tenants/current", headers=_headers(tokens, team_id))
    assert current.status_code == 200
    assert current.json()["name"] == "Acme Studio"
    members = client.get("/api/v1/tenants/current/members", headers=_headers(tokens, team_id))
    assert members.status_code == 200
    assert len(members.json()) == 1
    member = members.json()[0]
    assert member["user_id"] == owner["id"]
    assert member["email"] == email
    assert member["display_name"] == "Owner <b>"
    assert member["role"] == "owner"
    assert member["joined_at"]

    team_headers = _headers(tokens, team_id)
    renamed = client.patch(
        "/api/v1/tenants/current", json={"name": "Acme Renamed"}, headers=team_headers
    )
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "Acme Renamed"
    updated = client.patch(
        "/api/v1/tenants/current",
        json={
            "settings": {
                "features": {"quick_mode": True},
                "limits": {"seats": 20},
                "flow": {"auto_advance": True},
                "moderation": {"level": "strict"},
                "ui": {"wizard": True},
            }
        },
        headers=team_headers,
    )
    assert updated.status_code == 200, updated.text
    body = updated.json()
    assert body["features"]["quick_mode"] is True
    assert body["features"]["studio_mode"] is True
    assert body["limits"]["seats"] == 20
    assert body["limits"]["concurrency"] == 4
    assert body["flow"]["auto_advance"] is True
    assert body["flow"]["checkpoints"] == ["keyframe_review", "final_review"]
    assert body["settings"]["moderation"]["level"] == "strict"
    assert body["settings"]["ui"]["wizard"] is True
    assert (
        client.get("/api/v1/tenants/current", headers=team_headers).json()["limits"]["seats"] == 20
    )

    for bad_payload in (
        {"settings": {"features": {"not_a_feature": True}}},
        {"settings": {"limits": {"seats": "ten"}}},
        {"settings": {"unknown_section": {}}},
        {"settings": {"flow": {"approval_levels": 9}}},
        {},
        {"settings": None},
    ):
        bad = client.patch("/api/v1/tenants/current", json=bad_payload, headers=team_headers)
        assert bad.status_code == 422, (bad_payload, bad.text)
        assert bad.json()["code"] == "VALIDATION_ERROR"
    assert (
        _scalar(
            app_db,
            "SELECT (settings->'limits'->>'seats') FROM erik_tenant WHERE id = :t",
            t=team_id,
        )
        == "20"
    )
    update_audits = _rows(
        app_db,
        "SELECT meta FROM erik_audit_log "
        "WHERE tenant_id = :t AND action = 'tenant.update' ORDER BY id",
        t=team_id,
    )
    assert len(update_audits) == 2
    assert update_audits[0].meta == {"fields": ["name"]}
    assert update_audits[1].meta == {"fields": ["settings"]}
    for audit_row in update_audits:
        assert email not in str(audit_row.meta)
        assert PASSWORD not in str(audit_row.meta)

    # Settings patches merge field-by-field: an empty patch preserves overrides.
    preserved = client.patch(
        "/api/v1/tenants/current", json={"settings": {}}, headers=team_headers
    )
    assert preserved.status_code == 200
    assert preserved.json()["limits"]["seats"] == 20
    assert preserved.json()["features"]["quick_mode"] is True
    assert preserved.json()["flow"]["auto_advance"] is True


def test_invite_create_and_accept_are_rate_limited(
    tenant_client: tuple[TestClient, CaptureMailer],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.modules.v1.tenant import service as tenant_service

    client, _mailer = tenant_client
    owner_email = _email()
    _register(client, owner_email)
    tokens = _login(client, owner_email)
    team_id = _create_team(client, tokens)
    headers = _headers(tokens, team_id)
    monkeypatch.setattr(tenant_service, "INVITE_RATE_LIMIT", 1)

    created = client.post(
        "/api/v1/tenants/current/members",
        json={"email": _email(), "role": "viewer"},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    blocked_create = client.post(
        "/api/v1/tenants/current/members",
        json={"email": _email(), "role": "viewer"},
        headers=headers,
    )
    assert blocked_create.status_code == 429
    assert blocked_create.json()["code"] == "RATE_LIMITED"
    assert int(blocked_create.headers["retry-after"]) >= 1

    bad_accept = client.post(
        "/api/v1/invites/not-a-real-token/accept", headers=_headers(tokens)
    )
    assert bad_accept.status_code == 404
    blocked_accept = client.post(
        "/api/v1/invites/not-a-real-token/accept", headers=_headers(tokens)
    )
    assert blocked_accept.status_code == 429
    assert blocked_accept.json()["code"] == "RATE_LIMITED"
    assert int(blocked_accept.headers["retry-after"]) >= 1
