# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Integration tests for ASR caption transcribe API, jobs and worker."""

from __future__ import annotations

import json
import uuid
from types import ModuleType
from typing import Any

import pytest
from captions_test_support import (
    DEFAULT_SEGMENTS,
    JOB_KEYS,
    add_project_member,
    assert_default_asr_overlay,
    assert_failed_audit,
    assert_job_failed,
    caption_jobs,
    make_upload,
    overlays,
    patch_asr_error,
    patch_asr_result,
    patch_asr_transient_fallback,
    run_caption_worker,
    run_job,
    seed_asr_route,
    seed_episode,
    transcribe,
)
from captions_test_support import captions_client as captions_client
from captions_test_support import sent_tasks as sent_tasks  # noqa: F401
from fastapi.testclient import TestClient
from project_test_support import assert_clean, audits, expect, headers, member, scalar
from script_test_support import attempts, fetch_one, task_row
from sqlalchemy import text
from upload_test_support import upload_client as upload_client  # noqa: F401

from app.providers.base import ProviderError

_TOO_MANY_SEGMENTS = json.dumps(
    {"segments": [{"start_ms": i * 10, "end_ms": i * 10 + 5, "text": f"s{i}"} for i in range(501)]}
)


def test_transcribe_validation_and_permissions(
    captions_client: TestClient, app_db: ModuleType, sent_tasks: list[dict[str, Any]]
) -> None:
    client = captions_client
    fx = seed_episode(client, app_db, seed_route=False)
    other = seed_episode(client, app_db, suffix="OTHER", seed_route=False)
    ready = make_upload(app_db, fx)
    other_upload = make_upload(app_db, other)

    expect(transcribe(client, fx, ready["id"], hdrs={}), 401)
    expect(transcribe(client, fx, str(uuid.uuid4())), 404, "NOT_FOUND")
    expect(transcribe(client, fx, other_upload["id"]), 404, "NOT_FOUND")
    for status in ("pending", "rejected"):
        not_ready = make_upload(app_db, fx, status=status)
        expect(transcribe(client, fx, not_ready["id"]), 409, "UPLOAD_NOT_READY")
    expect(transcribe(client, fx, make_upload(app_db, fx, purpose="asset_ref")["id"]),
           422, "VALIDATION_ERROR")
    expect(transcribe(client, fx, make_upload(app_db, fx, content_type="image/png")["id"]),
           422, "VALIDATION_ERROR")
    quicktime = make_upload(app_db, fx, content_type="video/quicktime")
    expect(transcribe(client, fx, quicktime["id"]), 409, "NO_ROUTE")
    assert scalar(
        app_db,
        "SELECT count(*) FROM erik_generation_task WHERE episode_id = :e",
        e=fx["episode_id"],
    ) == 0

    base = "/api/v1/episodes/{}/captions/transcribe"
    expect(
        client.post(base.format(uuid.uuid4()), json={"upload_id": ready["id"]}, headers=fx["hdrs"]),
        404,
        "NOT_FOUND",
    )
    expect(
        client.post(
            base.format(other["episode_id"]), json={"upload_id": ready["id"]}, headers=fx["hdrs"]
        ),
        404,
        "NOT_FOUND",
    )
    for body in (
        {},
        {"upload_id": "not-a-uuid"},
        {"upload_id": ready["id"], "extra": 1},
        {"upload_id": ready["id"], "language": "x" * 17},
        {"upload_id": ready["id"], "language": ""},
        {"upload_id": ready["id"], "language": "   "},
        {"upload_id": ready["id"], "replace_existing": "maybe"},
    ):
        resp = client.post(base.format(fx["episode_id"]), json=body, headers=fx["hdrs"])
        expect(resp, 422, "VALIDATION_ERROR")

    viewer, vtokens, _ = member(client, app_db, fx["team_id"], "viewer")
    vh = headers(vtokens, fx["team_id"])
    expect(transcribe(client, fx, ready["id"], hdrs=vh), 403, "FORBIDDEN")
    add_project_member(client, fx, viewer["id"], "editor")
    expect(transcribe(client, fx, ready["id"], hdrs=vh), 409, "NO_ROUTE")
    expect(transcribe(client, fx, ready["id"], idem=""), 422, "VALIDATION_ERROR")
    assert sent_tasks == []


