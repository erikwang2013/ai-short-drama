# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Shared helpers and fixtures for video export integration tests."""

from __future__ import annotations

import os
import subprocess
import uuid
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from upload_test_support import (
    ENV,
    _cleanup,
    _clear_redis_keys,
    ensure_bucket,
    headers,
    owner_team,
    put_object,
    rows,
)

from app.core.config import get_settings
from app.main import create_app


@pytest.fixture()
def render_client(pg_url: str, app_db: ModuleType) -> Iterator[TestClient]:
    saved = {key: os.environ.get(key) for key in ENV}
    os.environ.update(ENV)
    get_settings.cache_clear()
    ensure_bucket()
    _clear_redis_keys()
    client = TestClient(create_app())
    try:
        yield client
    finally:
        _cleanup(app_db)
        _clear_redis_keys()
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        get_settings.cache_clear()


@pytest.fixture()
def sent_tasks(
    render_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> list[dict[str, Any]]:
    from app.workers.celery_app import celery_app

    calls: list[dict[str, Any]] = []

    def _send_task(
        name: str,
        args: list[Any] | None = None,
        kwargs: dict[str, Any] | None = None,
        queue: str | None = None,
        **options: Any,
    ) -> None:
        calls.append({"name": name, "args": args or [], "queue": queue})

    monkeypatch.setattr(celery_app, "send_task", _send_task)
    return calls


def make_video(
    tmp_path: Path,
    *,
    name: str = "source.mp4",
    duration: float = 0.4,
    width: int = 160,
    height: int = 120,
    fps: int = 30,
    audio: bool = True,
) -> Path:
    """Generate a tiny synthetic MP4 with ffmpeg (real codec + optional sine audio)."""
    path = tmp_path / name
    args = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"color=c=blue:s={width}x{height}:r={fps}:d={duration}",
    ]
    if audio:
        args += [
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=440:sample_rate=48000:duration={duration}",
        ]
    args += ["-c:v", "libx264", "-pix_fmt", "yuv420p"]
    if audio:
        args += ["-c:a", "aac", "-shortest"]
    else:
        args += ["-an"]
    args.append(str(path))
    subprocess.run(args, check=True, capture_output=True, text=True)
    return path


def seed_episode(client: TestClient, suffix: str = "Export") -> dict[str, Any]:
    user, tokens, team_id = owner_team(client, suffix)
    hdrs = headers(tokens, team_id)
    project_resp = client.post(
        "/api/v1/projects", json={"name": f"{suffix} Project"}, headers=hdrs
    )
    assert project_resp.status_code == 201, project_resp.text
    project = project_resp.json()
    episode_resp = client.post(
        f"/api/v1/projects/{project['id']}/episodes",
        json={"order_no": 1, "title": "第一集"},
        headers=hdrs,
    )
    assert episode_resp.status_code == 201, episode_resp.text
    episode = episode_resp.json()
    return {
        "user": user,
        "tokens": tokens,
        "tenant_id": team_id,
        "hdrs": hdrs,
        "project_id": project["id"],
        "episode_id": episode["id"],
    }


def insert_upload(
    app_db: ModuleType,
    ctx: dict[str, Any],
    *,
    status: str = "ready",
    purpose: str = "video",
    content_type: str = "video/mp4",
    data: bytes | None = None,
    key: str | None = None,
    filename: str = "source.mp4",
    tenant_id: str | None = None,
    upload_in_minio: bool = True,
) -> dict[str, Any]:
    tid = tenant_id or ctx["tenant_id"]
    storage_key = key or f"tenants/{tid}/src/{uuid.uuid4().hex}.mp4"
    size_bytes = len(data) if data is not None else 1234
    with app_db.engine.begin() as conn:
        upload_id = conn.execute(
            text(
                "INSERT INTO erik_upload (tenant_id, storage_key, filename, content_type, "
                "size_bytes, purpose, status, created_by) "
                "VALUES (:tid, :key, :fn, :ct, :size, :purpose, :status, :uid) "
                "RETURNING id"
            ),
            {
                "tid": tid,
                "key": storage_key,
                "fn": filename,
                "ct": content_type,
                "size": size_bytes,
                "purpose": purpose,
                "status": status,
                "uid": ctx["user"]["id"],
            },
        ).scalar_one()
    if upload_in_minio and data is not None:
        put_object(storage_key, data, content_type)
    return {"id": str(upload_id), "storage_key": storage_key}


def insert_overlay(app_db: ModuleType, ctx: dict[str, Any], **overrides: Any) -> str:
    values: dict[str, Any] = {
        "tenant_id": ctx["tenant_id"],
        "project_id": ctx["project_id"],
        "episode_id": ctx["episode_id"],
        "source": "manual",
        "text": "字幕文本",
        "start_ms": 0,
        "end_ms": 500,
        "x": "0.5",
        "y": "0.88",
        "anchor": "bottom_center",
        "font_size": 48,
        "font_color": "#FFFFFF",
        "background_color": "#000000",
        "background_opacity": "0.55",
        "confidence": None,
        "language": None,
        "segment_index": None,
        "created_by": ctx["user"]["id"],
    }
    values.update(overrides)
    with app_db.engine.begin() as conn:
        overlay_id = conn.execute(
            text(
                "INSERT INTO erik_video_text_overlay (tenant_id, project_id, episode_id, "
                "source, text, start_ms, end_ms, x, y, anchor, font_size, font_color, "
                "background_color, background_opacity, confidence, language, "
                "segment_index, created_by) VALUES (:tenant_id, :project_id, :episode_id, "
                ":source, :text, :start_ms, :end_ms, :x, :y, :anchor, :font_size, "
                ":font_color, :background_color, :background_opacity, :confidence, "
                ":language, :segment_index, :created_by) RETURNING id"
            ),
            values,
        ).scalar_one()
    return str(overlay_id)


def post_export(
    client: TestClient, ctx: dict[str, Any], payload: dict[str, Any]
) -> Any:
    return client.post(
        f"/api/v1/episodes/{ctx['episode_id']}/exports",
        json=payload,
        headers=ctx["hdrs"],
    )


def job_row(app_db: ModuleType, job_id: str) -> Any:
    found = rows(
        app_db,
        "SELECT id, tenant_id, project_id, episode_id, params, render_meta, status, "
        "output_url, error, duration_ms, created_by, started_at, finished_at, created_at "
        "FROM erik_render_job WHERE id = :id",
        id=job_id,
    )
    assert len(found) == 1
    return found[0]


def audit_rows(app_db: ModuleType, tenant_id: str, action: str) -> list[Any]:
    return rows(
        app_db,
        "SELECT action, actor_id, target_type, target_id, meta FROM erik_audit_log "
        "WHERE tenant_id = :t AND action = :a ORDER BY id",
        t=tenant_id,
        a=action,
    )


def run_export_worker(job_id: str) -> None:
    from app.workers.tasks.render import export_video

    export_video(job_id)


def storage_used(app_db: ModuleType, tenant_id: str) -> int:
    value = rows(
        app_db,
        "SELECT used FROM erik_quota_usage WHERE tenant_id = :t "
        "AND metric = 'storage_bytes' AND period_start = '1970-01-01'",
        t=tenant_id,
    )
    return int(value[0].used) if value else 0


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


def video_bytes(tmp_path: Path, **kwargs: Any) -> bytes:
    return make_video(tmp_path, **kwargs).read_bytes()
