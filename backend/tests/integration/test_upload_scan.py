# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Integration tests for the upload.scan pipeline (A2)."""

from __future__ import annotations

import gzip
import io
import json
import uuid
from types import ModuleType
from typing import Any

import pytest
from botocore.exceptions import ClientError
from fastapi.testclient import TestClient
from PIL import Image
from upload_scan_test_support import (
    FakeScanner,
    _assert_clean,
    _create_upload,
    _get_object,
    _moderation_records,
    _object_exists,
    _png,
    _quota,
    _row,
    _scan,
    _scan_audits,
    _seed_moderation_route,
    _zip_bytes,
)
from upload_scan_test_support import _purge_scan as _purge_scan
from upload_scan_test_support import _scan_env as _scan_env
from upload_test_support import S3_BUCKET, minio, owner_team
from upload_test_support import upload_client as upload_client

from app.core.errors import AppError


def test_scan_png_ready_strips_metadata_adjusts_quota_and_is_idempotent(
    upload_client: TestClient, app_db: ModuleType
) -> None:
    client = upload_client
    user, _tokens, team_id = owner_team(client)
    original = _png(text="secret-location")
    upload_id, key = _create_upload(app_db, user["id"], team_id, original)
    assert _quota(app_db, team_id) == len(original)

    assert _scan(team_id, upload_id) == ("ready", None)

    row = _row(app_db, upload_id)
    stored = _get_object(key)
    assert (row["status"], row["reject_reason"], row["content_type"]) == (
        "ready",
        None,
        "image/png",
    )
    assert int(row["size_bytes"]) == len(stored)
    image = Image.open(io.BytesIO(stored))
    assert image.format == "PNG"
    assert "Author" not in image.info
    assert b"secret-location" not in stored
    assert _quota(app_db, team_id) == len(stored)

    audits = _scan_audits(app_db, team_id)
    assert len(audits) == 1
    assert audits[0]["actor_id"] is None
    assert str(audits[0]["target_id"]) == upload_id
    assert audits[0]["meta"] == {"upload_id": upload_id, "status": "ready"}
    _assert_clean(audits[0]["meta"])
    assert "hero" not in json.dumps(audits[0]["meta"])

    records = _moderation_records(app_db, team_id)
    assert len(records) == 1
    record = records[0]
    assert record["target_type"] == "asset_image"
    assert str(record["target_id"]) == upload_id
    assert (record["direction"], record["status"], record["provider"]) == (
        "input",
        "passed",
        "local",
    )
    assert record["policy_version"] == "v1"
    assert record["categories"] == []
    assert record["raw"] == {
        "source": "local",
        "content_type": "image/png",
        "kind": "image",
        "passed": True,
        "category_count": 0,
    }
    raw_key = record["raw_key"]
    assert raw_key.startswith(f"tenants/{team_id}/moderation/")
    raw_payload = json.loads(_get_object(raw_key))
    assert raw_payload["passed"] is True and raw_payload["content_type"] == "image/png"
    assert b"secret-location" not in _get_object(raw_key)

    assert _scan(team_id, upload_id) == ("ready", None)
    assert len(_scan_audits(app_db, team_id)) == 1
    assert len(_moderation_records(app_db, team_id)) == 1
    assert _quota(app_db, team_id) == len(stored)
    assert _get_object(key) == stored


def test_scan_corrects_declared_jpeg_when_bytes_are_png(
    upload_client: TestClient, app_db: ModuleType
) -> None:
    client = upload_client
    user, _tokens, team_id = owner_team(client)
    original = _png()
    upload_id, key = _create_upload(
        app_db,
        user["id"],
        team_id,
        original,
        declared="image/jpeg",
        filename="hero.jpg",
        ext="jpg",
    )

    assert _scan(team_id, upload_id) == ("ready", None)

    row = _row(app_db, upload_id)
    assert row["content_type"] == "image/png"
    new_key = row["storage_key"]
    assert new_key.endswith(".png") and new_key != key
    assert new_key.startswith(f"tenants/{team_id}/")
    with pytest.raises(ClientError):
        minio().head_object(Bucket=S3_BUCKET, Key=key)
    head = minio().head_object(Bucket=S3_BUCKET, Key=new_key)
    assert head["ContentType"] == "image/png"
    stored = _get_object(new_key)
    assert Image.open(io.BytesIO(stored)).format == "PNG"
    assert int(row["size_bytes"]) == len(stored)
    assert _quota(app_db, team_id) == len(stored)