def test_transcribe_success_enqueue_idempotency_and_jobs(
    captions_client: TestClient, app_db: ModuleType, sent_tasks: list[dict[str, Any]]
) -> None:
    client = captions_client
    fx = seed_episode(client, app_db)
    upload = make_upload(app_db, fx)
    resp = transcribe(client, fx, upload["id"], language="  zh  ", idem="cap-idem-1")
    expect(resp, 202)
    body = resp.json()
    assert set(body) == {"task_id", "status"} and body["status"] == "queued"
    task_id = body["task_id"]
    assert sent_tasks == [{"name": "captions.transcribe", "args": [task_id], "queue": "audio"}]

    task = task_row(app_db, task_id)
    assert (task["kind"], task["purpose"], task["status"]) == ("asr", "captions", "queued")
    assert str(task["project_id"]) == fx["project_id"]
    assert str(task["episode_id"]) == fx["episode_id"]
    assert task["shot_id"] is None and task["prompt"] is None and task["negative_prompt"] is None
    assert task["params"] == {
        "upload_id": upload["id"], "language": "zh", "replace_existing": True,
    }
    snapshot = task["input_snapshot"]
    assert snapshot["upload_id"] == upload["id"]
    assert snapshot["storage_key"] == upload["storage_key"]
    assert (snapshot["content_type"], snapshot["language"]) == ("video/mp4", "zh")
    assert snapshot["replace_existing"] is True
    assert len(snapshot["candidates"]) == 1
    cand = snapshot["candidates"][0]
    assert cand["provider_code"] == fx["route"]["provider_code"]
    assert (cand["adapter"], cand["model_key"]) == ("asr_mock", "cap-asr")
    assert str(task["created_by"]) == fx["owner"]["id"]
    assert task["provider"] == fx["route"]["provider_code"]
    assert task["model"] == "cap-asr"

    requested = audits(app_db, fx["team_id"], "captions.transcribe_requested")
    assert len(requested) == 1
    assert requested[0].target_type == "episode"
    assert str(requested[0].target_id) == fx["episode_id"]
    assert str(requested[0].actor_id) == fx["owner"]["id"]
    assert requested[0].meta == {
        "task_id": task_id, "episode_id": fx["episode_id"], "upload_id": upload["id"],
    }
    assert_clean(requested[0].meta)

    replay = transcribe(client, fx, upload["id"], language="zh", idem="cap-idem-1")
    expect(replay, 202)
    assert replay.json() == {"task_id": task_id, "status": "queued"}
    assert len(sent_tasks) == 1
    assert len(audits(app_db, fx["team_id"], "captions.transcribe_requested")) == 1
    expect(transcribe(client, fx, upload["id"], language="en", idem="cap-idem-1"),
           409, "IDEMPOTENCY_CONFLICT")
    second = transcribe(client, fx, upload["id"], language="en", replace_existing=False)
    expect(second, 202)
    second_id = second.json()["task_id"]
    assert second_id != task_id
    assert sent_tasks[1] == {
        "name": "captions.transcribe", "args": [second_id], "queue": "audio",
    }

    listed = caption_jobs(client, fx)
    expect(listed, 200)
    items = listed.json()
    assert [item["id"] for item in items] == [second_id, task_id]
    for item in items:
        assert set(item) == JOB_KEYS
    by_id = {item["id"]: item for item in items}
    first = by_id[task_id]
    assert (first["status"], first["error_code"], first["error"]) == ("queued", None, None)
    assert (first["language"], first["overlay_count"]) == ("zh", None)
    assert first["started_at"] is None and first["finished_at"] is None
    assert first["created_at"] is not None
    assert (by_id[second_id]["language"], by_id[second_id]["overlay_count"]) == ("en", None)

    with app_db.engine.begin() as conn:
        other_task_id = str(
            conn.execute(
                text(
                    "INSERT INTO erik_generation_task (tenant_id, project_id, episode_id, kind) "
                    "VALUES (:t, :p, :e, 'script_structure') RETURNING id"
                ),
                {"t": fx["team_id"], "p": fx["project_id"], "e": fx["episode_id"]},
            ).scalar_one()
        )
    assert [item["id"] for item in caption_jobs(client, fx).json()] == [second_id, task_id]
    one = client.get(f"/api/v1/captions/jobs/{task_id}", headers=fx["hdrs"])
    expect(one, 200)
    assert one.json() == first
    expect(
        client.get(f"/api/v1/captions/jobs/{other_task_id}", headers=fx["hdrs"]),
        404,
        "NOT_FOUND",
    )

    other = seed_episode(client, app_db, suffix="OTHER", seed_route=False)
    expect(caption_jobs(client, other, hdrs=fx["hdrs"]), 404, "NOT_FOUND")
    expect(client.get(f"/api/v1/captions/jobs/{task_id}", headers=other["hdrs"]), 404, "NOT_FOUND")
    expect(caption_jobs(client, fx, hdrs={}), 401)
    expect(client.get(f"/api/v1/captions/jobs/{task_id}", headers={}), 401)
    _, vtokens, _ = member(client, app_db, fx["team_id"], "viewer")
    vh = headers(vtokens, fx["team_id"])
    expect(caption_jobs(client, fx, hdrs=vh), 200)
    expect(client.get(f"/api/v1/captions/jobs/{task_id}", headers=vh), 200)


