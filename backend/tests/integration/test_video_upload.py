# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Integration tests for the video upload purpose used by ASR captions."""

from __future__ import annotations

from types import ModuleType
from typing import Any

import pytest
from captions_test_support import tiny_mp4
from fastapi.testclient import TestClient
from upload_scan_test_support import _get_object, _scan, _scan_audits
from upload_scan_test_support import _purge_scan as _purge_scan
from upload_scan_test_support import _scan_env as _scan_env
from upload_test_support import headers, owner_team, presign, put_object, rows, scalar
from upload_test_support import sent_tasks as sent_tasks  # noqa: F401
from upload_test_support import upload_client as upload_client  # noqa: F401


@pytest.mark.parametrize(
    ("purpose", "content_type", "ext"),
    [
        ("video", "video/mp4", "mp4"),
        ("video", "video/quicktime", "mov"),
        ("video", "video/webm", "webm"),
        ("video", "image/png", None),
        ("asset_ref", "video/mp4", None),
    ],
)
def test_presign_video_purpose_whitelist(
    upload_client: TestClient,
    app_db: ModuleType,
    purpose: str,
    content_type: str,
    ext: str | None,
) -> None:
    client = upload_client
    _user, tokens, team_id = owner_team(client)
    hdrs = headers(tokens, team_id)
    resp = presign(
        client, hdrs, filename="clip.mp4", content_type=content_type, size=4096, purpose=purpose
    )
    if ext is None:
        assert resp.status_code == 422, resp.text
        assert resp.json()["code"] == "VALIDATION_ERROR"
        assert (
            scalar(app_db, "SELECT count(*) FROM erik_upload WHERE tenant_id = :t", t=team_id) == 0
        )
        return
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["fields"]["Content-Type"] == content_type
    assert body["storage_key"].endswith(f".{ext}")
    row = rows(
        app_db,
        "SELECT purpose, content_type, status FROM erik_upload WHERE id = :id",
        id=body["upload_id"],
    )[0]
    assert (row.purpose, row.content_type, row.status) == (purpose, content_type, "pending")


def test_video_upload_complete_and_scan_ready(
    upload_client: TestClient, app_db: ModuleType, sent_tasks: list[dict[str, Any]]
) -> None:
    client = upload_client
    _user, tokens, team_id = owner_team(client)
    hdrs = headers(tokens, team_id)
    data = tiny_mp4()
    resp = presign(
        client, hdrs, filename="clip.mp4", content_type="video/mp4", size=len(data), purpose="video"
    )
    assert resp.status_code == 201, resp.text
    upload_id = resp.json()["upload_id"]
    key = resp.json()["storage_key"]
    put_object(key, data, "video/mp4")
    done = client.post(f"/api/v1/uploads/{upload_id}/complete", headers=hdrs)
    assert done.status_code == 200, done.text
    assert done.json() == {"status": "scanning"}
    assert sent_tasks == [{"name": "upload.scan", "args": [upload_id], "queue": "moderation"}]

    assert _scan(team_id, upload_id) == ("ready", None)
    row = rows(
        app_db,
        "SELECT status, content_type, size_bytes, purpose, reject_reason "
        "FROM erik_upload WHERE id = :id",
        id=upload_id,
    )[0]
    assert (row.status, row.content_type, int(row.size_bytes), row.purpose, row.reject_reason) == (
        "ready",
        "video/mp4",
        len(data),
        "video",
        None,
    )
    assert _get_object(key) == data
    audits = _scan_audits(app_db, team_id)
    assert len(audits) == 1
    assert audits[0]["meta"] == {"upload_id": upload_id, "status": "ready"}
    assert str(audits[0]["target_id"]) == upload_id
