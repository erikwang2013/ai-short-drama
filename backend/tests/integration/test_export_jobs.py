# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Integration tests for export presets, export jobs, download and render worker."""

from __future__ import annotations

import json
import subprocess
import uuid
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
)
from render_test_support import render_client as render_client
from render_test_support import sent_tasks as sent_tasks
from sqlalchemy import text
from upload_test_support import (
    S3_BUCKET,
    headers,
    member,
    minio,
    owner_team,
    put_object,
    rows,
)

from app.modules.v1.render import ffmpeg_pipeline

JOB_KEYS = {
    "id",
    "episode_id",
    "status",
    "params",
    "output_url",
    "error",
    "duration_ms",
    "render_meta",
    "created_at",
    "started_at",
    "finished_at",
}


def _video_bytes(tmp_path: Path, **kwargs: Any) -> bytes:
    return make_video(tmp_path, **kwargs).read_bytes()


def test_render_options_endpoints(render_client: TestClient) -> None:
    client = render_client
    _user, tokens, team_id = owner_team(client, "Options")
    hdrs = headers(tokens, team_id)

    assert client.get("/api/v1/render/platforms").status_code == 401
    assert client.get("/api/v1/render/presets").status_code == 401

    platforms = client.get("/api/v1/render/platforms", headers=hdrs)
    assert platforms.status_code == 200, platforms.text
    items = platforms.json()
    assert len(items) >= 20
    by_id = {item["id"]: item for item in items}
    assert {"douyin", "youtube", "instagram_feed", "pinterest"} <= set(by_id)
    assert by_id["douyin"]["recommended"] == {
        "aspect_ratio": "9:16",
        "resolution": "1080p",
        "fps": 30,
        "fit": "cover",
    }

    domestic = client.get(
        "/api/v1/render/platforms?region=domestic", headers=hdrs
    )
    assert domestic.status_code == 200
    assert len(domestic.json()) == 10
    assert all(item["region"] == "domestic" for item in domestic.json())

    social = client.get(
        "/api/v1/render/platforms?category=social", headers=hdrs
    )
    assert social.status_code == 200
    assert social.json()
    assert all(item["category"] == "social" for item in social.json())

    combined = client.get(
        "/api/v1/render/platforms?region=international&category=short_video",
        headers=hdrs,
    )
    assert combined.status_code == 200
    assert {item["id"] for item in combined.json()} == {
        "youtube_shorts",
        "tiktok",
        "instagram_reels",
    }

    for query in ("region=global", "category=video"):
        bad = client.get(f"/api/v1/render/platforms?{query}", headers=hdrs)
        assert bad.status_code == 422, bad.text
        assert bad.json()["code"] == "VALIDATION_ERROR"

    presets = client.get("/api/v1/render/presets", headers=hdrs)
    assert presets.status_code == 200, presets.text
    body = presets.json()
    assert set(body) == {
        "resolutions",
        "aspect_ratios",
        "fps_options",
        "fit_modes",
        "platforms",
        "overlay_defaults",
        "frame_adjustment",
    }
    assert [item["id"] for item in body["resolutions"]] == [
        "1080p",
        "2k",
        "4k",
        "5k",
        "8k",
    ]
    assert len(body["aspect_ratios"]) == 7
    assert body["fps_options"] == [24, 25, 30, 50, 60]
    assert body["fit_modes"] == ["cover", "contain"]
    assert body["overlay_defaults"]["anchor"] == "bottom_center"
    assert body["frame_adjustment"]["fields"] == ["fps", "start_frame", "end_frame"]


