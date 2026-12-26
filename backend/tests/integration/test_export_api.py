# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Integration tests for render options and export job creation API."""

from __future__ import annotations

import uuid
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from fastapi.testclient import TestClient
from render_test_support import (
    JOB_KEYS,
    audit_rows,
    insert_overlay,
    insert_upload,
    job_row,
    post_export,
    seed_episode,
    video_bytes,
)
from render_test_support import render_client as render_client
from render_test_support import sent_tasks as sent_tasks
from upload_test_support import headers, member, owner_team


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
    data = video_bytes(tmp_path)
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
    upload = insert_upload(app_db, ctx, data=video_bytes(tmp_path))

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
    data = video_bytes(tmp_path)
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
