# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Integration regressions for upload complete quota, reclaim, rename and scan branches."""

from __future__ import annotations

import io
from decimal import Decimal
from types import ModuleType
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from upload_scan_test_support import (
    FakeScanner,
    _concurrent_completes,
    _create_upload,
    _get_object,
    _jpeg,
    _moderation_records,
    _object_exists,
    _oversized_png,
    _png,
    _quota,
    _row,
    _scan,
    _scan_audits,
    _seed_moderation_route,
    _seed_used,
    _set_storage_gb,
    _used,
)
from upload_scan_test_support import _purge_scan as _purge_scan
from upload_scan_test_support import _scan_env as _scan_env
from upload_test_support import (
    S3_BUCKET,
    headers,
    minio,
    owner_team,
    presign,
    put_object,
    scalar,
)
from upload_test_support import sent_tasks as sent_tasks
from upload_test_support import upload_client as upload_client

from app.core import storage as storage_service
from app.core.errors import AppError
from app.core.file_validation import VirusScanError

LIMIT_1GB = 1024**3


def _complete_count(app_db: ModuleType, team_id: str) -> int:
    return int(
        scalar(
            app_db,
            "SELECT count(*) FROM erik_audit_log "
            "WHERE tenant_id = :t AND action = 'upload.complete'",
            t=team_id,
        )
    )


def test_complete_rechecks_storage_quota_and_preserves_pending(
    upload_client: TestClient, app_db: ModuleType, sent_tasks: list[dict[str, Any]]
) -> None:
    client = upload_client
    _user, tokens, team_id = owner_team(client)
    hdrs = headers(tokens, team_id)
    created = presign(client, hdrs, size=2048, purpose="asset_ref")
    assert created.status_code == 201, created.text
    upload_id = created.json()["upload_id"]
    put_object(created.json()["storage_key"], b"x" * 1000, "image/png")

    _set_storage_gb(client, hdrs, 0)
    denied = client.post(f"/api/v1/uploads/{upload_id}/complete", headers=hdrs)
    assert denied.status_code == 409, denied.text
    assert denied.json()["code"] == "QUOTA_EXCEEDED"
    row = _row(app_db, upload_id)
    assert row["status"] == "pending" and int(row["size_bytes"]) == 2048
    assert _used(app_db, team_id) == 0
    assert sent_tasks == []
    assert _complete_count(app_db, team_id) == 0

    _set_storage_gb(client, hdrs, -1)
    done = client.post(f"/api/v1/uploads/{upload_id}/complete", headers=hdrs)
    assert done.status_code == 200, done.text
    assert done.json() == {"status": "scanning"}
    assert _used(app_db, team_id) == 1000
    assert _row(app_db, upload_id)["status"] == "scanning"
    assert len(sent_tasks) == 1


def test_complete_and_presign_enforce_quota_with_decimal_precision(
    upload_client: TestClient, app_db: ModuleType, sent_tasks: list[dict[str, Any]]
) -> None:
    client = upload_client
    _user, tokens, team_id = owner_team(client)
    hdrs = headers(tokens, team_id)
    created = []
    for _ in range(3):
        resp = presign(client, hdrs, size=2048)
        assert resp.status_code == 201, resp.text
        created.append(resp)
    first, second, third = created
    put_object(first.json()["storage_key"], b"a" * 100)
    put_object(second.json()["storage_key"], b"b" * 100)
    put_object(third.json()["storage_key"], b"c" * 2)
    _set_storage_gb(client, hdrs, 1)
    _seed_used(app_db, team_id, LIMIT_1GB - 100)

    ok = client.post(f"/api/v1/uploads/{first.json()['upload_id']}/complete", headers=hdrs)
    assert ok.status_code == 200, ok.text
    assert _used(app_db, team_id) == LIMIT_1GB

    over = client.post(f"/api/v1/uploads/{second.json()['upload_id']}/complete", headers=hdrs)
    assert over.status_code == 409 and over.json()["code"] == "QUOTA_EXCEEDED"
    assert _row(app_db, second.json()["upload_id"])["status"] == "pending"
    assert _used(app_db, team_id) == LIMIT_1GB
    assert len(sent_tasks) == 1

    # Fractional numeric(20,2) usage must not be truncated to int.
    _seed_used(app_db, team_id, Decimal(LIMIT_1GB) - Decimal("1.5"))
    frac = client.post(f"/api/v1/uploads/{third.json()['upload_id']}/complete", headers=hdrs)
    assert frac.status_code == 409 and frac.json()["code"] == "QUOTA_EXCEEDED"
    assert _row(app_db, third.json()["upload_id"])["status"] == "pending"
    frac_presign = presign(client, hdrs, size=2)
    assert frac_presign.status_code == 409
    assert frac_presign.json()["code"] == "QUOTA_EXCEEDED"