def test_create_export_with_platform_defaults(
    render_client: TestClient,
    app_db: ModuleType,
    sent_tasks: list[dict[str, Any]],
    tmp_path: Path,
) -> None:
    client = render_client
    ctx = seed_episode(client, "Defaults")
    data = _video_bytes(tmp_path)
    upload = insert_upload(app_db, ctx, data=data)
    insert_overlay(
        app_db,
        ctx,
        text="第二句",
        start_ms=500,
        end_ms=1200,
        x="0.25",
        y="0.7",
        anchor="top_left",
        font_size=40,
        segment_index=2,
        source="asr",
        confidence="0.9",
        language="zh",
    )
    insert_overlay(app_db, ctx, text="第一句", start_ms=0, end_ms=500)
    insert_overlay(
        app_db,
        ctx,
        text="同帧",
        start_ms=0,
        end_ms=400,
        segment_index=1,
    )

    resp = post_export(
        client, ctx, {"source_upload_id": upload["id"], "platform": "douyin"}
    )
    assert resp.status_code == 202, resp.text
    body = resp.json()
    assert set(body) == JOB_KEYS
    assert body["status"] == "queued"
    assert body["episode_id"] == ctx["episode_id"]
    assert body["output_url"] is None
    assert body["error"] is None
    assert body["duration_ms"] is None
    assert body["render_meta"] == {}
    assert body["started_at"] is None and body["finished_at"] is None
    assert body["created_at"]

    params = body["params"]
    assert params["source"] == {
        "upload_id": upload["id"],
        "storage_key": upload["storage_key"],
        "content_type": "video/mp4",
        "size_bytes": len(data),
        "filename": "source.mp4",
    }
    assert params["settings"] == {
        "platform": "douyin",
        "resolution": "1080p",
        "aspect_ratio": "9:16",
        "width": 1080,
        "height": 1920,
        "fps": 30,
        "start_frame": None,
        "end_frame": None,
        "fit": "cover",
        "video_bitrate_kbps": 6000,
        "burn_overlays": True,
        "include_ai_label": True,
        "ai_label_text": "AI 生成",
    }
    overlays = params["overlays"]
    assert [item["text"] for item in overlays] == ["同帧", "第一句", "第二句"]
    assert [item["segment_index"] for item in overlays] == [1, None, 2]
    first = overlays[0]
    assert set(first) == {
        "id",
        "text",
        "start_ms",
        "end_ms",
        "x",
        "y",
        "anchor",
        "font_size",
        "font_color",
        "background_color",
        "background_opacity",
        "source",
        "confidence",
        "language",
        "segment_index",
    }
    assert first["x"] == 0.5 and first["y"] == 0.88
    assert first["background_opacity"] == 0.55
    assert overlays[1]["confidence"] is None
    second = overlays[2]
    assert second["x"] == 0.25 and second["anchor"] == "top_left"
    assert second["confidence"] == 0.9 and second["source"] == "asr"
    assert second["language"] == "zh"

    row = job_row(app_db, body["id"])
    assert row.status == "queued"
    assert str(row.project_id) == ctx["project_id"]
    assert str(row.episode_id) == ctx["episode_id"]
    assert str(row.created_by) == ctx["user"]["id"]
    assert row.params == params
    assert row.render_meta == {}
    assert row.output_url is None

    audits = audit_rows(app_db, ctx["tenant_id"], "render.export_requested")
    assert len(audits) == 1
    assert str(audits[0].actor_id) == ctx["user"]["id"]
    assert audits[0].target_type == "render_job"
    assert str(audits[0].target_id) == body["id"]
    assert audits[0].meta == {
        "job_id": body["id"],
        "episode_id": ctx["episode_id"],
        "platform": "douyin",
        "resolution": "1080p",
        "aspect_ratio": "9:16",
        "fps": 30,
        "width": 1080,
        "height": 1920,
        "overlay_count": 3,
    }
    assert sent_tasks == [
        {"name": "render.export", "args": [body["id"]], "queue": "render"}
    ]

    fetched = client.get(f"/api/v1/render-jobs/{body['id']}", headers=ctx["hdrs"])
    assert fetched.status_code == 200
    assert fetched.json() == body

    listed = client.get(
        f"/api/v1/episodes/{ctx['episode_id']}/export-jobs", headers=ctx["hdrs"]
    )
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [body["id"]]

    not_ready = client.get(
        f"/api/v1/render-jobs/{body['id']}/download",
        headers=ctx["hdrs"],
        follow_redirects=False,
    )
    assert not_ready.status_code == 409, not_ready.text
    assert not_ready.json()["code"] == "RENDER_NOT_READY"


