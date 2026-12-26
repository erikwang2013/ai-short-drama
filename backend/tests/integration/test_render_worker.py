# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Integration tests for the render.export worker and FFmpeg pipeline."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from fastapi.testclient import TestClient
from render_test_support import (
    audit_rows,
    insert_overlay,
    insert_upload,
    job_row,
    make_video,
    post_export,
    run_export_worker,
    seed_episode,
    storage_used,
    video_bytes,
)
from render_test_support import render_client as render_client
from render_test_support import sent_tasks as sent_tasks
from upload_test_support import S3_BUCKET, minio, put_object

from app.modules.v1.render import ffmpeg_pipeline


def test_worker_end_to_end_export(
    render_client: TestClient,
    app_db: ModuleType,
    sent_tasks: list[dict[str, Any]],
    tmp_path: Path,
) -> None:
    client = render_client
    ctx = seed_episode(client, "Worker")
    video_path = make_video(tmp_path, duration=0.4)
    upload = insert_upload(app_db, ctx, data=video_path.read_bytes())
    insert_overlay(
        app_db,
        ctx,
        text="你好世界",
        start_ms=0,
        end_ms=400,
        anchor="bottom_center",
        x="0.5",
        y="0.88",
    )
    insert_overlay(
        app_db,
        ctx,
        text="Hello Drama",
        start_ms=100,
        end_ms=350,
        anchor="top_right",
        x="0.95",
        y="0.05",
        font_size=36,
    )
    resp = post_export(
        client, ctx, {"source_upload_id": upload["id"], "platform": "douyin"}
    )
    assert resp.status_code == 202, resp.text
    job_id = resp.json()["id"]

    run_export_worker(job_id)

    row = job_row(app_db, job_id)
    assert row.status == "succeeded", row.error
    assert row.error is None
    assert row.output_url == (
        f"tenants/{ctx['tenant_id']}/projects/{ctx['project_id']}"
        f"/episodes/{ctx['episode_id']}/render/{job_id}/final.mp4"
    )
    assert row.started_at is not None and row.finished_at is not None
    assert isinstance(row.duration_ms, int) and row.duration_ms >= 0
    meta = row.render_meta
    assert meta["output_key"] == row.output_url
    assert meta["font"].endswith("NotoSansCJK-Regular.ttc")
    assert meta["platform"] == "douyin"
    assert meta["resolution"] == "1080p"
    assert meta["aspect_ratio"] == "9:16"
    assert (meta["width"], meta["height"]) == (1080, 1920)
    assert meta["fps"] == 30
    assert meta["start_frame"] is None and meta["end_frame"] is None
    assert meta["fit"] == "cover"
    assert meta["video_bitrate_kbps"] == 6000
    assert meta["burn_overlays"] is True
    assert meta["overlay_count"] == 2
    assert meta["include_ai_label"] is True
    assert meta["ai_label_text"] == "AI 生成"
    assert meta["duration_ms"] == row.duration_ms
    assert meta["tool"] == "ffmpeg"
    assert "T" in meta["generated_at"]

    head = minio().head_object(Bucket=S3_BUCKET, Key=row.output_url)
    output_size = int(head["ContentLength"])
    assert output_size > 0
    assert head["ContentType"] == "video/mp4"

    downloaded = tmp_path / "rendered.mp4"
    minio().download_file(S3_BUCKET, row.output_url, str(downloaded))
    info = ffmpeg_pipeline.probe_media(downloaded)
    assert (info.width, info.height) == (1080, 1920)
    assert info.has_audio is True
    assert info.fps == pytest.approx(30.0, abs=0.5)
    assert 0.25 <= info.duration_s <= 0.6
    assert info.size_bytes == output_size

    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            str(downloaded),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    tags = json.loads(probe.stdout)["format"].get("tags", {})
    assert tags["comment"] == (
        f"ai-short-drama render={job_id} platform=douyin content={job_id}"
    )

    succeeded = audit_rows(app_db, ctx["tenant_id"], "render.succeeded")
    assert len(succeeded) == 1
    assert str(succeeded[0].target_id) == job_id
    assert str(succeeded[0].actor_id) == ctx["user"]["id"]
    assert succeeded[0].meta == {
        "job_id": job_id,
        "episode_id": ctx["episode_id"],
        "platform": "douyin",
        "resolution": "1080p",
        "aspect_ratio": "9:16",
        "fps": 30,
        "width": 1080,
        "height": 1920,
        "duration_ms": row.duration_ms,
    }
    assert audit_rows(app_db, ctx["tenant_id"], "render.failed") == []
    assert storage_used(app_db, ctx["tenant_id"]) == output_size

    fetched = client.get(f"/api/v1/render-jobs/{job_id}", headers=ctx["hdrs"])
    assert fetched.status_code == 200
    assert fetched.json()["status"] == "succeeded"
    assert fetched.json()["output_url"] == row.output_url
    download = client.get(
        f"/api/v1/render-jobs/{job_id}/download",
        headers=ctx["hdrs"],
        follow_redirects=False,
    )
    assert download.status_code == 302
    assert row.output_url in download.headers["location"]

    # Already succeeded: a second worker delivery is a no-op.
    run_export_worker(job_id)
    again = job_row(app_db, job_id)
    assert again.status == "succeeded"
    assert again.output_url == row.output_url
    assert len(audit_rows(app_db, ctx["tenant_id"], "render.succeeded")) == 1