@pytest.mark.parametrize(
    ("payload", "declared", "purpose", "ext", "expected"),
    [
        (
            b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
            "image/png",
            "asset_ref",
            "png",
            "type_not_allowed",
        ),
        (
            b"<html><body>not an image</body></html>",
            "image/png",
            "cover",
            "png",
            "type_not_allowed",
        ),
        (_zip_bytes(), "image/png", "other", "png", "type_not_allowed"),
        (gzip.compress(b"hello"), "image/png", "other", "png", "type_not_allowed"),
        (_png(), "text/plain", "other", "png", "type_not_allowed"),
        (b"%PDF-1.4\n%%EOF\n", "image/png", "cover", "png", "type_mismatch"),
    ],
)
def test_scan_rejects_disguised_or_incompatible_content(
    upload_client: TestClient,
    app_db: ModuleType,
    payload: bytes,
    declared: str,
    purpose: str,
    ext: str,
    expected: str,
) -> None:
    client = upload_client
    user, _tokens, team_id = owner_team(client)
    upload_id, key = _create_upload(
        app_db,
        user["id"],
        team_id,
        payload,
        declared=declared,
        purpose=purpose,
        ext=ext,
    )

    assert _scan(team_id, upload_id) == ("rejected", expected)

    row = _row(app_db, upload_id)
    assert row["status"] == "rejected" and row["reject_reason"] == expected
    assert int(row["size_bytes"]) == len(payload)
    assert row["content_type"] == declared
    assert not _object_exists(key)
    assert _quota(app_db, team_id) == 0
    assert _moderation_records(app_db, team_id) == []
    audits = _scan_audits(app_db, team_id)
    assert len(audits) == 1
    assert audits[0]["meta"] == {
        "upload_id": upload_id,
        "status": "rejected",
        "reason": expected,
    }
    _assert_clean(audits[0]["meta"])


def test_scan_moderation_route_blocks_pdf_and_passes_png(
    upload_client: TestClient, app_db: ModuleType
) -> None:
    client = upload_client
    user, _tokens, team_id = owner_team(client)
    code = _seed_moderation_route(app_db, team_id, "moderation_media")

    blocked_pdf = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n% BLOCK\n%%EOF\n"
    blocked_id, _blocked_key = _create_upload(
        app_db,
        user["id"],
        team_id,
        blocked_pdf,
        declared="application/pdf",
        purpose="license_doc",
        filename="doc.pdf",
        ext="pdf",
    )
    assert _scan(team_id, blocked_id) == ("rejected", "moderation")
    blocked_row = _row(app_db, blocked_id)
    assert blocked_row["status"] == "rejected"
    assert blocked_row["reject_reason"] == "moderation"
    assert _quota(app_db, team_id) == 0

    records = _moderation_records(app_db, team_id)
    assert len(records) == 1
    blocked = records[0]
    assert blocked["status"] == "blocked" and blocked["provider"] == code
    assert blocked["target_type"] == "asset_image"
    assert blocked["direction"] == "input"
    assert blocked["categories"] == [{"category": "mock_block", "confidence": 1.0}]
    assert blocked["raw"] == {
        "source": "provider",
        "provider_code": code,
        "passed": False,
        "category_count": 1,
        "content_type": "application/pdf",
        "kind": "document",
    }
    assert "BLOCK" not in json.dumps(blocked["raw"])
    raw_payload = json.loads(_get_object(blocked["raw_key"]))
    assert raw_payload["passed"] is False and raw_payload["provider"] == code
    assert raw_payload["raw"] == {"kind": "document", "matched": "BLOCK"}

    png = _png()
    passed_id, _passed_key = _create_upload(app_db, user["id"], team_id, png)
    assert _scan(team_id, passed_id) == ("ready", None)
    records = _moderation_records(app_db, team_id)
    assert len(records) == 2
    passed = records[1]
    assert str(passed["target_id"]) == passed_id
    assert passed["status"] == "passed" and passed["provider"] == code
    assert passed["raw"] == {
        "source": "provider",
        "provider_code": code,
        "passed": True,
        "category_count": 0,
        "content_type": "image/png",
        "kind": "image",
    }