def test_create_export_overrides_aliases_and_fallbacks(
    render_client: TestClient,
    app_db: ModuleType,
    sent_tasks: list[dict[str, Any]],
    tmp_path: Path,
) -> None:
    client = render_client
    ctx = seed_episode(client, "Overrides")
    upload = insert_upload(app_db, ctx, data=_video_bytes(tmp_path))

    resp = post_export(
        client,
        ctx,
        {
            "source_upload_id": upload["id"],
            "platform": "youtube",
            "resolution": "4K",
            "aspect_ratio": "16:9",
            "fps": 60,
            "start_frame": 5,
            "end_frame": 20,
            "fit": "contain",
            "video_bitrate_kbps": 12000,
            "burn_overlays": False,
            "include_ai_label": False,
            "ai_label_text": "  自定义标签  ",
        },
    )
    assert resp.status_code == 202, resp.text
    settings = resp.json()["params"]["settings"]
    assert settings == {
        "platform": "youtube",
        "resolution": "4k",
        "aspect_ratio": "16:9",
        "width": 3840,
        "height": 2160,
        "fps": 60,
        "start_frame": 5,
        "end_frame": 20,
        "fit": "contain",
        "video_bitrate_kbps": 12000,
        "burn_overlays": False,
        "include_ai_label": False,
        "ai_label_text": "自定义标签",
    }

    alias = post_export(
        client,
        ctx,
        {
            "source_upload_id": upload["id"],
            "resolution": "1080",
            "end_frame": 12,
        },
    )
    assert alias.status_code == 202, alias.text
    alias_settings = alias.json()["params"]["settings"]
    assert alias_settings == {
        "platform": None,
        "resolution": "1080p",
        "aspect_ratio": "9:16",
        "width": 1080,
        "height": 1920,
        "fps": 30,
        "start_frame": 0,
        "end_frame": 12,
        "fit": "cover",
        "video_bitrate_kbps": None,
        "burn_overlays": True,
        "include_ai_label": True,
        "ai_label_text": "AI 生成",
    }
    assert alias.json()["params"]["overlays"] == []

    bilibili = post_export(
        client, ctx, {"source_upload_id": upload["id"], "platform": "bilibili"}
    )
    assert bilibili.status_code == 202, bilibili.text
    bili_settings = bilibili.json()["params"]["settings"]
    assert (
        bili_settings["resolution"],
        bili_settings["aspect_ratio"],
        bili_settings["width"],
        bili_settings["height"],
        bili_settings["fps"],
        bili_settings["fit"],
        bili_settings["video_bitrate_kbps"],
    ) == ("1080p", "16:9", 1920, 1080, 30, "cover", 8000)

    assert len(sent_tasks) == 3


@pytest.mark.parametrize(
    "overrides",
    [
        {"platform": "unknown"},
        {"platform": "Douyin"},
        {"resolution": "720p"},
        {"aspect_ratio": "2:3"},
        {"fps": 0},
        {"fps": 121},
        {"start_frame": -1},
        {"end_frame": 0},
        {"start_frame": 10, "end_frame": 5},
        {"fit": "stretch"},
        {"video_bitrate_kbps": 50},
        {"video_bitrate_kbps": 300000},
        {"ai_label_text": "   "},
        {"ai_label_text": "x" * 101},
        {"unexpected": True},
    ],
)
def test_create_export_rejects_invalid_fields(
    render_client: TestClient,
    sent_tasks: list[dict[str, Any]],
    overrides: dict[str, Any],
) -> None:
    client = render_client
    ctx = seed_episode(client, "Invalid")
    resp = post_export(
        client,
        ctx,
        {"source_upload_id": str(uuid.uuid4()), **overrides},
    )
    assert resp.status_code == 422, resp.text
    assert resp.json()["code"] == "VALIDATION_ERROR"
    assert sent_tasks == []


