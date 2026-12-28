# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Shared fixtures and helpers for text-overlay and ASR caption integration tests."""

from __future__ import annotations

import functools
import subprocess
import tempfile
import uuid
from collections.abc import Iterator
from datetime import datetime, timezone
from decimal import Decimal
from types import ModuleType
from typing import Any

import pytest
from fastapi.testclient import TestClient
from project_test_support import (
    assert_clean,
    audits,
    expect,
    headers,
    owner_team,
    project,
)
from redis import Redis
from script_test_support import fetch_all, fetch_one
from sqlalchemy import text
from storyboard_test_support import make_episode
from upload_test_support import REDIS_DB15, put_object

CAP_PREFIX = "cap-"
DEFAULT_SEGMENTS = [
    {"start_ms": 0, "end_ms": 1200, "text": "第一句字幕", "confidence": 0.91},
    {"start_ms": 1200, "end_ms": 2500, "text": "第二句字幕", "confidence": 0.87},
]
JOB_KEYS = {
    "id",
    "status",
    "error_code",
    "error",
    "language",
    "overlay_count",
    "created_at",
    "started_at",
    "finished_at",
}


def _clear_route_cache() -> None:
    client = Redis.from_url(REDIS_DB15, decode_responses=True)
    try:
        keys = list(client.scan_iter(match="routes:*"))
        if keys:
            client.delete(*keys)
    finally:
        client.close()


@pytest.fixture()
def captions_client(
    request: pytest.FixtureRequest, app_db: ModuleType
) -> Iterator[TestClient]:
    client: TestClient = request.getfixturevalue("upload_client")
    _clear_route_cache()
    try:
        yield client
    finally:
        _clear_route_cache()
        with app_db.engine.begin() as conn:
            conn.execute(
                text("DELETE FROM erik_provider WHERE code LIKE :p"),
                {"p": f"{CAP_PREFIX}%"},
            )