def test_concurrent_completes_cannot_exceed_storage_quota(
    upload_client: TestClient,
    app_db: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    sent_tasks: list[dict[str, Any]],
) -> None:
    client = upload_client
    user, tokens, team_id = owner_team(client)
    hdrs = headers(tokens, team_id)
    one = presign(client, hdrs, size=2048)
    two = presign(client, hdrs, size=2048)
    assert one.status_code == 201 and two.status_code == 201
    ids = [one.json()["upload_id"], two.json()["upload_id"]]
    for resp in (one, two):
        put_object(resp.json()["storage_key"], b"a" * 100)
    _set_storage_gb(client, hdrs, 1)
    _seed_used(app_db, team_id, LIMIT_1GB - 100)

    results = _concurrent_completes(monkeypatch, team_id, user["id"], ids)
    oks = [payload for kind, payload in results if kind == "ok"]
    errs = [payload for kind, payload in results if kind == "err"]
    assert len(oks) == 1 and oks[0].status == "scanning" and oks[0].enqueue_scan
    assert len(errs) == 1 and isinstance(errs[0], AppError)
    assert errs[0].code == "QUOTA_EXCEEDED" and errs[0].status_code == 409
    assert sorted(_row(app_db, upload_id)["status"] for upload_id in ids) == [
        "pending",
        "scanning",
    ]
    assert _used(app_db, team_id) == LIMIT_1GB
    assert sent_tasks == []
    assert _complete_count(app_db, team_id) == 1