def test_transcribe_enqueue_failure_compensates_task(
    captions_client: TestClient, app_db: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.workers.celery_app import celery_app

    client = captions_client
    fx = seed_episode(client, app_db)
    upload = make_upload(app_db, fx)

    def _boom(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("broker down")

    monkeypatch.setattr(celery_app, "send_task", _boom)
    expect(transcribe(client, fx, upload["id"], language="zh"), 503, "CAPTION_ENQUEUE_FAILED")
    task = fetch_one(
        app_db,
        "SELECT * FROM erik_generation_task WHERE episode_id = :e "
        "ORDER BY created_at DESC LIMIT 1",
        e=fx["episode_id"],
    )
    assert task is not None
    assert_job_failed(task, "enqueue_failed", "Failed to enqueue caption transcription")
    assert task["started_at"] is not None
    task_id = str(task["id"])
    assert attempts(app_db, task_id) == []
    assert overlays(app_db, fx["episode_id"]) == []
    assert_failed_audit(app_db, fx, task_id, "enqueue_failed")
    assert len(audits(app_db, fx["team_id"], "captions.transcribe_requested")) == 1


def test_worker_success_overlays_patch_and_idempotent_rerun(
    captions_client: TestClient, app_db: ModuleType, sent_tasks: list[dict[str, Any]]
) -> None:
    client = captions_client
    fx = seed_episode(
        client,
        app_db,
        route_segments=[
            {"start_ms": 1200, "end_ms": 2500, "text": "  第二句  ", "confidence": 0.87},
            {"start_ms": 0, "end_ms": 1200, "text": "第一句", "confidence": 0.91},
        ],
    )
    manual = client.post(
        f"/api/v1/episodes/{fx['episode_id']}/text-overlays",
        json={"text": "Manual", "start_ms": 3000, "end_ms": 3500},
        headers=fx["hdrs"],
    )
    expect(manual, 201)
    upload = make_upload(app_db, fx, put_object_to_storage=True)
    task_id, task = run_job(client, app_db, fx, upload["id"], language="zh")

    assert task["status"] == "succeeded"
    assert task["error_code"] is None and task["error"] is None
    assert task["output"] == {"overlay_count": 2, "language": "zh", "segment_count": 2}
    assert task["started_at"] is not None and task["finished_at"] is not None
    assert (task["provider"], task["model"]) == (fx["route"]["provider_code"], "cap-asr")
    ats = attempts(app_db, task_id)
    assert len(ats) == 1
    assert (ats[0]["status"], ats[0]["attempt_no"], ats[0]["error_code"]) == ("succeeded", 1, None)
    assert str(ats[0]["provider_model_id"]) == fx["route"]["model_id"]

    rows = overlays(app_db, fx["episode_id"])
    assert [r["source"] for r in rows] == ["asr", "asr", "manual"]
    first, second = rows[0], rows[1]
    assert (first["text"], first["start_ms"], first["end_ms"]) == ("第一句", 0, 1200)
    assert (second["text"], second["start_ms"], second["end_ms"]) == ("第二句", 1200, 2500)
    assert (float(first["confidence"]), float(second["confidence"])) == (0.91, 0.87)
    for index, row in enumerate((first, second)):
        assert_default_asr_overlay(row, fx, index)

    transcribed = audits(app_db, fx["team_id"], "captions.transcribed")
    assert len(transcribed) == 1
    assert transcribed[0].meta == {
        "task_id": task_id, "episode_id": fx["episode_id"], "overlay_count": 2,
    }
    assert_clean(transcribed[0].meta)
    assert "第一句" not in json.dumps(transcribed[0].meta, ensure_ascii=False)

    listed = client.get(f"/api/v1/episodes/{fx['episode_id']}/text-overlays", headers=fx["hdrs"])
    expect(listed, 200)
    api_rows = listed.json()
    assert [r["source"] for r in api_rows] == ["asr", "asr", "manual"]
    assert type(api_rows[0]["confidence"]) is float and api_rows[0]["confidence"] == 0.91
    assert type(api_rows[0]["x"]) is float
    patched = client.patch(
        f"/api/v1/text-overlays/{api_rows[0]['id']}", json={"text": "改好了", "x": 0.2, "y": 0.3},
        headers=fx["hdrs"],
    )
    expect(patched, 200)
    edited = patched.json()
    assert (edited["text"], edited["source"]) == ("改好了", "asr")
    assert (edited["x"], edited["y"], edited["confidence"]) == (0.2, 0.3, 0.91)
    assert (edited["language"], edited["segment_index"]) == ("zh", 0)

    job = client.get(f"/api/v1/captions/jobs/{task_id}", headers=fx["hdrs"])
    expect(job, 200)
    assert set(job.json()) == JOB_KEYS
    j = job.json()
    assert (j["status"], j["language"], j["overlay_count"]) == ("succeeded", "zh", 2)
    assert (j["error_code"], j["error"]) == (None, None)
    assert j["started_at"] is not None and j["finished_at"] is not None

    run_caption_worker(task_id)
    assert task_row(app_db, task_id)["status"] == "succeeded"
    assert len(attempts(app_db, task_id)) == 1
    assert len(overlays(app_db, fx["episode_id"])) == 3
    assert len(audits(app_db, fx["team_id"], "captions.transcribed")) == 1


def test_worker_replace_existing_and_append(
    captions_client: TestClient, app_db: ModuleType, sent_tasks: list[dict[str, Any]]
) -> None:
    client = captions_client
    fx = seed_episode(client, app_db, route_segments=DEFAULT_SEGMENTS)
    manual = client.post(
        f"/api/v1/episodes/{fx['episode_id']}/text-overlays",
        json={"text": "Keep", "start_ms": 0, "end_ms": 100},
        headers=fx["hdrs"],
    )
    expect(manual, 201)
    upload = make_upload(app_db, fx, put_object_to_storage=True)

    _, t1 = run_job(client, app_db, fx, upload["id"], language="zh", replace=True)
    assert t1["output"] == {"overlay_count": 2, "language": "zh", "segment_count": 2}
    rows = overlays(app_db, fx["episode_id"])
    assert sorted(r["source"] for r in rows) == ["asr", "asr", "manual"]
    assert {r["text"] for r in rows if r["source"] == "asr"} == {"第一句字幕", "第二句字幕"}

    _, t2 = run_job(client, app_db, fx, upload["id"], language="en", replace=True)
    assert t2["output"]["language"] == "en"
    rows = overlays(app_db, fx["episode_id"])
    asr_rows = [r for r in rows if r["source"] == "asr"]
    assert len(rows) == 3 and len(asr_rows) == 2
    assert {r["language"] for r in asr_rows} == {"en"}
    assert [r["text"] for r in rows if r["source"] == "manual"] == ["Keep"]

    _, t3 = run_job(client, app_db, fx, upload["id"], language="ja", replace=False)
    assert t3["output"] == {"overlay_count": 2, "language": "ja", "segment_count": 2}
    rows = overlays(app_db, fx["episode_id"])
    asr_rows = [r for r in rows if r["source"] == "asr"]
    assert len(rows) == 5 and len(asr_rows) == 4
    assert sorted(r["language"] for r in asr_rows) == ["en", "en", "ja", "ja"]
    assert len(audits(app_db, fx["team_id"], "captions.transcribed")) == 3
    assert len(sent_tasks) == 3


def test_worker_provider_invalid_preserves_overlays(
    captions_client: TestClient,
    app_db: ModuleType,
    sent_tasks: list[dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = captions_client
    fx = seed_episode(client, app_db, route_segments=DEFAULT_SEGMENTS)
    upload = make_upload(app_db, fx, put_object_to_storage=True)
    assert run_job(client, app_db, fx, upload["id"], language="zh")[1]["status"] == "succeeded"
    patch_asr_error(monkeypatch, ProviderError("invalid", "bad audio", retryable=False))
    task_id, task = run_job(client, app_db, fx, upload["id"], language="zh")
    assert_job_failed(task, "invalid", "bad audio")
    ats = attempts(app_db, task_id)
    assert len(ats) == 1
    assert (ats[0]["status"], ats[0]["error_code"]) == ("failed", "invalid")
    rows = overlays(app_db, fx["episode_id"])
    assert len(rows) == 2 and {r["text"] for r in rows} == {"第一句字幕", "第二句字幕"}
    assert_failed_audit(app_db, fx, task_id, "invalid")
    assert len(audits(app_db, fx["team_id"], "captions.transcribed")) == 1


def test_worker_missing_source_object_fails_cleanly(
    captions_client: TestClient, app_db: ModuleType, sent_tasks: list[dict[str, Any]]
) -> None:
    client = captions_client
    fx = seed_episode(client, app_db)
    upload = make_upload(app_db, fx, put_object_to_storage=False)
    task_id, task = run_job(client, app_db, fx, upload["id"])
    assert_job_failed(task, "audio_extract_failed", "Source video unavailable")
    assert attempts(app_db, task_id) == []
    assert overlays(app_db, fx["episode_id"]) == []
    assert_failed_audit(app_db, fx, task_id, "audio_extract_failed")


def test_worker_unexpected_exception_is_contained(
    captions_client: TestClient,
    app_db: ModuleType,
    sent_tasks: list[dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = captions_client
    fx = seed_episode(client, app_db)
    upload = make_upload(app_db, fx, put_object_to_storage=True)
    patch_asr_error(monkeypatch, RuntimeError("boom sk-secret"))
    task_id, task = run_job(client, app_db, fx, upload["id"])
    assert_job_failed(task, "internal", "Unexpected worker error")
    assert "sk-secret" not in (task["error"] or "")
    assert attempts(app_db, task_id) == []
    assert overlays(app_db, fx["episode_id"]) == []
    assert_failed_audit(app_db, fx, task_id, "internal")


def test_worker_transient_fallback_to_second_candidate(
    captions_client: TestClient,
    app_db: ModuleType,
    sent_tasks: list[dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = captions_client
    fx = seed_episode(client, app_db, seed_route=False)
    first = seed_asr_route(app_db, fx["team_id"], priority=10, model_key="cap-asr-0")
    second = seed_asr_route(
        app_db, fx["team_id"], priority=20, model_key="cap-asr-1", segments=DEFAULT_SEGMENTS
    )
    upload = make_upload(app_db, fx, put_object_to_storage=True)
    patch_asr_transient_fallback(monkeypatch, "cap-asr-0")
    task_id, task = run_job(client, app_db, fx, upload["id"], language="zh")
    assert task["status"] == "succeeded"
    assert (task["provider"], task["model"]) == (second["provider_code"], "cap-asr-1")
    assert task["output"] == {"overlay_count": 2, "language": "zh", "segment_count": 2}
    ats = attempts(app_db, task_id)
    assert [(a["status"], a["error_code"]) for a in ats] == [
        ("failed", "transient"), ("succeeded", None),
    ]
    assert [str(a["provider_model_id"]) for a in ats] == [first["model_id"], second["model_id"]]
    assert ats[0]["error"] == "upstream 503"
    rows = overlays(app_db, fx["episode_id"])
    assert len(rows) == 2 and {r["text"] for r in rows} == {"第一句字幕", "第二句字幕"}
    assert len(audits(app_db, fx["team_id"], "captions.transcribed")) == 1
    assert audits(app_db, fx["team_id"], "captions.failed") == []


@pytest.mark.parametrize(
    ("content", "expected_error"),
    [
        (b"not json", "Invalid transcription response"),
        (json.dumps({"segments": "nope"}), "Invalid transcription response"),
        (
            json.dumps({"segments": [{"start_ms": 0, "end_ms": 100, "text": "   "}]}),
            "Invalid transcription response",
        ),
        (
            json.dumps({"segments": [{"start_ms": 0, "end_ms": 0, "text": "x"}]}),
            "Invalid transcription response",
        ),
        (_TOO_MANY_SEGMENTS, "too many segments"),
    ],
)
def test_worker_invalid_provider_output(
    captions_client: TestClient,
    app_db: ModuleType,
    sent_tasks: list[dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
    content: bytes | str,
    expected_error: str,
) -> None:
    client = captions_client
    fx = seed_episode(client, app_db)
    upload = make_upload(app_db, fx, put_object_to_storage=True)
    patch_asr_result(monkeypatch, content)
    task_id, task = run_job(client, app_db, fx, upload["id"])
    assert_job_failed(task, "invalid", expected_error)
    ats = attempts(app_db, task_id)
    assert len(ats) == 1 and (ats[0]["status"], ats[0]["error_code"]) == ("failed", "invalid")
    assert overlays(app_db, fx["episode_id"]) == []
    assert_failed_audit(app_db, fx, task_id, "invalid")


def test_worker_overlay_limit_rejects_result(
    captions_client: TestClient, app_db: ModuleType, sent_tasks: list[dict[str, Any]]
) -> None:
    client = captions_client
    fx = seed_episode(client, app_db, route_segments=DEFAULT_SEGMENTS)
    with app_db.engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO erik_video_text_overlay "
                "(tenant_id, project_id, episode_id, source, text, start_ms, end_ms) "
                "SELECT :t, :p, :e, 'manual', 'bulk ' || g, g * 10, g * 10 + 5 "
                "FROM generate_series(1, 499) g"
            ),
            {"t": fx["team_id"], "p": fx["project_id"], "e": fx["episode_id"]},
        )
    upload = make_upload(app_db, fx, put_object_to_storage=True)
    task_id, task = run_job(client, app_db, fx, upload["id"])
    assert_job_failed(task, "invalid", "too many overlays")
    sql = "SELECT count(*) FROM erik_video_text_overlay WHERE episode_id = :e"
    assert scalar(app_db, sql, e=fx["episode_id"]) == 499
    assert scalar(app_db, f"{sql} AND source = 'asr'", e=fx["episode_id"]) == 0
    ats = attempts(app_db, task_id)
    assert len(ats) == 1 and ats[0]["error"] == "too many overlays"