def test_create_export_validates_upload_episode_and_permissions(
    render_client: TestClient,
    app_db: ModuleType,
    sent_tasks: list[dict[str, Any]],
    tmp_path: Path,
) -> None:
    client = render_client
    ctx = seed_episode(client, "Checks")
    data = _video_bytes(tmp_path)
    upload = insert_upload(app_db, ctx, data=data)

    missing = post_export(
        client, ctx, {"source_upload_id": str(uuid.uuid4())}
    )
    assert missing.status_code == 404 and missing.json()["code"] == "NOT_FOUND"

    pending = insert_upload(app_db, ctx, status="pending")
    resp = post_export(client, ctx, {"source_upload_id": pending["id"]})
    assert resp.status_code == 409, resp.text
    assert resp.json()["code"] == "UPLOAD_NOT_READY"

    not_video = insert_upload(
        app_db,
        ctx,
        purpose="asset_ref",
        content_type="image/png",
        data=b"png",
    )
    resp = post_export(client, ctx, {"source_upload_id": not_video["id"]})
    assert resp.status_code == 422, resp.text
    assert resp.json()["code"] == "VALIDATION_ERROR"

    bad_type = insert_upload(
        app_db, ctx, purpose="video", content_type="application/pdf", data=b"pdf"
    )
    resp = post_export(client, ctx, {"source_upload_id": bad_type["id"]})
    assert resp.status_code == 422, resp.text
    assert resp.json()["code"] == "VALIDATION_ERROR"

    other_user, other_tokens, other_tenant = owner_team(client, "Other")
    other_ctx = {
        "user": other_user,
        "tenant_id": other_tenant,
        "project_id": None,
        "episode_id": None,
    }
    other_upload = insert_upload(app_db, other_ctx, data=b"x", upload_in_minio=False)
    resp = post_export(client, ctx, {"source_upload_id": other_upload["id"]})
    assert resp.status_code == 404, resp.text
    assert resp.json()["code"] == "NOT_FOUND"

    missing_episode = client.post(
        f"/api/v1/episodes/{uuid.uuid4()}/exports",
        json={"source_upload_id": upload["id"]},
        headers=ctx["hdrs"],
    )
    assert missing_episode.status_code == 404, missing_episode.text
    assert missing_episode.json()["code"] == "NOT_FOUND"

    other_hdrs = headers(other_tokens, other_tenant)
    other_valid = insert_upload(app_db, other_ctx, data=b"x", upload_in_minio=False)
    cross_tenant = client.post(
        f"/api/v1/episodes/{ctx['episode_id']}/exports",
        json={"source_upload_id": other_valid["id"]},
        headers=other_hdrs,
    )
    assert cross_tenant.status_code == 404, cross_tenant.text
    assert cross_tenant.json()["code"] == "NOT_FOUND"

    _viewer, viewer_tokens = member(client, app_db, ctx["tenant_id"], "viewer")
    forbidden = client.post(
        f"/api/v1/episodes/{ctx['episode_id']}/exports",
        json={"source_upload_id": upload["id"]},
        headers=headers(viewer_tokens, ctx["tenant_id"]),
    )
    assert forbidden.status_code == 403, forbidden.text
    assert forbidden.json()["code"] == "FORBIDDEN"

    anon = client.post(
        f"/api/v1/episodes/{ctx['episode_id']}/exports",
        json={"source_upload_id": upload["id"]},
    )
    assert anon.status_code == 401
    assert sent_tasks == []
    audits = audit_rows(app_db, ctx["tenant_id"], "render.export_requested")
    assert audits == []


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
    upload = insert_upload(app_db, ctx, data=_video_bytes(tmp_path))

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
    upload = insert_upload(app_db, ctx, data=_video_bytes(tmp_path))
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
        _video_bytes(tmp_path, name="retry.mp4", duration=0.3),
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
    upload = insert_upload(app_db, ctx, data=_video_bytes(tmp_path, duration=0.3))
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