def test_concurrent_duplicate_complete_is_idempotent_and_head_outside_lock(
    upload_client: TestClient,
    app_db: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = upload_client
    user, tokens, team_id = owner_team(client)
    hdrs = headers(tokens, team_id)
    created = presign(client, hdrs, size=2048)
    assert created.status_code == 201, created.text
    upload_id = created.json()["upload_id"]
    put_object(created.json()["storage_key"], b"z" * 1000)

    results = _concurrent_completes(
        monkeypatch, team_id, user["id"], [upload_id, upload_id]
    )
    oks = [payload for kind, payload in results if kind == "ok"]
    assert len(oks) == 2 and all(result.status == "scanning" for result in oks)
    assert sorted(result.enqueue_scan for result in oks) == [False, True]
    assert _used(app_db, team_id) == 1000
    assert _row(app_db, upload_id)["status"] == "scanning"
    assert _complete_count(app_db, team_id) == 1


def test_complete_enqueue_failure_compensates_and_retry_succeeds(
    upload_client: TestClient,
    app_db: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    sent_tasks: list[dict[str, Any]],
) -> None:
    client = upload_client
    _user, tokens, team_id = owner_team(client)
    hdrs = headers(tokens, team_id)
    from app.workers.celery_app import celery_app

    real_send = celery_app.send_task
    state = {"fail": False}

    def _flaky_send(
        name: str,
        args: Any = None,
        kwargs: Any = None,
        queue: str | None = None,
        **options: Any,
    ) -> Any:
        if state["fail"]:
            raise RuntimeError("broker down")
        return real_send(name, args=args, kwargs=kwargs, queue=queue, **options)

    monkeypatch.setattr(celery_app, "send_task", _flaky_send)

    prior = presign(client, hdrs, size=2048)
    assert prior.status_code == 201, prior.text
    put_object(prior.json()["storage_key"], b"p" * 500)
    assert (
        client.post(
            f"/api/v1/uploads/{prior.json()['upload_id']}/complete", headers=hdrs
        ).status_code
        == 200
    )
    assert _used(app_db, team_id) == 500

    created = presign(client, hdrs, size=2048)
    assert created.status_code == 201, created.text
    upload_id = created.json()["upload_id"]
    put_object(created.json()["storage_key"], b"y" * 1000)
    state["fail"] = True
    failed = client.post(f"/api/v1/uploads/{upload_id}/complete", headers=hdrs)
    assert failed.status_code == 503, failed.text
    assert failed.json()["code"] == "SCAN_ENQUEUE_FAILED"
    row = _row(app_db, upload_id)
    assert row["status"] == "pending"
    assert _used(app_db, team_id) == 500
    assert [task["args"] for task in sent_tasks] == [[prior.json()["upload_id"]]]

    state["fail"] = False
    retried = client.post(f"/api/v1/uploads/{upload_id}/complete", headers=hdrs)
    assert retried.status_code == 200, retried.text
    assert retried.json() == {"status": "scanning"}
    assert _row(app_db, upload_id)["status"] == "scanning"
    assert _used(app_db, team_id) == 1500
    assert [task["args"] for task in sent_tasks] == [
        [prior.json()["upload_id"]],
        [upload_id],
    ]


def test_complete_then_scan_rejection_reclaims_quota_once(
    upload_client: TestClient, app_db: ModuleType, sent_tasks: list[dict[str, Any]]
) -> None:
    client = upload_client
    user, tokens, team_id = owner_team(client)
    hdrs = headers(tokens, team_id)
    prior = presign(client, hdrs, size=2048)
    assert prior.status_code == 201, prior.text
    put_object(prior.json()["storage_key"], b"p" * 300)
    assert (
        client.post(
            f"/api/v1/uploads/{prior.json()['upload_id']}/complete", headers=hdrs
        ).status_code
        == 200
    )
    data = _png()
    created = presign(client, hdrs, size=2048)
    assert created.status_code == 201, created.text
    upload_id = created.json()["upload_id"]
    put_object(created.json()["storage_key"], data, "image/png")
    assert (
        client.post(f"/api/v1/uploads/{upload_id}/complete", headers=hdrs).status_code
        == 200
    )
    assert _used(app_db, team_id) == 300 + len(data)

    scanner = FakeScanner(infected=True)
    assert _scan(team_id, upload_id, scanner=scanner) == ("rejected", "virus")
    assert _used(app_db, team_id) == 300
    assert _scan(team_id, upload_id, scanner=scanner) == ("rejected", "virus")
    assert _used(app_db, team_id) == 300
    assert scanner.calls == 1
    assert len([a for a in _scan_audits(app_db, team_id) if str(a["target_id"]) == upload_id]) == 1

    clamp_id, _clamp_key = _create_upload(app_db, user["id"], team_id, data)
    _seed_used(app_db, team_id, 0)
    assert _scan(team_id, clamp_id, scanner=FakeScanner(infected=True)) == (
        "rejected",
        "virus",
    )
    assert _used(app_db, team_id) == 0


def test_scan_unavailable_rejects_and_reclaims_quota(
    upload_client: TestClient, app_db: ModuleType
) -> None:
    client = upload_client
    user, _tokens, team_id = owner_team(client)
    original = _png()
    upload_id, key = _create_upload(app_db, user["id"], team_id, original)
    class _UnavailableScanner:
        def scan(self, data: bytes) -> Any:
            raise VirusScanError("clamd unavailable")

    assert _scan(team_id, upload_id, scanner=_UnavailableScanner()) == (
        "rejected",
        "scan_unavailable",
    )
    row = _row(app_db, upload_id)
    assert row["status"] == "rejected" and row["reject_reason"] == "scan_unavailable"
    assert _quota(app_db, team_id) == 0
    assert not _object_exists(key)
    audits = _scan_audits(app_db, team_id)
    assert len(audits) == 1 and audits[0]["meta"]["reason"] == "scan_unavailable"


def test_scan_moderation_failed_rejects_and_reclaims_quota(
    upload_client: TestClient, app_db: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = upload_client
    user, _tokens, team_id = owner_team(client)
    _seed_moderation_route(app_db, team_id, "moderation_media")
    upload_id, _key = _create_upload(app_db, user["id"], team_id, _png())

    from app.modules.v1.moderation import service as moderation_service
    from app.providers.base import ProviderError

    def _boom(*args: Any, **kwargs: Any) -> Any:
        raise ProviderError("transient", "provider down")

    monkeypatch.setattr(moderation_service, "build_adapter", _boom)
    assert _scan(team_id, upload_id) == ("rejected", "moderation_failed")
    assert _row(app_db, upload_id)["reject_reason"] == "moderation_failed"
    assert _quota(app_db, team_id) == 0
    assert _moderation_records(app_db, team_id) == []


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        (_oversized_png(8000, 8000), "decompression_bomb"),
        (_png()[:-12], "invalid_image"),
    ],
)
def test_scan_image_validation_rejects_and_reclaims_quota(
    upload_client: TestClient,
    app_db: ModuleType,
    payload: bytes,
    expected: str,
) -> None:
    client = upload_client
    user, _tokens, team_id = owner_team(client)
    upload_id, _key = _create_upload(app_db, user["id"], team_id, payload)
    assert _quota(app_db, team_id) == len(payload)
    assert _scan(team_id, upload_id) == ("rejected", expected)
    assert _row(app_db, upload_id)["reject_reason"] == expected
    assert _quota(app_db, team_id) == 0