def test_scan_rejects_virus_with_fake_scanner_and_clean_scan_passes(
    upload_client: TestClient, app_db: ModuleType
) -> None:
    client = upload_client
    user, _tokens, team_id = owner_team(client)
    original = _png()
    infected_id, infected_key = _create_upload(app_db, user["id"], team_id, original)

    scanner = FakeScanner(infected=True)
    assert _scan(team_id, infected_id, scanner=scanner) == ("rejected", "virus")
    assert scanner.calls == 1

    row = _row(app_db, infected_id)
    assert row["status"] == "rejected" and row["reject_reason"] == "virus"
    assert int(row["size_bytes"]) == len(original)
    assert not _object_exists(infected_key)
    assert _quota(app_db, team_id) == 0
    assert _moderation_records(app_db, team_id) == []
    audits = _scan_audits(app_db, team_id)
    assert len(audits) == 1
    assert audits[0]["meta"] == {
        "upload_id": infected_id,
        "status": "rejected",
        "reason": "virus",
    }

    assert _scan(team_id, infected_id, scanner=scanner) == ("rejected", "virus")
    assert scanner.calls == 1
    assert len(_scan_audits(app_db, team_id)) == 1
    assert _quota(app_db, team_id) == 0

    clean_id, _clean_key = _create_upload(app_db, user["id"], team_id, original)
    clean_scanner = FakeScanner(infected=False)
    assert _scan(team_id, clean_id, scanner=clean_scanner) == ("ready", None)
    assert clean_scanner.calls == 1
    assert len(_moderation_records(app_db, team_id)) == 1


def test_scan_missing_object_rejected_and_missing_upload_raises(
    upload_client: TestClient, app_db: ModuleType
) -> None:
    client = upload_client
    user, _tokens, team_id = owner_team(client)
    upload_id, _key = _create_upload(
        app_db, user["id"], team_id, _png(), put=False
    )

    assert _scan(team_id, upload_id) == ("rejected", "not_found")
    row = _row(app_db, upload_id)
    assert row["status"] == "rejected" and row["reject_reason"] == "not_found"
    assert _quota(app_db, team_id) == 0
    audits = _scan_audits(app_db, team_id)
    assert len(audits) == 1
    assert audits[0]["meta"] == {
        "upload_id": upload_id,
        "status": "rejected",
        "reason": "not_found",
    }

    missing = str(uuid.uuid4())
    with pytest.raises(AppError) as exc:
        _scan(team_id, missing)
    assert exc.value.code == "NOT_FOUND" and exc.value.status_code == 404


def test_scan_tenant_isolation_and_ready_rescan_ignores_object_state(
    upload_client: TestClient, app_db: ModuleType
) -> None:
    client = upload_client
    user_a, _tokens_a, team_a = owner_team(client, "A2A")
    _user_b, _tokens_b, team_b = owner_team(client, "A2B")
    original = _png(text="secret-location")
    upload_id, key = _create_upload(app_db, user_a["id"], team_a, original)

    with pytest.raises(AppError) as exc:
        _scan(team_b, upload_id)
    assert exc.value.code == "NOT_FOUND" and exc.value.status_code == 404
    row = _row(app_db, upload_id)
    assert row["status"] == "scanning"
    assert _scan_audits(app_db, team_a) == []
    assert _moderation_records(app_db, team_a) == []
    assert _quota(app_db, team_a) == len(original)

    assert _scan(team_a, upload_id) == ("ready", None)
    stored = _get_object(key)
    minio().delete_object(Bucket=S3_BUCKET, Key=key)
    assert _scan(team_a, upload_id) == ("ready", None)
    assert len(_scan_audits(app_db, team_a)) == 1
    assert stored != original


def test_celery_task_wrapper_runs_scan_and_contains_failures(
    upload_client: TestClient,
    app_db: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = upload_client
    user, _tokens, team_id = owner_team(client)
    upload_id, _key = _create_upload(app_db, user["id"], team_id, _png())

    from app.workers.tasks import upload_scan

    upload_scan.scan_upload_task(upload_id)
    assert _row(app_db, upload_id)["status"] == "ready"

    upload_scan.scan_upload_task(str(uuid.uuid4()))

    failing_png = _png()
    failing_id, _failing_key = _create_upload(app_db, user["id"], team_id, failing_png)
    quota_before = _quota(app_db, team_id)

    def _boom(session: Any, upload_id: uuid.UUID, **kwargs: Any) -> Any:
        raise RuntimeError("boom")

    monkeypatch.setattr(upload_scan, "scan_upload", _boom)
    upload_scan.scan_upload_task(failing_id)
    row = _row(app_db, failing_id)
    assert row["status"] == "rejected" and row["reject_reason"] == "scan_error"
    assert _quota(app_db, team_id) == quota_before - len(failing_png)
    audits = _scan_audits(app_db, team_id)
    failing_audits = [a for a in audits if str(a["target_id"]) == failing_id]
    assert len(failing_audits) == 1
    assert failing_audits[0]["meta"] == {
        "upload_id": failing_id,
        "status": "rejected",
        "reason": "scan_error",
    }

    from app.workers.celery_app import celery_app

    assert "upload.scan" in celery_app.tasks
    assert "app.workers.tasks.upload_scan" in celery_app.conf.include
    assert celery_app.conf.task_routes["upload.scan"] == {"queue": "moderation"}