def test_worker_frame_trim_and_contain_fit(
    render_client: TestClient,
    app_db: ModuleType,
    sent_tasks: list[dict[str, Any]],
    tmp_path: Path,
) -> None:
    client = render_client
    ctx = seed_episode(client, "Trim")
    video_path = make_video(tmp_path, duration=0.6, width=160, height=120)
    upload = insert_upload(app_db, ctx, data=video_path.read_bytes())
    insert_overlay(app_db, ctx, text="裁剪", start_ms=0, end_ms=600)

    resp = post_export(
        client,
        ctx,
        {
            "source_upload_id": upload["id"],
            "platform": "instagram_feed",
            "start_frame": 6,
            "end_frame": 12,
            "fit": "contain",
            "include_ai_label": False,
        },
    )
    assert resp.status_code == 202, resp.text
    settings = resp.json()["params"]["settings"]
    assert (settings["width"], settings["height"]) == (1080, 1350)
    job_id = resp.json()["id"]

    run_export_worker(job_id)
    row = job_row(app_db, job_id)
    assert row.status == "succeeded", row.error
    meta = row.render_meta
    assert meta["start_frame"] == 6 and meta["end_frame"] == 12
    assert meta["fit"] == "contain"
    assert meta["include_ai_label"] is False
    assert meta["overlay_count"] == 1
    assert (meta["width"], meta["height"]) == (1080, 1350)

    downloaded = tmp_path / "trimmed.mp4"
    minio().download_file(S3_BUCKET, row.output_url, str(downloaded))
    info = ffmpeg_pipeline.probe_media(downloaded)
    assert (info.width, info.height) == (1080, 1350)
    assert 0.12 <= info.duration_s <= 0.35
    assert info.has_audio is True


def test_worker_failures_and_manual_retry(
    render_client: TestClient,
    app_db: ModuleType,
    sent_tasks: list[dict[str, Any]],
    tmp_path: Path,
) -> None:
    client = render_client
    ctx = seed_episode(client, "Failures")

    bad = insert_upload(app_db, ctx, data=b"not a real video")
    bad_resp = post_export(
        client,
        ctx,
        {
            "source_upload_id": bad["id"],
            "burn_overlays": False,
            "include_ai_label": False,
        },
    )
    assert bad_resp.status_code == 202, bad_resp.text
    bad_job = bad_resp.json()["id"]
    run_export_worker(bad_job)
    bad_row = job_row(app_db, bad_job)
    assert bad_row.status == "failed"
    assert bad_row.output_url is None
    assert bad_row.render_meta == {}
    assert bad_row.error is not None
    assert bad_row.error.startswith("probe_failed")
    assert len(bad_row.error) <= 500
    assert bad_row.finished_at is not None
    assert isinstance(bad_row.duration_ms, int)
    failed_audits = audit_rows(app_db, ctx["tenant_id"], "render.failed")
    assert len(failed_audits) == 1
    assert str(failed_audits[0].target_id) == bad_job
    assert failed_audits[0].meta == {
        "job_id": bad_job,
        "episode_id": ctx["episode_id"],
        "error_code": "probe_failed",
    }
    assert audit_rows(app_db, ctx["tenant_id"], "render.succeeded") == []
    assert storage_used(app_db, ctx["tenant_id"]) == 0
    not_ready = client.get(
        f"/api/v1/render-jobs/{bad_job}/download",
        headers=ctx["hdrs"],
        follow_redirects=False,
    )
    assert not_ready.status_code == 409

    missing = insert_upload(app_db, ctx, upload_in_minio=False)
    missing_resp = post_export(
        client, ctx, {"source_upload_id": missing["id"]}
    )
    assert missing_resp.status_code == 202, missing_resp.text
    missing_job = missing_resp.json()["id"]
    run_export_worker(missing_job)
    missing_row = job_row(app_db, missing_job)
    assert missing_row.status == "failed"
    assert missing_row.error is not None
    assert missing_row.error.startswith("source_missing")
    failed_audits = audit_rows(app_db, ctx["tenant_id"], "render.failed")
    assert len(failed_audits) == 2
    assert failed_audits[1].meta["error_code"] == "source_missing"

    # A failed job can be retried once the source object is available.
    put_object(
        missing["storage_key"],
        video_bytes(tmp_path, name="retry.mp4", duration=0.3),
        "video/mp4",
    )
    run_export_worker(missing_job)
    retried = job_row(app_db, missing_job)
    assert retried.status == "succeeded", retried.error
    assert retried.error is None
    assert retried.output_url and retried.output_url.endswith("/final.mp4")
    assert len(audit_rows(app_db, ctx["tenant_id"], "render.succeeded")) == 1
    assert len(audit_rows(app_db, ctx["tenant_id"], "render.failed")) == 2


def test_worker_contains_unexpected_exception(
    render_client: TestClient,
    app_db: ModuleType,
    sent_tasks: list[dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    client = render_client
    ctx = seed_episode(client, "Contain")
    upload = insert_upload(app_db, ctx, data=video_bytes(tmp_path, duration=0.3))
    resp = post_export(
        client,
        ctx,
        {
            "source_upload_id": upload["id"],
            "burn_overlays": False,
            "include_ai_label": False,
        },
    )
    assert resp.status_code == 202, resp.text
    job_id = resp.json()["id"]

    def explode(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("secret /tmp/internal-path detail")

    monkeypatch.setattr(ffmpeg_pipeline, "run_ffmpeg", explode)
    run_export_worker(job_id)
    row = job_row(app_db, job_id)
    assert row.status == "failed"
    assert row.error == "internal: Unexpected worker error"
    assert "/tmp" not in row.error and "secret" not in row.error
    failed = audit_rows(app_db, ctx["tenant_id"], "render.failed")
    assert len(failed) == 1
    assert failed[0].meta["error_code"] == "internal"
