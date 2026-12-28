# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Integration tests for scene storyboard generation and episode fan-out (P6)."""

import json
from collections.abc import Iterator
from decimal import Decimal
from types import ModuleType
from typing import Any

import pytest
from fastapi.testclient import TestClient
from project_test_support import assert_clean, audits, expect
from script_test_support import (
    attempts,
    fetch_one,
    ledgers,
    records,
    task_row,
)
from sqlalchemy import text
from storyboard_gen_test_support import (
    P6_PREFIX,
    balance,
    default_scene,
    post_episode_generate,
    post_scene_generate,
    run_worker,
    seed_episode,
)
from storyboard_test_support import create_shot, list_shots


@pytest.fixture()
def blocklist(project_client: TestClient, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    from app.core.config import get_settings

    monkeypatch.setenv("MODERATION_BLOCKLIST", "BLOCK")
    get_settings.cache_clear()
    try:
        yield
    finally:
        monkeypatch.delenv("MODERATION_BLOCKLIST", raising=False)
        get_settings.cache_clear()


@pytest.fixture(autouse=True)
def sent_tasks(
    project_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> list[dict[str, Any]]:
    from app.workers.celery_app import celery_app

    calls: list[dict[str, Any]] = []

    def _send_task(
        name: str, args: list[Any] | None = None, kwargs: dict[str, Any] | None = None,
        queue: str | None = None, **options: Any,
    ) -> None:
        calls.append({"name": name, "args": args or [], "queue": queue})

    monkeypatch.setattr(celery_app, "send_task", _send_task)
    return calls


@pytest.fixture(autouse=True)
def events(
    project_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> list[tuple[str, dict[str, Any]]]:
    from app.modules.v1.storyboard import storyboard_gen

    calls: list[tuple[str, dict[str, Any]]] = []
    monkeypatch.setattr(
        storyboard_gen,
        "publish_event",
        lambda project_id, event: calls.append((str(project_id), dict(event))),
    )
    return calls


@pytest.fixture(autouse=True)
def _cleanup_p6_providers(app_db: ModuleType) -> Iterator[None]:
    yield
    with app_db.engine.begin() as conn:
        conn.execute(text("DELETE FROM erik_provider WHERE code LIKE :p"), {"p": f"{P6_PREFIX}%"})


def _scene_status(client: TestClient, fx: dict[str, Any], scene_id: str) -> str:
    resp = client.get(f"/api/v1/episodes/{fx['episode_id']}/scenes", headers=fx["hdrs"])
    expect(resp, 200)
    return next(s["status"] for s in resp.json() if s["id"] == scene_id)


def _task_count(app_db: ModuleType, episode_id: str) -> int:
    row = fetch_one(
        app_db,
        "SELECT count(*) AS n FROM erik_generation_task WHERE episode_id = :e",
        e=episode_id,
    )
    assert row is not None
    return int(row["n"])


def _set_shot_limit(client: TestClient, fx: dict[str, Any], limit: int) -> None:
    resp = client.patch(
        "/api/v1/tenants/current",
        json={"settings": {"limits": {"max_shots_per_episode": limit}}},
        headers=fx["hdrs"],
    )
    expect(resp, 200)


def test_scene_generate_worker_success(
    project_client: TestClient, app_db: ModuleType, sent_tasks: list[dict[str, Any]],
    events: list[tuple[str, dict[str, Any]]],
) -> None:
    client = project_client
    fx = seed_episode(client, app_db)
    sid = fx["scene_id"]
    resp = post_scene_generate(client, fx)
    expect(resp, 202)
    assert resp.json() == {"task_id": resp.json()["task_id"]}
    task_id = resp.json()["task_id"]
    assert sent_tasks == [
        {"name": "storyboard.generate_scene", "args": [task_id], "queue": "llm"}
    ]

    task = task_row(app_db, task_id)
    assert (task["kind"], task["purpose"], task["status"]) == (
        "storyboard", "storyboard", "queued"
    )
    assert str(task["episode_id"]) == fx["episode_id"]
    assert str(task["project_id"]) == fx["project_id"]
    assert str(task["created_by"]) == fx["owner"]["id"]
    assert "storyboard_draft" in task["prompt"] and "Hero watches the city." in task["prompt"]
    snap = task["input_snapshot"]
    assert snap["scene_id"] == sid and snap["episode_id"] == fx["episode_id"]
    assert snap["candidates"][0]["provider_model_id"] == fx["route"]["model_id"]
    assert (task["provider"], task["model"]) == (
        fx["route"]["provider_code"], fx["route"]["model_key"]
    )
    in_recs = records(app_db, sid, "input")
    assert len(in_recs) == 1
    assert (
        str(in_recs[0]["target_id"]), in_recs[0]["target_type"], in_recs[0]["status"],
        in_recs[0]["provider"],
    ) == (sid, "storyboard", "passed", "local")
    req_audit = audits(app_db, fx["team_id"], "storyboard.generate_requested")
    assert len(req_audit) == 1
    assert req_audit[0].meta == {
        "scene_id": sid, "task_id": task_id, "replace": False
    }
    assert str(req_audit[0].actor_id) == fx["owner"]["id"]
    assert_clean(req_audit[0].meta)

    run_worker(task_id)
    shots = list_shots(client, fx["hdrs"], sid)
    assert [s["order_no"] for s in shots] == [1, 2]
    assert all(s["status"] == "storyboard_ready" for s in shots)
    first, second = shots
    assert (
        first["shot_size"], first["camera_angle"], first["camera_move"],
        first["action_desc"], first["dialogue"], first["emotion"],
    ) == (
        "wide", "eye_level", "static", "Hero steps onto the rooftop.",
        "The city never sleeps.", "calm",
    )
    assert Decimal(str(first["duration_sec"])) == Decimal("3")
    assert second["shot_size"] == "close" and second["camera_move"] == "push_in"
    assert second["dialogue"] == "Let's begin."
    assert Decimal(str(second["duration_sec"])) == Decimal("2.5")
    assert first["character_ids"] == []
    assert (first["prev_shot_id"], first["next_shot_id"]) == (None, second["id"])
    assert (second["prev_shot_id"], second["next_shot_id"]) == (first["id"], None)
    assert _scene_status(client, fx, sid) == "storyboard_ready"

    done = task_row(app_db, task_id)
    assert done["status"] == "succeeded" and done["error_code"] is None
    assert '"shots"' in done["output"]["content"]
    rows = attempts(app_db, task_id)
    assert [(a["attempt_no"], a["status"], str(a["provider_model_id"])) for a in rows] == [
        (1, "succeeded", fx["route"]["model_id"])
    ]
    ledger_rows = ledgers(app_db, task_id)
    assert len(ledger_rows) == 1 and ledger_rows[0]["kind"] == "consume"
    assert Decimal(str(ledger_rows[0]["amount"])) == 0
    assert balance(app_db, fx["team_id"]) == Decimal("100.00")
    out_recs = records(app_db, sid, "output")
    assert len(out_recs) == 1 and out_recs[0]["status"] == "passed"
    assert out_recs[0]["target_type"] == "storyboard"
    done_audit = audits(app_db, fx["team_id"], "storyboard.generated")
    assert len(done_audit) == 1
    assert done_audit[0].meta == {
        "scene_id": sid, "shot_count": 2, "task_id": task_id
    }
    assert_clean(done_audit[0].meta)
    assert "Hero steps" not in json.dumps(done_audit[0].meta)
    assert events == [
        (
            fx["project_id"],
            {
                "type": "scene.storyboard_ready",
                "project_id": fx["project_id"],
                "entity_id": sid,
                "status": "storyboard_ready",
            },
        )
    ]


def test_existing_shots_replace_false_is_skipped(
    project_client: TestClient, app_db: ModuleType, sent_tasks: list[dict[str, Any]]
) -> None:
    client = project_client
    fx = seed_episode(client, app_db)
    sid = fx["scene_id"]
    existing = create_shot(client, fx["hdrs"], sid, action_desc="Existing")

    resp = post_scene_generate(client, fx)
    expect(resp, 200)
    assert resp.json() == {"skipped": True}
    assert sent_tasks == []
    assert _task_count(app_db, fx["episode_id"]) == 0
    assert records(app_db, sid) == []
    assert [s["id"] for s in list_shots(client, fx["hdrs"], sid)] == [existing["id"]]
    assert _scene_status(client, fx, sid) == "draft"


def test_replace_soft_deletes_old_shots_then_generates(
    project_client: TestClient, app_db: ModuleType, sent_tasks: list[dict[str, Any]]
) -> None:
    client = project_client
    fx = seed_episode(client, app_db)
    sid = fx["scene_id"]
    old_a = create_shot(client, fx["hdrs"], sid, action_desc="Old A")
    old_b = create_shot(client, fx["hdrs"], sid, action_desc="Old B")

    resp = post_scene_generate(client, fx, body={"replace": True})
    expect(resp, 202)
    task_id = resp.json()["task_id"]
    assert list_shots(client, fx["hdrs"], sid) == []
    trash = client.get(
        f"/api/v1/trash?project_id={fx['project_id']}", headers=fx["hdrs"]
    )
    expect(trash, 200)
    trashed = {item["id"] for item in trash.json() if item["type"] == "shot"}
    assert trashed == {old_a["id"], old_b["id"]}
    req_audit = audits(app_db, fx["team_id"], "storyboard.generate_requested")
    assert len(req_audit) == 1
    assert req_audit[0].meta == {"scene_id": sid, "task_id": task_id, "replace": True}

    run_worker(task_id)
    shots = list_shots(client, fx["hdrs"], sid)
    assert [s["order_no"] for s in shots] == [1, 2]
    assert {s["id"] for s in shots}.isdisjoint({old_a["id"], old_b["id"]})
    assert shots[0]["prev_shot_id"] is None and shots[0]["next_shot_id"] == shots[1]["id"]
    assert shots[1]["prev_shot_id"] == shots[0]["id"] and shots[1]["next_shot_id"] is None
    assert _scene_status(client, fx, sid) == "storyboard_ready"


def test_episode_fanout_creates_task_per_scene_and_skips_existing(
    project_client: TestClient, app_db: ModuleType, sent_tasks: list[dict[str, Any]],
    events: list[tuple[str, dict[str, Any]]],
) -> None:
    client = project_client
    fx = seed_episode(
        client,
        app_db,
        scenes=[
            {**default_scene(), "title": "Scene One"},
            {**default_scene(), "title": "Scene Two"},
            {**default_scene(), "title": "Scene Three"},
        ],
    )
    s1, s2, s3 = [s["id"] for s in fx["scenes"]]
    create_shot(client, fx["hdrs"], s2, action_desc="Existing on two")

    resp = post_episode_generate(client, fx)
    expect(resp, 200)
    body = resp.json()
    assert body["skipped"] == [s2]
    assert [t["scene_id"] for t in body["tasks"]] == [s1, s3]
    task_ids = [t["task_id"] for t in body["tasks"]]
    assert sent_tasks == [
        {"name": "storyboard.generate_scene", "args": [tid], "queue": "llm"}
        for tid in task_ids
    ]
    assert _task_count(app_db, fx["episode_id"]) == 2
    for scene_id, task_id in zip([s1, s3], task_ids, strict=True):
        row = task_row(app_db, task_id)
        assert row["status"] == "queued" and row["kind"] == "storyboard"
        assert row["input_snapshot"]["scene_id"] == scene_id
        recs = records(app_db, scene_id, "input")
        assert len(recs) == 1 and recs[0]["status"] == "passed"
    assert records(app_db, s2) == []
    req_audits = audits(app_db, fx["team_id"], "storyboard.generate_requested")
    assert sorted(a.meta["scene_id"] for a in req_audits) == sorted([s1, s3])

    for task_id in task_ids:
        run_worker(task_id)
    for scene_id in (s1, s3):
        shots = list_shots(client, fx["hdrs"], scene_id)
        assert [s["order_no"] for s in shots] == [1, 2]
        assert _scene_status(client, fx, scene_id) == "storyboard_ready"
    assert len(list_shots(client, fx["hdrs"], s2)) == 1
    assert _scene_status(client, fx, s2) == "draft"
    assert {(e["entity_id"], e["type"]) for _, e in events} == {
        (s1, "scene.storyboard_ready"),
        (s3, "scene.storyboard_ready"),
    }

    # replace=true on fan-out removes existing shots and regenerates that scene too.
    fx2 = seed_episode(
        client, app_db, scenes=[default_scene(), default_scene()], suffix="P6R"
    )
    r1, r2 = [s["id"] for s in fx2["scenes"]]
    old = create_shot(client, fx2["hdrs"], r1, action_desc="Old")
    replaced = post_episode_generate(client, fx2, body={"replace": True})
    expect(replaced, 200)
    assert [t["scene_id"] for t in replaced.json()["tasks"]] == [r1, r2]
    assert replaced.json()["skipped"] == []
    assert list_shots(client, fx2["hdrs"], r1) == []
    trash = client.get(f"/api/v1/trash?project_id={fx2['project_id']}", headers=fx2["hdrs"])
    assert old["id"] in {item["id"] for item in trash.json() if item["type"] == "shot"}
    assert len(list_shots(client, fx2["hdrs"], r2)) == 0


def test_blocked_input_returns_422_preserving_shots(
    project_client: TestClient, app_db: ModuleType, blocklist: None,
    sent_tasks: list[dict[str, Any]],
) -> None:
    client = project_client
    fx = seed_episode(
        client,
        app_db,
        scenes=[{**default_scene(), "summary": "This scene mentions BLOCK in the summary."}],
    )
    sid = fx["scene_id"]
    existing = create_shot(client, fx["hdrs"], sid, action_desc="Keep me")

    resp = post_scene_generate(client, fx, body={"replace": True})
    expect(resp, 422, "CONTENT_BLOCKED")
    assert sent_tasks == []
    assert _task_count(app_db, fx["episode_id"]) == 0
    assert [s["id"] for s in list_shots(client, fx["hdrs"], sid)] == [existing["id"]]
    assert _scene_status(client, fx, sid) == "draft"
    recs = records(app_db, sid, "input")
    assert len(recs) == 1
    assert (recs[0]["status"], recs[0]["provider"], recs[0]["target_type"]) == (
        "blocked", "local_blocklist", "storyboard"
    )
    assert "BLOCK" not in json.dumps(recs[0]["raw"])
    assert "BLOCK" not in json.dumps(recs[0]["categories"])
    assert audits(app_db, fx["team_id"], "storyboard.generate_requested") == []

    # Fan-out guards all inputs before creating any task.
    fx2 = seed_episode(
        client,
        app_db,
        scenes=[
            {**default_scene(), "title": "Clean"},
            {**default_scene(), "title": "Dirty", "summary": "Contains BLOCK here."},
        ],
        suffix="P6BI",
    )
    fan = post_episode_generate(client, fx2)
    expect(fan, 422, "CONTENT_BLOCKED")
    assert _task_count(app_db, fx2["episode_id"]) == 0
    dirty_id = fx2["scenes"][1]["id"]
    assert len(records(app_db, dirty_id, "input")) == 1


def test_blocked_output_fails_task_without_shots(
    project_client: TestClient, app_db: ModuleType, blocklist: None,
    events: list[tuple[str, dict[str, Any]]],
) -> None:
    client = project_client
    fx = seed_episode(
        client,
        app_db,
        scenes=[{**default_scene(), "summary": "A calm scene with storyboard_unsafe marker."}],
    )
    sid = fx["scene_id"]
    resp = post_scene_generate(client, fx)
    expect(resp, 202)
    task_id = resp.json()["task_id"]
    in_recs = records(app_db, sid, "input")
    assert len(in_recs) == 1 and in_recs[0]["status"] == "passed"

    run_worker(task_id)
    task = task_row(app_db, task_id)
    assert (task["status"], task["error_code"]) == ("failed", "moderation_blocked")
    assert Decimal(str(task["cost_credits"])) == 0
    rows = attempts(app_db, task_id)
    assert [(a["attempt_no"], a["status"], a["error_code"]) for a in rows] == [
        (1, "failed", "moderation_blocked")
    ]
    assert Decimal(str(rows[0]["cost_credits"])) == 0
    assert ledgers(app_db, task_id) == []
    assert balance(app_db, fx["team_id"]) == Decimal("100.00")
    out_recs = records(app_db, sid, "output")
    assert len(out_recs) == 1
    assert (out_recs[0]["status"], out_recs[0]["provider"]) == ("blocked", "local_blocklist")
    assert "BLOCK" not in json.dumps(out_recs[0]["raw"])
    assert list_shots(client, fx["hdrs"], sid) == []
    assert _scene_status(client, fx, sid) == "draft"
    assert events == []
    assert audits(app_db, fx["team_id"], "storyboard.generated") == []
    failed = audits(app_db, fx["team_id"], "storyboard.generate_failed")
    assert len(failed) == 1 and failed[0].meta["error_code"] == "moderation_blocked"
    assert_clean(failed[0].meta)


def test_quota_exceeded_fails_task_without_shots(
    project_client: TestClient, app_db: ModuleType,
    events: list[tuple[str, dict[str, Any]]],
) -> None:
    fx = seed_episode(project_client, app_db)
    sid = fx["scene_id"]
    _set_shot_limit(project_client, fx, 1)
    resp = post_scene_generate(project_client, fx)
    expect(resp, 202)
    task_id = resp.json()["task_id"]

    run_worker(task_id)
    task = task_row(app_db, task_id)
    assert (task["status"], task["error_code"], task["error"]) == (
        "failed", "invalid", "QUOTA_EXCEEDED"
    )
    rows = attempts(app_db, task_id)
    assert [(a["status"], a["error_code"], a["error"]) for a in rows] == [
        ("failed", "invalid", "QUOTA_EXCEEDED")
    ]
    assert Decimal(str(task["cost_credits"])) == 0
    assert ledgers(app_db, task_id) == []
    assert balance(app_db, fx["team_id"]) == Decimal("100.00")
    assert list_shots(project_client, fx["hdrs"], sid) == []
    assert _scene_status(project_client, fx, sid) == "draft"
    assert events == []
    failed = audits(app_db, fx["team_id"], "storyboard.generate_failed")
    assert len(failed) == 1 and failed[0].meta["error_code"] == "invalid"

    # Existing shots in other scenes count against the episode limit at worker time.
    fx2 = seed_episode(
        project_client,
        app_db,
        scenes=[default_scene(), {**default_scene(), "title": "Scene Two"}],
        suffix="P6Q2",
    )
    first_scene, second_scene = [s["id"] for s in fx2["scenes"]]
    create_shot(project_client, fx2["hdrs"], first_scene, action_desc="Existing")
    _set_shot_limit(project_client, fx2, 2)
    resp2 = post_scene_generate(project_client, fx2, second_scene)
    expect(resp2, 202)
    run_worker(resp2.json()["task_id"])
    other = task_row(app_db, resp2.json()["task_id"])
    assert (other["status"], other["error_code"], other["error"]) == (
        "failed", "invalid", "QUOTA_EXCEEDED"
    )
    assert list_shots(project_client, fx2["hdrs"], second_scene) == []
    assert len(list_shots(project_client, fx2["hdrs"], first_scene)) == 1


def test_enqueue_failure_restores_replaced_shots_and_retry_works(
    project_client: TestClient,
    app_db: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    sent_tasks: list[dict[str, Any]],
) -> None:
    from app.workers.celery_app import celery_app

    client = project_client
    fx = seed_episode(client, app_db)
    sid = fx["scene_id"]
    old_a = create_shot(client, fx["hdrs"], sid, action_desc="Old A")
    old_b = create_shot(client, fx["hdrs"], sid, action_desc="Old B")

    def _boom(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("broker down")

    monkeypatch.setattr(celery_app, "send_task", _boom)
    failed = post_scene_generate(client, fx, body={"replace": True})
    expect(failed, 503, "STORYBOARD_ENQUEUE_FAILED")
    assert {s["id"] for s in list_shots(client, fx["hdrs"], sid)} == {
        old_a["id"],
        old_b["id"],
    }
    task = fetch_one(
        app_db,
        "SELECT id, status, error_code FROM erik_generation_task "
        "WHERE episode_id = :e ORDER BY created_at DESC LIMIT 1",
        e=fx["episode_id"],
    )
    assert task is not None
    assert (task["status"], task["error_code"]) == ("failed", "enqueue_failed")
    failed_audits = audits(app_db, fx["team_id"], "storyboard.generate_failed")
    assert len(failed_audits) == 1

    def _record(name: str, args: list[Any] | None = None, **kwargs: Any) -> None:
        sent_tasks.append({"name": name, "args": args or [], "queue": kwargs.get("queue")})

    monkeypatch.setattr(celery_app, "send_task", _record)
    retry = post_scene_generate(client, fx, body={"replace": True})
    expect(retry, 202)
    assert list_shots(client, fx["hdrs"], sid) == []
    assert sent_tasks[-1]["args"] == [retry.json()["task_id"]]