@pytest.fixture()
def sent_tasks(
    captions_client: TestClient, monkeypatch: pytest.MonkeyPatch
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


def seed_asr_route(
    app_db: ModuleType,
    tenant_id: str,
    *,
    config: dict[str, Any] | None = None,
    segments: list[dict[str, Any]] | None = None,
    priority: int = 10,
    model_key: str = "cap-asr",
    unit_price: str = "0",
    credit_rate: str = "0",
) -> dict[str, str]:
    from app.core.db import with_tenant
    from app.modules.v1.generation.models import (
        ModelPrice,
        ModelRoute,
        Provider,
        ProviderModel,
    )

    merged_config: dict[str, Any] = {"timeout_s": 5}
    if config:
        merged_config.update(config)
    if segments is not None:
        merged_config["mock_segments"] = segments
    tid = uuid.UUID(tenant_id)
    with with_tenant(tid) as session:
        provider = Provider(
            code=f"{CAP_PREFIX}{uuid.uuid4().hex[:12]}",
            name="Captions ASR",
            adapter="asr_mock",
            base_url="https://asr.example.invalid/v1",
            credential_ref="env:ASR_API_KEY",
            config=merged_config,
        )
        session.add(provider)
        session.flush()
        model = ProviderModel(
            provider_id=provider.id,
            model_key=model_key,
            display_name="Captions ASR",
            kind="asr",
            capabilities={"languages": ["zh", "en"]},
            defaults={},
        )
        session.add(model)
        session.flush()
        session.add(
            ModelPrice(
                provider_model_id=model.id,
                unit="request",
                unit_price=Decimal(unit_price),
                credit_rate=Decimal(credit_rate),
                currency="CNY",
                effective_from=datetime(2020, 1, 1, tzinfo=timezone.utc),
            )
        )
        session.add(
            ModelRoute(
                tenant_id=tid,
                kind="asr",
                purpose="captions",
                provider_model_id=model.id,
                params={},
                priority=priority,
                enabled=True,
            )
        )
        return {
            "provider_id": str(provider.id),
            "provider_code": provider.code,
            "model_id": str(model.id),
            "model_key": model.model_key,
        }


def seed_episode(
    client: TestClient,
    app_db: ModuleType,
    *,
    suffix: str = "CAP",
    seed_route: bool = True,
    route_config: dict[str, Any] | None = None,
    route_segments: list[dict[str, Any]] | None = None,
    balance: str = "100.00",
    **route_kwargs: Any,
) -> dict[str, Any]:
    owner, tokens, team_id = owner_team(client, suffix)
    hdrs = headers(tokens, team_id)
    pid = project(client, hdrs, f"{suffix} Drama")["id"]
    ep = make_episode(client, hdrs, pid, title="Episode 1")
    route = (
        seed_asr_route(
            app_db,
            team_id,
            config=route_config,
            segments=route_segments,
            **route_kwargs,
        )
        if seed_route
        else None
    )
    with app_db.engine.begin() as conn:
        conn.execute(
            text("UPDATE erik_billing_account SET credit_balance = :b WHERE tenant_id = :t"),
            {"b": Decimal(balance), "t": team_id},
        )
    return {
        "owner": owner,
        "tokens": tokens,
        "team_id": team_id,
        "hdrs": hdrs,
        "project_id": pid,
        "episode_id": ep["id"],
        "route": route,
    }


def add_project_member(
    client: TestClient,
    fx: dict[str, Any],
    user_id: str,
    role: str,
) -> None:
    resp = client.post(
        f"/api/v1/projects/{fx['project_id']}/members",
        json={"user_id": user_id, "role": role},
        headers=fx["hdrs"],
    )
    assert resp.status_code == 201, resp.text


def make_upload(
    app_db: ModuleType,
    fx: dict[str, Any],
    *,
    status: str = "ready",
    purpose: str = "video",
    content_type: str = "video/mp4",
    filename: str = "clip.mp4",
    size_bytes: int = 2048,
    put_object_to_storage: bool = False,
) -> dict[str, Any]:
    key = f"tenants/{fx['team_id']}/uploads/{uuid.uuid4().hex}.mp4"
    with app_db.engine.begin() as conn:
        upload_id = conn.execute(
            text(
                "INSERT INTO erik_upload (tenant_id, storage_key, filename, content_type, "
                "size_bytes, purpose, status, created_by) VALUES (:t, :k, :f, :c, :s, :p, :st, :u) "
                "RETURNING id"
            ),
            {
                "t": fx["team_id"],
                "k": key,
                "f": filename,
                "c": content_type,
                "s": size_bytes,
                "p": purpose,
                "st": status,
                "u": fx["owner"]["id"],
            },
        ).scalar_one()
    if put_object_to_storage:
        put_object(key, tiny_mp4(), content_type)
    return {"id": str(upload_id), "storage_key": key}


@functools.lru_cache(maxsize=1)
def tiny_mp4() -> bytes:
    with tempfile.TemporaryDirectory() as tmp:
        out = f"{tmp}/clip.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=440:duration=0.4",
                "-f",
                "lavfi",
                "-i",
                "color=c=black:s=16x16:r=5:d=0.4",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-shortest",
                "-movflags",
                "+faststart",
                out,
            ],
            check=True,
            capture_output=True,
            timeout=30,
        )
        with open(out, "rb") as fh:
            data = fh.read()
    assert data
    return data


def transcribe(
    client: TestClient,
    fx: dict[str, Any],
    upload_id: str,
    *,
    hdrs: dict[str, str] | None = None,
    language: str | None = None,
    replace_existing: bool = True,
    idem: str | None = None,
    extra: dict[str, Any] | None = None,
) -> Any:
    body: dict[str, Any] = {
        "upload_id": upload_id,
        "replace_existing": replace_existing,
    }
    if language is not None:
        body["language"] = language
    if extra:
        body.update(extra)
    request_headers = dict(hdrs if hdrs is not None else fx["hdrs"])
    if idem is not None:
        request_headers["Idempotency-Key"] = idem
    return client.post(
        f"/api/v1/episodes/{fx['episode_id']}/captions/transcribe",
        json=body,
        headers=request_headers,
    )


def run_caption_worker(task_id: str) -> None:
    from app.workers.tasks.captions import run_transcribe_task

    run_transcribe_task(uuid.UUID(str(task_id)))


def overlays(app_db: ModuleType, episode_id: str) -> list[dict[str, Any]]:
    return fetch_all(
        app_db,
        "SELECT * FROM erik_video_text_overlay WHERE episode_id = :e "
        "ORDER BY start_ms, segment_index NULLS LAST, created_at, id",
        e=episode_id,
    )


