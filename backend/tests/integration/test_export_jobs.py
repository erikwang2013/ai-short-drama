# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Integration tests for export job enqueue, listing, lookup and download."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from fastapi.testclient import TestClient
from render_test_support import (
    JOB_KEYS,
    audit_rows,
    insert_upload,
    post_export,
    seed_episode,
    video_bytes,
)
from render_test_support import render_client as render_client
from render_test_support import sent_tasks as sent_tasks
from sqlalchemy import text
from upload_test_support import headers, member, owner_team, rows


def test_enqueue_failure_marks_job_failed(
    render_client: TestClient,
    app_db: ModuleType,
    sent_tasks: list[dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from app.workers.celery_app import celery_app

    client = render_client
    ctx = seed_episode(client, "Enqueue")
    upload = insert_upload(app_db, ctx, data=video_bytes(tmp_path))

    def boom(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("broker unavailable")

    monkeypatch.setattr(celery_app, "send_task", boom)
    resp = post_export(
        client, ctx, {"source_upload_id": upload["id"], "platform": "douyin"}
    )
    assert resp.status_code == 503, resp.text
    body = resp.json()
    assert body["code"] == "RENDER_ENQUEUE_FAILED"
    assert body["message"] == "Failed to enqueue render job"

    found = rows(
        app_db,
        "SELECT id, status, error, output_url, started_at, finished_at "
        "FROM erik_render_job WHERE episode_id = :e",
        e=ctx["episode_id"],
    )
    assert len(found) == 1
    row = found[0]
    assert row.status == "failed"
    assert row.error == "enqueue_failed"
    assert row.output_url is None
    assert row.started_at is None
    assert row.finished_at is not None

    assert len(audit_rows(app_db, ctx["tenant_id"], "render.export_requested")) == 1
    failed = audit_rows(app_db, ctx["tenant_id"], "render.failed")
    assert len(failed) == 1
    assert str(failed[0].target_id) == str(row.id)
    assert failed[0].target_type == "render_job"
    assert failed[0].meta == {
        "job_id": str(row.id),
        "episode_id": ctx["episode_id"],
        "error_code": "enqueue_failed",
    }
    assert sent_tasks == []


def test_list_get_cross_tenant_and_download(
    render_client: TestClient,
    app_db: ModuleType,
    sent_tasks: list[dict[str, Any]],
    tmp_path: Path,
) -> None:
    client = render_client
    ctx = seed_episode(client, "Listing")
    upload = insert_upload(app_db, ctx, data=video_bytes(tmp_path))
    payload = {"source_upload_id": upload["id"], "platform": "douyin"}
    first = post_export(client, ctx, payload)
    second = post_export(client, ctx, payload)
    assert first.status_code == 202 and second.status_code == 202
    first_id = first.json()["id"]
    second_id = second.json()["id"]

    listed = client.get(
        f"/api/v1/episodes/{ctx['episode_id']}/export-jobs", headers=ctx["hdrs"]
    )
    assert listed.status_code == 200
    jobs = listed.json()
    assert [item["id"] for item in jobs] == [second_id, first_id]
    assert all(set(item) == JOB_KEYS for item in jobs)

    fetched = client.get(f"/api/v1/render-jobs/{first_id}", headers=ctx["hdrs"])
    assert fetched.status_code == 200
    assert fetched.json()["id"] == first_id

    unknown = client.get(f"/api/v1/render-jobs/{uuid.uuid4()}", headers=ctx["hdrs"])
    assert unknown.status_code == 404 and unknown.json()["code"] == "NOT_FOUND"
    missing_episode = client.get(
        f"/api/v1/episodes/{uuid.uuid4()}/export-jobs", headers=ctx["hdrs"]
    )
    assert missing_episode.status_code == 404

    _other_user, other_tokens, other_tenant = owner_team(client, "CrossTenant")
    other_hdrs = headers(other_tokens, other_tenant)
    for path in (
        f"/api/v1/episodes/{ctx['episode_id']}/export-jobs",
        f"/api/v1/render-jobs/{first_id}",
        f"/api/v1/render-jobs/{first_id}/download",
    ):
        resp = client.get(path, headers=other_hdrs, follow_redirects=False)
        assert resp.status_code == 404, (path, resp.text)

    _viewer, viewer_tokens = member(client, app_db, ctx["tenant_id"], "viewer")
    viewer_hdrs = headers(viewer_tokens, ctx["tenant_id"])
    assert (
        client.get(
            f"/api/v1/episodes/{ctx['episode_id']}/export-jobs",
            headers=viewer_hdrs,
        ).status_code
        == 200
    )
    assert (
        client.get(f"/api/v1/render-jobs/{first_id}", headers=viewer_hdrs).status_code
        == 200
    )
    for path in (
        f"/api/v1/episodes/{ctx['episode_id']}/export-jobs",
        f"/api/v1/render-jobs/{first_id}",
        f"/api/v1/render-jobs/{first_id}/download",
    ):
        assert client.get(path).status_code == 401

    output_key = (
        f"tenants/{ctx['tenant_id']}/projects/{ctx['project_id']}"
        f"/episodes/{ctx['episode_id']}/render/{first_id}/final.mp4"
    )
    with app_db.engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE erik_render_job SET status = 'succeeded', output_url = :k "
                "WHERE id = :id"
            ),
            {"k": output_key, "id": first_id},
        )
        conn.execute(
            text(
                "UPDATE erik_render_job SET status = 'succeeded', output_url = NULL "
                "WHERE id = :id"
            ),
            {"id": second_id},
        )

    download = client.get(
        f"/api/v1/render-jobs/{first_id}/download",
        headers=ctx["hdrs"],
        follow_redirects=False,
    )
    assert download.status_code == 302, download.text
    location = download.headers["location"]
    assert location.startswith("http://127.0.0.1:8090/media/")
    assert output_key in location
    assert "X-Amz-Signature=" in location
    assert download.headers["cache-control"] == "no-store"

    audits = audit_rows(app_db, ctx["tenant_id"], "render.download")
    assert len(audits) == 1
    assert str(audits[0].actor_id) == ctx["user"]["id"]
    assert audits[0].target_type == "render_job"
    assert str(audits[0].target_id) == first_id
    assert audits[0].meta == {
        "job_id": first_id,
        "episode_id": ctx["episode_id"],
    }
    meta_text = json.dumps(audits[0].meta)
    assert "http" not in meta_text and "?" not in meta_text

    no_output = client.get(
        f"/api/v1/render-jobs/{second_id}/download",
        headers=ctx["hdrs"],
        follow_redirects=False,
    )
    assert no_output.status_code == 409
    assert no_output.json()["code"] == "RENDER_NOT_READY"
