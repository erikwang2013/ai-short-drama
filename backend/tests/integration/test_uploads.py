# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Integration tests for upload presign, completion, quota and access control (A1)."""

import json
import re
import uuid
from datetime import date, datetime, timezone
from types import ModuleType
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from upload_test_support import (
    S3_BUCKET,
    S3_PUBLIC_ORIGIN,
    has_condition,
    headers,
    member,
    owner_team,
    policy,
    presign,
    put_object,
    rows,
    scalar,
)
from upload_test_support import sent_tasks as sent_tasks
from upload_test_support import upload_client as upload_client


def test_presign_returns_post_policy_and_creates_pending_row(
    upload_client: TestClient, app_db: ModuleType, sent_tasks: list[dict[str, Any]]
) -> None:
    client = upload_client
    user, tokens, team_id = owner_team(client)
    hdrs = headers(tokens, team_id)

    resp = presign(client, hdrs, filename="hero-cover@example.test.png", size=2048)
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert set(body) == {
        "upload_id",
        "upload_url",
        "fields",
        "method",
        "headers",
        "storage_key",
        "expires_at",
    }
    key = body["storage_key"]
    assert key.startswith(f"tenants/{team_id}/")
    assert re.fullmatch(rf"tenants/{team_id}/[0-9a-f]{{32}}\.png", key)
    assert "hero" not in key and "example.test" not in key
    assert body["upload_url"] == f"{S3_PUBLIC_ORIGIN}/{S3_BUCKET}"
    assert body["method"] == "POST"
    assert body["headers"] == {}

    fields = body["fields"]
    assert fields["Content-Type"] == "image/png"
    assert fields["key"] == key
    pol = policy(fields)
    assert has_condition(pol, ["content-length-range", 0, 2048])
    assert has_condition(pol, {"Content-Type": "image/png"})
    assert has_condition(pol, {"key": key})
    assert has_condition(pol, {"bucket": S3_BUCKET})

    expires = datetime.fromisoformat(body["expires_at"].replace("Z", "+00:00"))
    assert expires.tzinfo is not None
    assert expires > datetime.now(timezone.utc)

    found = rows(
        app_db,
        "SELECT id, tenant_id, storage_key, filename, content_type, size_bytes, "
        "purpose, status, created_by FROM erik_upload WHERE id = :id",
        id=body["upload_id"],
    )
    assert len(found) == 1
    row = found[0]
    assert str(row.id) == body["upload_id"]
    assert str(row.tenant_id) == team_id
    assert row.storage_key == key and row.filename == "hero-cover@example.test.png"
    assert (row.content_type, int(row.size_bytes), row.purpose, row.status) == (
        "image/png",
        2048,
        "asset_ref",
        "pending",
    )
    assert str(row.created_by) == user["id"]

    audits = rows(
        app_db,
        "SELECT action, actor_id, target_type, target_id, meta FROM erik_audit_log "
        "WHERE tenant_id = :t AND action LIKE 'upload.%' ORDER BY id",
        t=team_id,
    )
    assert len(audits) == 1
    assert audits[0].action == "upload.presign"
    assert str(audits[0].actor_id) == user["id"]
    assert audits[0].target_type == "upload"
    assert str(audits[0].target_id) == body["upload_id"]
    meta = audits[0].meta
    assert meta == {"purpose": "asset_ref", "size_bytes": 2048, "status": "pending"}
    assert "hero" not in json.dumps(meta) and "@" not in json.dumps(meta)
    assert sent_tasks == []


@pytest.mark.parametrize(
    "content_type",
    ["image/svg+xml", "text/html", "application/zip", "application/x-sh", ""],
)
def test_presign_rejects_unsafe_content_types(
    upload_client: TestClient, app_db: ModuleType, content_type: str
) -> None:
    client = upload_client
    _user, tokens, team_id = owner_team(client)
    hdrs = headers(tokens, team_id)

    resp = presign(
        client, hdrs, filename="evil.bin", content_type=content_type, purpose="other"
    )
    assert resp.status_code == 422, resp.text
    assert resp.json()["code"] == "VALIDATION_ERROR"
    assert scalar(app_db, "SELECT count(*) FROM erik_upload WHERE tenant_id = :t", t=team_id) == 0
    assert (
        scalar(
            app_db,
            "SELECT count(*) FROM erik_audit_log "
            "WHERE tenant_id = :t AND action = 'upload.presign'",
            t=team_id,
        )
        == 0
    )


