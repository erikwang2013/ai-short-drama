# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Integration tests: transactional audit writer, audit meta hygiene, soft delete."""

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
    from app.main import create_app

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


def _create_tenants(app_db: ModuleType, *tenant_ids: uuid.UUID) -> None:
    with app_db.engine.begin() as conn:
        for tid in tenant_ids:
            conn.execute(
                text(
                    "INSERT INTO erik_tenant (id, name, type, plan_code) "
                    "VALUES (:id, :name, 'personal', 'personal_free')"
                ),
                {"id": tid, "name": f"audit-test-{tid.hex}"},
            )


def _drop_tenants(app_db: ModuleType, *tenant_ids: uuid.UUID) -> None:
    with app_db.engine.begin() as conn:
        for tid in tenant_ids:
            conn.execute(text("DELETE FROM erik_tenant WHERE id = :id"), {"id": tid})


def _count(app_db: ModuleType, sql: str, **params: Any) -> int:
    with app_db.engine.connect() as conn:
        value: int = conn.execute(text(sql), params).scalar_one()
        return value


def _rows(app_db: ModuleType, sql: str, **params: Any) -> list[Any]:
    with app_db.engine.connect() as conn:
        return list(conn.execute(text(sql), params).all())


def test_audit_same_transaction_rolls_back(app_db: ModuleType) -> None:
    from app.core.audit import audit
    from app.modules.v1.project.models import Project

    tenant_id = uuid.uuid4()
    project_id = uuid.uuid4()
    meta = {"project_id": str(project_id), "status": "active"}
    _create_tenants(app_db, tenant_id)
    try:
        with pytest.raises(RuntimeError, match="rollback"):
            with app_db.with_tenant(tenant_id) as session:
                session.add(Project(id=project_id, tenant_id=tenant_id, name="Rolled back"))
                session.flush()
                audit(
                    session,
                    tenant_id=tenant_id,
                    actor_id=None,
                    action="project.create",
                    target_type="project",
                    target_id=project_id,
                    meta=meta,
                )
                raise RuntimeError("rollback")

        assert (
            _count(app_db, "SELECT count(*) FROM erik_project WHERE id = :id", id=project_id) == 0
        )
        assert (
            _count(
                app_db,
                "SELECT count(*) FROM erik_audit_log WHERE target_id = :id",
                id=project_id,
            )
            == 0
        )

        with app_db.with_tenant(tenant_id) as session:
            session.add(Project(id=project_id, tenant_id=tenant_id, name="Committed"))
            session.flush()
            audit(
                session,
                tenant_id=tenant_id,
                actor_id=None,
                action="project.create",
                target_type="project",
                target_id=project_id,
                meta=meta,
            )

        assert (
            _count(app_db, "SELECT count(*) FROM erik_project WHERE id = :id", id=project_id) == 1
        )
        assert (
            _count(
                app_db,
                "SELECT count(*) FROM erik_audit_log WHERE target_id = :id",
                id=project_id,
            )
            == 1
        )
    finally:
        _drop_tenants(app_db, tenant_id)


def test_soft_delete_filters_by_default(app_db: ModuleType) -> None:
    from datetime import datetime, timezone

    from app.core.errors import AppError
    from app.core.soft_delete import get_alive_or_404
    from app.modules.v1.project.models import Project

    t1, t2 = uuid.uuid4(), uuid.uuid4()
    dead_id, alive1_id, alive2_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    _create_tenants(app_db, t1, t2)
    try:
        with app_db.with_tenant(t1) as session:
            session.add_all(
                [
                    Project(id=dead_id, tenant_id=t1, name="Deleted"),
                    Project(id=alive1_id, tenant_id=t1, name="Alive one"),
                ]
            )
            session.flush()
            dead = session.get(Project, dead_id)
            assert dead is not None
            dead.deleted_at = datetime.now(timezone.utc)
        with app_db.with_tenant(t2) as session:
            session.add(Project(id=alive2_id, tenant_id=t2, name="Alive two"))

        with app_db.with_tenant(t1) as session:
            ids = {row.id for row in session.scalars(Project.alive()).all()}
            assert ids == {alive1_id}
            assert session.get(Project, dead_id) is not None

            assert get_alive_or_404(session, Project, alive1_id, t1).id == alive1_id
            with pytest.raises(AppError) as deleted_exc:
                get_alive_or_404(session, Project, dead_id, t1)
            assert deleted_exc.value.code == "NOT_FOUND"
            assert deleted_exc.value.status_code == 404
            with pytest.raises(AppError) as cross_exc:
                get_alive_or_404(session, Project, alive2_id, t1)
            assert cross_exc.value.code == "NOT_FOUND"
            assert cross_exc.value.status_code == 404

        # Owner session bypasses RLS, so this proves the explicit tenant_id filter.
        with app_db.SessionLocal() as session:
            with pytest.raises(AppError) as wrong_tenant:
                get_alive_or_404(session, Project, alive2_id, t1)
            assert wrong_tenant.value.status_code == 404
            assert get_alive_or_404(session, Project, alive2_id, t2).id == alive2_id
    finally:
        _drop_tenants(app_db, t1, t2)