def test_scan_correction_renames_key_for_png_to_jpeg_and_jpeg_to_png(
    upload_client: TestClient, app_db: ModuleType
) -> None:
    client = upload_client
    user, _tokens, team_id = owner_team(client)
    jpeg = _jpeg()
    first_id, first_old = _create_upload(
        app_db,
        user["id"],
        team_id,
        jpeg,
        declared="image/png",
        filename="fake.png",
        ext="png",
    )
    assert _quota(app_db, team_id) == len(jpeg)
    assert _scan(team_id, first_id) == ("ready", None)
    first_row = _row(app_db, first_id)
    first_new = first_row["storage_key"]
    assert first_row["content_type"] == "image/jpeg"
    assert first_new.endswith(".jpg") and first_new != first_old
    assert not _object_exists(first_old)
    first_stored = _get_object(first_new)
    assert Image.open(io.BytesIO(first_stored)).format == "JPEG"
    assert (
        minio().head_object(Bucket=S3_BUCKET, Key=first_new)["ContentType"]
        == "image/jpeg"
    )
    assert _quota(app_db, team_id) == len(first_stored)

    png = _png()
    second_id, second_old = _create_upload(
        app_db,
        user["id"],
        team_id,
        png,
        declared="image/jpeg",
        filename="fake.jpg",
        ext="jpg",
    )
    assert _quota(app_db, team_id) == len(first_stored) + len(png)
    assert _scan(team_id, second_id) == ("ready", None)
    second_row = _row(app_db, second_id)
    second_new = second_row["storage_key"]
    assert second_row["content_type"] == "image/png"
    assert second_new.endswith(".png") and second_new != second_old
    assert not _object_exists(second_old)
    second_stored = _get_object(second_new)
    assert Image.open(io.BytesIO(second_stored)).format == "PNG"
    assert (
        minio().head_object(Bucket=S3_BUCKET, Key=second_new)["ContentType"]
        == "image/png"
    )
    assert _quota(app_db, team_id) == len(first_stored) + len(second_stored)