@pytest.mark.parametrize(
    ("purpose", "content_type"),
    [
        ("asset_ref", "application/pdf"),
        ("asset_ref", "image/gif"),
        ("license_doc", "image/webp"),
        ("license_doc", "text/plain"),
        ("cover", "application/pdf"),
        ("other", "text/html"),
    ],
)
def test_presign_rejects_purpose_content_type_combos(
    upload_client: TestClient,
    app_db: ModuleType,
    purpose: str,
    content_type: str,
) -> None:
    client = upload_client
    _user, tokens, team_id = owner_team(client)
    hdrs = headers(tokens, team_id)

    resp = presign(client, hdrs, purpose=purpose, content_type=content_type)
    assert resp.status_code == 422, resp.text
    assert resp.json()["code"] == "VALIDATION_ERROR"
    assert scalar(app_db, "SELECT count(*) FROM erik_upload WHERE tenant_id = :t", t=team_id) == 0


def test_presign_valid_combo_and_schema_validation(
    upload_client: TestClient, app_db: ModuleType
) -> None:
    client = upload_client
    _user, tokens, team_id = owner_team(client)
    hdrs = headers(tokens, team_id)

    pdf = presign(
        client,
        hdrs,
        filename="consent.pdf",
        content_type="application/pdf",
        purpose="license_doc",
    )
    assert pdf.status_code == 201, pdf.text
    assert pdf.json()["storage_key"].endswith(".pdf")
    assert pdf.json()["fields"]["Content-Type"] == "application/pdf"

    bad_payloads = (
        {"filename": "", "content_type": "image/png", "size": 1, "purpose": "cover"},
        {"filename": "a.png", "content_type": "image/png", "size": 0, "purpose": "cover"},
        {"filename": "a.png", "content_type": "image/png", "size": -5, "purpose": "cover"},
        {"filename": "a.png", "content_type": "image/png", "size": 1, "purpose": "avatar"},
        {
            "filename": "a.png",
            "content_type": "image/png",
            "size": 1,
            "purpose": "cover",
            "status": "ready",
        },
    )
    for payload in bad_payloads:
        resp = client.post("/api/v1/uploads/presign", json=payload, headers=hdrs)
        assert resp.status_code == 422, (payload, resp.text)
        assert resp.json()["code"] == "VALIDATION_ERROR"


def test_presign_enforces_max_upload_mb(
    upload_client: TestClient, app_db: ModuleType
) -> None:
    client = upload_client
    _user, tokens, team_id = owner_team(client)
    hdrs = headers(tokens, team_id)
    mib = 1024 * 1024

    too_big = presign(client, hdrs, size=200 * mib + 1)
    assert too_big.status_code == 422, too_big.text
    assert too_big.json()["code"] == "UPLOAD_TOO_LARGE"
    assert presign(client, hdrs, size=200 * mib).status_code == 201
    assert scalar(app_db, "SELECT count(*) FROM erik_upload WHERE tenant_id = :t", t=team_id) == 1

    small = client.patch(
        "/api/v1/tenants/current",
        json={"settings": {"limits": {"max_upload_mb": 1}}},
        headers=hdrs,
    )
    assert small.status_code == 200, small.text
    over = presign(client, hdrs, size=1 * mib + 1)
    assert over.status_code == 422, over.text
    assert over.json()["code"] == "UPLOAD_TOO_LARGE"
    assert presign(client, hdrs, size=1 * mib).status_code == 201

    unlimited = client.patch(
        "/api/v1/tenants/current",
        json={"settings": {"limits": {"max_upload_mb": -1}}},
        headers=hdrs,
    )
    assert unlimited.status_code == 200, unlimited.text
    capped = presign(client, hdrs, size=200 * mib + 1)
    assert capped.status_code == 422, capped.text
    assert capped.json()["code"] == "UPLOAD_TOO_LARGE"