def test_audit_meta_no_signed_url() -> None:
    from app.core.audit import assert_payload_clean

    for clean in (
        {},
        {"project_id": str(uuid.uuid4()), "status": "archived"},
        {"user_id": str(uuid.uuid4()), "old_role": "editor", "new_role": "viewer"},
        {"token": ""},
    ):
        assert_payload_clean(clean)

    for dirty in (
        {"cover_url": "/media/teams/abc/cover.png?e=1700000000&s=deadbeef"},
        {"url": "https://cdn.example.test/object.png?X-Amz-Signature=abc"},
        {"url": "https://example.test/path?foo=bar"},
        {"token": "abc123"},
        {"password": "hunter2"},
        {"secret": "top-secret"},
        {"access_token": "short-lived"},
        {"refresh_token": "rotating"},
        {"accessToken": "short-lived"},
        {"refreshToken": "rotating"},
        {"sessionToken": "session-value"},
        {"apiKey": "key-value"},
        {"authorization": "Basic abc"},
        {"password_hash": "argon2-hash"},
        {"passwordHash": "argon2-hash"},
        {"url": "/files/abc?token=secret"},
        {"nested": {"href": "/export?e=1&s=2"}},
        {"header": "Bearer abcdef123456"},
        {"jwt": "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.c2lnbmF0dXJl"},
        {"nested": {"items": ["/media/x.png?e=1&s=2"]}},
        {"nested": [{"header": "Bearer xyz"}]},
        {"email": "someone@example.test"},
    ):
        with pytest.raises(ValueError):
            assert_payload_clean(dirty)


def _register_and_login(client: TestClient) -> tuple[str, str, dict[str, Any]]:
    email = f"user-{uuid.uuid4().hex}{TEST_EMAIL_DOMAIN}"
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": PASSWORD, "display_name": "Test User"},
    )
    assert reg.status_code == 201, reg.text
    tokens = client.post(
        "/api/v1/auth/login", json={"email": email, "password": PASSWORD}
    )
    assert tokens.status_code == 200, tokens.text
    body: dict[str, Any] = tokens.json()
    return str(reg.json()["id"]), email, body


def _login(client: TestClient, email: str) -> dict[str, Any]:
    resp = client.post(
        "/api/v1/auth/login", json={"email": email, "password": PASSWORD}
    )
    assert resp.status_code == 200, resp.text
    body: dict[str, Any] = resp.json()
    return body


def test_session_revocation_writes_transactional_audit(
    auth_client: TestClient, app_db: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.audit import assert_payload_clean
    from app.core.security import decode_token
    from app.modules.v1.auth import service

    user_id, email, first = _register_and_login(auth_client)
    first_headers = {"Authorization": f"Bearer {first['access_token']}"}
    second = _login(auth_client, email)
    first_sid = str(decode_token(first["refresh_token"], "refresh").sid)

    revoked = auth_client.delete(
        f"/api/v1/auth/sessions/{first_sid}", headers=first_headers
    )
    assert revoked.status_code == 204, revoked.text
    rows = _rows(
        app_db,
        "SELECT action, target_type, target_id, meta FROM erik_audit_log "
        "WHERE tenant_id = ("
        "SELECT tm.tenant_id FROM erik_tenant_member tm WHERE tm.user_id = :uid"
        ") AND actor_id = :uid AND action = 'auth.session_revoke'",
        uid=user_id,
    )
    assert len(rows) == 1
    assert rows[0].target_type == "user_session"
    assert str(rows[0].target_id) == first_sid
    assert_payload_clean(rows[0].meta)

    all_revoked = auth_client.delete("/api/v1/auth/sessions", headers=first_headers)
    assert all_revoked.status_code == 204, all_revoked.text
    rows = _rows(
        app_db,
        "SELECT action, target_type, target_id, meta FROM erik_audit_log "
        "WHERE actor_id = :uid AND action = 'auth.sessions_revoke_all'",
        uid=user_id,
    )
    assert len(rows) == 1
    assert rows[0].target_type == "user"
    assert str(rows[0].target_id) == user_id
    assert_payload_clean(rows[0].meta)

    meta_rows = _rows(
        app_db, "SELECT meta FROM erik_audit_log WHERE actor_id = :uid", uid=user_id
    )
    assert len(meta_rows) >= 3
    for row in meta_rows:
        assert_payload_clean(row.meta)

    # Audit failure rolls back the revocation in the same transaction.
    third = _login(auth_client, email)
    third_headers = {"Authorization": f"Bearer {third['access_token']}"}
    third_sid = str(decode_token(third["refresh_token"], "refresh").sid)

    def _boom(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("audit sink down")

    with monkeypatch.context() as patch:
        patch.setattr(service, "audit", _boom)
        with pytest.raises(RuntimeError):
            auth_client.delete(
                f"/api/v1/auth/sessions/{third_sid}", headers=third_headers
            )

    assert (
        _count(
            app_db,
            "SELECT count(*) FROM erik_user_session WHERE id = :sid AND revoked_at IS NULL",
            sid=third_sid,
        )
        == 1
    )
    assert (
        _count(
            app_db,
            "SELECT count(*) FROM erik_audit_log WHERE action = 'auth.session_revoke' "
            "AND target_id = :sid",
            sid=third_sid,
        )
        == 0
    )

    retried = auth_client.delete(f"/api/v1/auth/sessions/{third_sid}", headers=third_headers)
    assert retried.status_code == 204
    assert (
        _count(
            app_db,
            "SELECT count(*) FROM erik_audit_log WHERE action = 'auth.session_revoke' "
            "AND target_id = :sid",
            sid=third_sid,
        )
        == 1
    )
    # Keep the second login referenced so the test also covers revoke-all revocation.
    assert second["refresh_token"]