def test_scan_correction_uses_server_side_copy_for_pdf(
    upload_client: TestClient, app_db: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = upload_client
    user, _tokens, team_id = owner_team(client)
    pdf = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"
    upload_id, old_key = _create_upload(
        app_db,
        user["id"],
        team_id,
        pdf,
        declared="image/png",
        purpose="other",
        filename="doc.png",
        ext="png",
    )
    assert _quota(app_db, team_id) == len(pdf)
    copied: list[tuple[str, str, str]] = []
    original_copy = storage_service.Storage.copy

    def _spy_copy(
        self: storage_service.Storage,
        source_key: str,
        dest_key: str,
        content_type: str,
    ) -> None:
        copied.append((source_key, dest_key, content_type))
        original_copy(self, source_key, dest_key, content_type)

    monkeypatch.setattr(storage_service.Storage, "copy", _spy_copy)
    assert _scan(team_id, upload_id) == ("ready", None)
    row = _row(app_db, upload_id)
    new_key = row["storage_key"]
    assert row["content_type"] == "application/pdf"
    assert new_key.endswith(".pdf") and new_key != old_key
    assert copied == [(old_key, new_key, "application/pdf")]
    assert not _object_exists(old_key)
    assert _get_object(new_key) == pdf
    assert int(row["size_bytes"]) == len(pdf)
    assert _quota(app_db, team_id) == len(pdf)
    assert (
        minio().head_object(Bucket=S3_BUCKET, Key=new_key)["ContentType"]
        == "application/pdf"
    )


def test_scan_copy_failure_contains_scan_error_and_reclaims_quota(
    upload_client: TestClient, app_db: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = upload_client
    user, _tokens, team_id = owner_team(client)
    pdf = b"%PDF-1.4\n%%EOF\n"
    upload_id, old_key = _create_upload(
        app_db,
        user["id"],
        team_id,
        pdf,
        declared="image/png",
        purpose="other",
        filename="doc.png",
        ext="png",
    )
    assert _quota(app_db, team_id) == len(pdf)

    def _boom(
        self: storage_service.Storage,
        source_key: str,
        dest_key: str,
        content_type: str,
    ) -> None:
        raise RuntimeError("copy failed")

    monkeypatch.setattr(storage_service.Storage, "copy", _boom)
    from app.workers.tasks import upload_scan

    upload_scan.scan_upload_task(upload_id)
    row = _row(app_db, upload_id)
    assert row["status"] == "rejected" and row["reject_reason"] == "scan_error"
    assert row["storage_key"] == old_key
    assert not _object_exists(old_key)
    assert _quota(app_db, team_id) == 0
    audits = _scan_audits(app_db, team_id)
    assert len(audits) == 1 and audits[0]["meta"]["reason"] == "scan_error"


def test_reject_abandoned_uploads_deletes_objects_and_refunds_quota(
    upload_client: TestClient, app_db: ModuleType
) -> None:
    import uuid
    from datetime import datetime, timedelta, timezone

    from sqlalchemy import text

    from app.core.db import with_tenant
    from app.workers.tasks.upload_scan import reject_abandoned_uploads

    client = upload_client
    user, _tokens, team_id = owner_team(client)
    upload_id, key = _create_upload(app_db, user["id"], team_id, _png())
    assert _object_exists(key)
    with app_db.engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE erik_upload SET created_at = :old WHERE id = :id"
            ),
            {"old": datetime.now(timezone.utc) - timedelta(hours=2), "id": upload_id},
        )
    with with_tenant(team_id) as session:
        removed = reject_abandoned_uploads(
            session,
            uuid.UUID(team_id),
            cutoff=datetime.now(timezone.utc) - timedelta(hours=1),
        )
    assert removed == 1
    row = _row(app_db, upload_id)
    assert (row["status"], row["reject_reason"]) == ("rejected", "expired")
    assert not _object_exists(key)
    assert _quota(app_db, team_id) == 0