def test_presign_enforces_storage_quota(
    upload_client: TestClient, app_db: ModuleType
) -> None:
    client = upload_client
    _user, tokens, team_id = owner_team(client)
    hdrs = headers(tokens, team_id)

    zero = client.patch(
        "/api/v1/tenants/current",
        json={"settings": {"limits": {"storage_gb": 0}}},
        headers=hdrs,
    )
    assert zero.status_code == 200, zero.text
    denied = presign(client, hdrs, size=1)
    assert denied.status_code == 409, denied.text
    assert denied.json()["code"] == "QUOTA_EXCEEDED"
    assert scalar(app_db, "SELECT count(*) FROM erik_upload WHERE tenant_id = :t", t=team_id) == 0
    assert (
        scalar(
            app_db,
            "SELECT count(*) FROM erik_audit_log "
            "WHERE tenant_id = :t AND action = 'upload.presign'",
            t=team_id,
        )
        == 0
    )

    unlimited = client.patch(
        "/api/v1/tenants/current",
        json={"settings": {"limits": {"storage_gb": -1}}},
        headers=hdrs,
    )
    assert unlimited.status_code == 200, unlimited.text
    assert presign(client, hdrs, size=1).status_code == 201

    one_gb = client.patch(
        "/api/v1/tenants/current",
        json={"settings": {"limits": {"storage_gb": 1}}},
        headers=hdrs,
    )
    assert one_gb.status_code == 200, one_gb.text
    limit_bytes = 1024**3
    with app_db.engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO erik_quota_usage (tenant_id, metric, period_start, used) "
                "VALUES (:t, 'storage_bytes', :p, :u)"
            ),
            {"t": team_id, "p": date(1970, 1, 1), "u": limit_bytes - 100},
        )
    over = presign(client, hdrs, size=101)
    assert over.status_code == 409, over.text
    assert over.json()["code"] == "QUOTA_EXCEEDED"
    assert presign(client, hdrs, size=100).status_code == 201


def test_complete_verifies_object_updates_quota_and_enqueues_once(
    upload_client: TestClient, app_db: ModuleType, sent_tasks: list[dict[str, Any]]
) -> None:
    client = upload_client
    user, tokens, team_id = owner_team(client)
    hdrs = headers(tokens, team_id)
    resp = presign(client, hdrs, filename="hero.png", size=2048, purpose="asset_ref")
    assert resp.status_code == 201, resp.text
    upload_id = resp.json()["upload_id"]
    key = resp.json()["storage_key"]

    missing = client.post(f"/api/v1/uploads/{upload_id}/complete", headers=hdrs)
    assert missing.status_code == 422, missing.text
    assert missing.json()["code"] == "UPLOAD_NOT_FOUND"
    row = rows(app_db, "SELECT status, size_bytes FROM erik_upload WHERE id = :id", id=upload_id)[0]
    assert (row.status, int(row.size_bytes)) == ("pending", 2048)
    assert sent_tasks == []
    assert (
        scalar(app_db, "SELECT count(*) FROM erik_quota_usage WHERE tenant_id = :t", t=team_id)
        == 0
    )

    put_object(key, b"x" * 1000, "image/png")
    done = client.post(f"/api/v1/uploads/{upload_id}/complete", headers=hdrs)
    assert done.status_code == 200, done.text
    assert done.json() == {"status": "scanning"}

    row = rows(app_db, "SELECT status, size_bytes FROM erik_upload WHERE id = :id", id=upload_id)[0]
    assert row.status == "scanning" and int(row.size_bytes) == 1000
    used_sql = (
        "SELECT used FROM erik_quota_usage WHERE tenant_id = :t AND metric = 'storage_bytes' "
        "AND period_start = :p"
    )
    used = scalar(app_db, used_sql, t=team_id, p=date(1970, 1, 1))
    assert int(used) == 1000
    assert sent_tasks == [{"name": "upload.scan", "args": [upload_id], "queue": "moderation"}]
    audits = rows(
        app_db,
        "SELECT actor_id, target_id, meta FROM erik_audit_log "
        "WHERE tenant_id = :t AND action = 'upload.complete' ORDER BY id",
        t=team_id,
    )
    assert len(audits) == 1
    assert str(audits[0].actor_id) == user["id"]
    assert str(audits[0].target_id) == upload_id
    assert audits[0].meta == {"purpose": "asset_ref", "size_bytes": 1000, "status": "scanning"}
    assert "hero" not in json.dumps(audits[0].meta)

    again = client.post(f"/api/v1/uploads/{upload_id}/complete", headers=hdrs)
    assert again.status_code == 200, again.text
    assert again.json() == {"status": "scanning"}
    used = scalar(app_db, used_sql, t=team_id, p=date(1970, 1, 1))
    assert int(used) == 1000
    assert len(sent_tasks) == 1
    assert (
        scalar(
            app_db,
            "SELECT count(*) FROM erik_audit_log "
            "WHERE tenant_id = :t AND action = 'upload.complete'",
            t=team_id,
        )
        == 1
    )

    got = client.get(f"/api/v1/uploads/{upload_id}", headers=hdrs)
    assert got.status_code == 200, got.text
    assert got.json() == {
        "id": upload_id,
        "status": "scanning",
        "reject_reason": None,
        "storage_key": key,
        "purpose": "asset_ref",
    }