def overlay_language(app_db: ModuleType, task_id: str) -> str | None:
    row = fetch_one(
        app_db, "SELECT output FROM erik_generation_task WHERE id = :id", id=task_id
    )
    assert row is not None
    output = row["output"] if isinstance(row["output"], dict) else {}
    language = output.get("language")
    return language if isinstance(language, str) else None


def run_job(
    client: TestClient,
    app_db: ModuleType,
    fx: dict[str, Any],
    upload_id: str,
    *,
    language: str | None = None,
    replace: bool = True,
) -> tuple[str, dict[str, Any]]:
    resp = transcribe(
        client, fx, upload_id, language=language, replace_existing=replace
    )
    expect(resp, 202)
    task_id = resp.json()["task_id"]
    run_caption_worker(task_id)
    task = fetch_one(
        app_db, "SELECT * FROM erik_generation_task WHERE id = :id", id=task_id
    )
    assert task is not None
    return task_id, task


def _patch_asr(monkeypatch: pytest.MonkeyPatch, handler: Any) -> None:
    from app.providers.adapters.mock import MockAsrAdapter
    from app.providers.registry import ADAPTERS

    class _Adapter(MockAsrAdapter):
        def transcribe(self, req: Any) -> Any:
            return handler(self.runtime, req)

    monkeypatch.setitem(ADAPTERS, "asr_mock", _Adapter)


def patch_asr(monkeypatch: pytest.MonkeyPatch, handler: Any) -> None:
    _patch_asr(monkeypatch, handler)


def patch_asr_error(monkeypatch: pytest.MonkeyPatch, exc: Exception) -> None:
    def handler(runtime: Any, req: Any) -> Any:
        raise exc

    _patch_asr(monkeypatch, handler)


def patch_asr_result(monkeypatch: pytest.MonkeyPatch, content: bytes | str) -> None:
    from app.providers.base import ProviderResult

    _patch_asr(monkeypatch, lambda runtime, req: ProviderResult(content=content))


def patch_asr_transient_fallback(
    monkeypatch: pytest.MonkeyPatch,
    failing_model_key: str,
    message: str = "upstream 503",
) -> None:
    from app.providers.adapters.mock import MockAsrAdapter
    from app.providers.base import ProviderError

    def handler(runtime: Any, req: Any) -> Any:
        if runtime.model_key == failing_model_key:
            raise ProviderError("transient", message)
        return MockAsrAdapter(runtime).transcribe(req)

    _patch_asr(monkeypatch, handler)


def assert_failed_audit(
    app_db: ModuleType, fx: dict[str, Any], task_id: str, error_code: str
) -> None:
    failed = audits(app_db, fx["team_id"], "captions.failed")
    assert len(failed) == 1
    assert failed[0].meta == {
        "task_id": task_id,
        "episode_id": fx["episode_id"],
        "error_code": error_code,
    }
    assert_clean(failed[0].meta)


def assert_job_failed(task: dict[str, Any], error_code: str, error: str) -> None:
    assert (task["status"], task["error_code"], task["error"]) == (
        "failed",
        error_code,
        error,
    )
    assert task["finished_at"] is not None


def assert_default_asr_overlay(
    row: dict[str, Any], fx: dict[str, Any], index: int
) -> None:
    assert (row["segment_index"], row["language"]) == (index, "zh")
    assert str(row["created_by"]) == fx["owner"]["id"]
    assert str(row["project_id"]) == fx["project_id"]
    assert (row["anchor"], row["font_size"]) == ("bottom_center", 48)
    assert (row["font_color"], row["background_color"]) == ("#FFFFFF", "#000000")
    assert (float(row["x"]), float(row["y"])) == (0.5, 0.88)
    assert float(row["background_opacity"]) == 0.55


def caption_jobs(
    client: TestClient,
    fx: dict[str, Any],
    *,
    hdrs: dict[str, str] | None = None,
) -> Any:
    return client.get(
        f"/api/v1/episodes/{fx['episode_id']}/captions/jobs",
        headers=hdrs if hdrs is not None else fx["hdrs"],
    )
