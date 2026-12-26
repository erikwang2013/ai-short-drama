# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Regression tests for render/ASR hardening: claim lease, compensation, quota, retry."""

from __future__ import annotations

import uuid
from types import ModuleType
from typing import Any

import pytest
from captions_test_support import captions_client as captions_client
from captions_test_support import make_upload, transcribe
from captions_test_support import seed_episode as seed_caption_episode
from fastapi.testclient import TestClient
from project_test_support import expect
from render_test_support import (
    audit_rows,
    insert_upload,
    job_row,
    post_export,
    seed_episode,
    video_bytes,
)
from render_test_support import render_client as render_client
from render_test_support import sent_tasks as sent_tasks
from script_test_support import fetch_one
from sqlalchemy import text
from upload_test_support import upload_client as upload_client


def _new_job(
    client: TestClient,
    app_db: ModuleType,
    tmp_path: Any,
    suffix: str,
) -> tuple[dict[str, Any], str]:
    fx = seed_episode(client, suffix)
    upload = insert_upload(app_db, fx, data=video_bytes(tmp_path))
    resp = post_export(client, fx, {"source_upload_id": upload["id"], "platform": "douyin"})
    expect(resp, 202)
    return fx, resp.json()["id"]


def test_compensate_enqueue_failure_only_touches_queued(
    render_client: TestClient,
    sent_tasks: list[dict[str, Any]],
    app_db: ModuleType,
    tmp_path: Any,
) -> None:
    from app.modules.v1.render import export_service

    fx, job_id = _new_job(render_client, app_db, tmp_path, "Guard")
    tid = uuid.UUID(fx["tenant_id"])
    actor = uuid.UUID(fx["user"]["id"])
    for status in ("running", "succeeded"):
        with app_db.engine.begin() as conn:
            conn.execute(
                text("UPDATE erik_render_job SET status = :s WHERE id = :id"),
                {"s": status, "id": job_id},
            )
        export_service.compensate_enqueue_failure(tid, uuid.UUID(job_id), actor)
        assert job_row(app_db, job_id).status == status
        assert audit_rows(app_db, fx["tenant_id"], "render.failed") == []
    with app_db.engine.begin() as conn:
        conn.execute(
            text("UPDATE erik_render_job SET status = 'queued' WHERE id = :id"),
            {"id": job_id},
        )
    export_service.compensate_enqueue_failure(tid, uuid.UUID(job_id), actor)
    row = job_row(app_db, job_id)
    assert (row.status, row.error) == ("failed", "enqueue_failed")
    assert len(audit_rows(app_db, fx["tenant_id"], "render.failed")) == 1


def test_claim_reclaims_stale_running_and_reports_busy(
    render_client: TestClient,
    sent_tasks: list[dict[str, Any]],
    app_db: ModuleType,
    tmp_path: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.modules.v1.render import export_service

    _fx, stale_id = _new_job(render_client, app_db, tmp_path, "Stale")
    with app_db.engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE erik_render_job SET status = 'running', "
                "started_at = now() - interval '40 minutes' WHERE id = :id"
            ),
            {"id": stale_id},
        )
    monkeypatch.setattr(
        export_service,
        "_render",
        lambda *_args: ("tenants/x/final.mp4", {"width": 1080, "height": 1920}, 123),
    )
    assert export_service.run_export_job(uuid.UUID(stale_id)) == "done"
    assert job_row(app_db, stale_id).status == "succeeded"

    _fx2, busy_id = _new_job(render_client, app_db, tmp_path, "Busy")
    with app_db.engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE erik_render_job SET status = 'running', started_at = now() "
                "WHERE id = :id"
            ),
            {"id": busy_id},
        )
    assert export_service.run_export_job(uuid.UUID(busy_id)) == "busy"
    assert job_row(app_db, busy_id).status == "running"


def test_render_storage_quota_enforced_before_success(
    render_client: TestClient,
    sent_tasks: list[dict[str, Any]],
    app_db: ModuleType,
    tmp_path: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.modules.v1.render import export_service

    fx, job_id = _new_job(render_client, app_db, tmp_path, "Quota")
    patched = render_client.patch(
        "/api/v1/tenants/current",
        json={"settings": {"limits": {"storage_gb": 0}}},
        headers=fx["hdrs"],
    )
    expect(patched, 200)
    monkeypatch.setattr(
        export_service,
        "_render",
        lambda *_args: ("tenants/x/over-quota.mp4", {"width": 1080, "height": 1920}, 4096),
    )
    assert export_service.run_export_job(uuid.UUID(job_id)) == "failed"
    row = job_row(app_db, job_id)
    assert row.status == "failed"
    assert "quota_exceeded" in (row.error or "")
    assert audit_rows(app_db, fx["tenant_id"], "render.succeeded") == []
    assert len(audit_rows(app_db, fx["tenant_id"], "render.failed")) == 1


def test_caption_idempotent_retry_reenqueues_after_enqueue_failure(
    captions_client: TestClient,
    app_db: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.workers.celery_app import celery_app

    client = captions_client
    fx = seed_caption_episode(client, app_db, suffix="Retry")
    upload = make_upload(app_db, fx, put_object_to_storage=True)
    calls: list[tuple[str, Any]] = []
    state = {"fail": True}

    def fake_send(
        name: str,
        args: list[Any] | None = None,
        kwargs: dict[str, Any] | None = None,
        queue: str | None = None,
        **options: Any,
    ) -> None:
        calls.append((name, args))
        if state["fail"]:
            raise RuntimeError("broker down")

    monkeypatch.setattr(celery_app, "send_task", fake_send)
    first = transcribe(client, fx, upload["id"], idem="retry-key")
    expect(first, 503, "CAPTION_ENQUEUE_FAILED")
    task_id = fetch_one(
        app_db,
        "SELECT id FROM erik_generation_task WHERE episode_id = :e",
        e=fx["episode_id"],
    )["id"]
    dead = fetch_one(app_db, "SELECT * FROM erik_generation_task WHERE id = :id", id=task_id)
    assert (dead["status"], dead["error_code"]) == ("failed", "enqueue_failed")

    state["fail"] = False
    second = transcribe(client, fx, upload["id"], idem="retry-key")
    expect(second, 202)
    assert second.json()["task_id"] == str(task_id)
    assert second.json()["status"] == "queued"
    assert len(calls) == 2
    with app_db.engine.connect() as conn:
        status = conn.execute(
            text("SELECT status FROM erik_generation_task WHERE id = :id"),
            {"id": task_id},
        ).scalar_one()
    assert status == "queued"