def test_complete_rejects_object_larger_than_declared(
    upload_client: TestClient, app_db: ModuleType, sent_tasks: list[dict[str, Any]]
) -> None:
    client = upload_client
    _user, tokens, team_id = owner_team(client)
    hdrs = headers(tokens, team_id)
    resp = presign(client, hdrs, size=10)
    assert resp.status_code == 201, resp.text
    upload_id = resp.json()["upload_id"]
    put_object(resp.json()["storage_key"], b"x" * 11)

    too_large = client.post(f"/api/v1/uploads/{upload_id}/complete", headers=hdrs)
    assert too_large.status_code == 422, too_large.text
    assert too_large.json()["code"] == "UPLOAD_TOO_LARGE"
    row = rows(app_db, "SELECT status, size_bytes FROM erik_upload WHERE id = :id", id=upload_id)[0]
    assert row.status == "pending" and int(row.size_bytes) == 10
    assert sent_tasks == []
    assert (
        scalar(app_db, "SELECT count(*) FROM erik_quota_usage WHERE tenant_id = :t", t=team_id)
        == 0
    )


def test_upload_access_control_and_cross_tenant_isolation(
    upload_client: TestClient, app_db: ModuleType, sent_tasks: list[dict[str, Any]]
) -> None:
    client = upload_client
    _owner, tokens, team_a = owner_team(client, "A")
    hdrs_a = headers(tokens, team_a)
    created = presign(client, hdrs_a)
    assert created.status_code == 201, created.text
    upload_id = created.json()["upload_id"]
    key = created.json()["storage_key"]

    presign_body = {
        "filename": "a.png",
        "content_type": "image/png",
        "size": 1,
        "purpose": "asset_ref",
    }
    assert client.post("/api/v1/uploads/presign", json=presign_body).status_code == 401
    assert client.post(f"/api/v1/uploads/{upload_id}/complete").status_code == 401
    assert client.get(f"/api/v1/uploads/{upload_id}").status_code == 401

    _viewer, viewer_tokens = member(client, app_db, team_a, "viewer")
    viewer_hdrs = headers(viewer_tokens, team_a)
    viewer_get = client.get(f"/api/v1/uploads/{upload_id}", headers=viewer_hdrs)
    assert viewer_get.status_code == 200, viewer_get.text
    denied_presign = presign(client, viewer_hdrs)
    assert denied_presign.status_code == 403, denied_presign.text
    assert denied_presign.json()["code"] == "FORBIDDEN"
    denied_complete = client.post(f"/api/v1/uploads/{upload_id}/complete", headers=viewer_hdrs)
    assert denied_complete.status_code == 403, denied_complete.text
    assert denied_complete.json()["code"] == "FORBIDDEN"

    _reviewer, reviewer_tokens = member(client, app_db, team_a, "reviewer")
    assert presign(client, headers(reviewer_tokens, team_a)).status_code == 403

    team_b_resp = client.post(
        "/api/v1/tenants",
        json={"name": "B Studio", "type": "team"},
        headers=headers(tokens),
    )
    assert team_b_resp.status_code == 201, team_b_resp.text
    team_b = team_b_resp.json()["id"]
    hdrs_b = headers(tokens, team_b)
    cross_get = client.get(f"/api/v1/uploads/{upload_id}", headers=hdrs_b)
    assert cross_get.status_code == 404, cross_get.text
    assert cross_get.json()["code"] == "NOT_FOUND"
    cross_complete = client.post(f"/api/v1/uploads/{upload_id}/complete", headers=hdrs_b)
    assert cross_complete.status_code == 404, cross_complete.text
    assert cross_complete.json()["code"] == "NOT_FOUND"

    random_id = str(uuid.uuid4())
    assert client.get(f"/api/v1/uploads/{random_id}", headers=hdrs_a).status_code == 404
    assert (
        client.post(f"/api/v1/uploads/{random_id}/complete", headers=hdrs_a).status_code == 404
    )

    row = rows(
        app_db,
        "SELECT tenant_id, storage_key, status FROM erik_upload WHERE id = :id",
        id=upload_id,
    )[0]
    assert str(row.tenant_id) == team_a
    assert row.storage_key == key and row.status == "pending"
    assert sent_tasks == []
