# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Failure containment and authorization tests for P6 storyboard generation."""

import threading
import time
import uuid
from collections.abc import Iterator
from decimal import Decimal
from types import ModuleType
from typing import Any

import pytest
from fastapi.testclient import TestClient
from project_test_support import assert_clean, audits, expect, headers, member
from script_test_support import attempts, fetch_one, ledgers, task_row
from sqlalchemy import text
from storyboard_gen_test_support import (
    P6_PREFIX,
    adapter,
    balance,
    post_episode_generate,
    post_scene_generate,
    run_worker,
    seed_episode,
    valid_draft,
)
from storyboard_test_support import create_shot, list_shots, make_scene

from app.providers.registry import ADAPTERS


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
def _cleanup_p6_providers(app_db: ModuleType) -> Iterator[None]:
    yield
    with app_db.engine.begin() as conn:
        conn.execute(text("DELETE FROM provider WHERE code LIKE :p"), {"p": f"{P6_PREFIX}%"})


def _scene_status(client: TestClient, fx: dict[str, Any], scene_id: str) -> str:
    resp = client.get(f"/api/v1/episodes/{fx['episode_id']}/scenes", headers=fx["hdrs"])
    expect(resp, 200)
    return next(s["status"] for s in resp.json() if s["id"] == scene_id)


def _task_count(app_db: ModuleType, episode_id: str) -> int:
    row = fetch_one(
        app_db,
        "SELECT count(*) AS n FROM generation_task WHERE episode_id = :e",
        e=episode_id,
    )
    assert row is not None
    return int(row["n"])


def test_invalid_json_retries_once_then_succeeds_or_fails(
    project_client: TestClient, app_db: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = project_client
    fx = seed_episode(client, app_db)
    sid = fx["scene_id"]
    resp = post_scene_generate(client, fx)
    expect(resp, 202)
    task_id = resp.json()["task_id"]
    once_ok = adapter(["not json at all", valid_draft()], cost="1.00")
    monkeypatch.setitem(ADAPTERS, "llm_mock", once_ok)
    run_worker(task_id)

    assert once_ok.calls == 2
    task = task_row(app_db, task_id)
    assert task["status"] == "succeeded" and task["error_code"] is None
    assert Decimal(str(task["cost_amount"])) == Decimal("2.000000")
    assert Decimal(str(task["cost_credits"])) == Decimal("10.00")
    rows = attempts(app_db, task_id)
    assert [(a["attempt_no"], a["status"], a["error_code"]) for a in rows] == [
        (1, "failed", "invalid"), (2, "succeeded", None)
    ]
    ledger_rows = ledgers(app_db, task_id)
    assert len(ledger_rows) == 1 and Decimal(str(ledger_rows[0]["amount"])) == Decimal("-10.00")
    assert balance(app_db, fx["team_id"]) == Decimal("90.00")
    assert [s["order_no"] for s in list_shots(client, fx["hdrs"], sid)] == [1, 2]

    fx2 = seed_episode(client, app_db, suffix="P6I2")
    resp2 = post_scene_generate(client, fx2)
    expect(resp2, 202)
    task2 = resp2.json()["task_id"]
    always_bad = adapter(["still not json"], cost="1.00")
    monkeypatch.setitem(ADAPTERS, "llm_mock", always_bad)
    run_worker(task2)

    assert always_bad.calls == 2
    row2 = task_row(app_db, task2)
    assert (row2["status"], row2["error_code"]) == ("failed", "invalid")
    assert Decimal(str(row2["cost_amount"])) == Decimal("2.000000")
    assert Decimal(str(row2["cost_credits"])) == 0
    assert ledgers(app_db, task2) == []
    assert balance(app_db, fx2["team_id"]) == Decimal("100.00")
    rows2 = attempts(app_db, task2)
    assert [(a["attempt_no"], a["status"], a["error_code"]) for a in rows2] == [
        (1, "failed", "invalid"), (2, "failed", "invalid")
    ]
    assert list_shots(client, fx2["hdrs"], fx2["scene_id"]) == []
    assert _scene_status(client, fx2, fx2["scene_id"]) == "draft"
    failed = audits(app_db, fx2["team_id"], "storyboard.generate_failed")
    assert len(failed) == 1 and failed[0].meta["error_code"] == "invalid"


def test_worker_failures_are_contained_and_roll_back_shots(
    project_client: TestClient, app_db: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = project_client

    class _RaisingLLM:
        supported_kinds = {"llm"}

        def __init__(self, runtime: Any) -> None:
            self.runtime = runtime

        def generate_text(self, req: Any) -> Any:
            raise RuntimeError("unexpected worker bug")

    fx = seed_episode(client, app_db, suffix="P6E1")
    resp = post_scene_generate(client, fx)
    expect(resp, 202)
    task_id = resp.json()["task_id"]
    monkeypatch.setitem(ADAPTERS, "llm_mock", _RaisingLLM)
    run_worker(task_id)

    task = task_row(app_db, task_id)
    assert (task["status"], task["error_code"], task["error"]) == (
        "failed", "internal", "Unexpected worker error"
    )
    assert attempts(app_db, task_id) == []
    assert ledgers(app_db, task_id) == []
    assert balance(app_db, fx["team_id"]) == Decimal("100.00")
    assert list_shots(client, fx["hdrs"], fx["scene_id"]) == []
    stuck = fetch_one(
        app_db,
        "SELECT count(*) AS n FROM generation_task "
        "WHERE episode_id = :e AND status IN ('queued', 'running')",
        e=fx["episode_id"],
    )
    assert stuck is not None and stuck["n"] == 0
    failed = audits(app_db, fx["team_id"], "storyboard.generate_failed")
    assert len(failed) == 1 and failed[0].meta["error_code"] == "internal"
    assert_clean(failed[0].meta)

    # Consume-time insufficient credits must roll back shots created in the hook.
    fx2 = seed_episode(client, app_db, balance="20.00", suffix="P6E2")
    resp2 = post_scene_generate(client, fx2)
    expect(resp2, 202)
    task2 = resp2.json()["task_id"]
    expensive = adapter([valid_draft()], cost="5.00")
    monkeypatch.setitem(ADAPTERS, "llm_mock", expensive)
    run_worker(task2)

    assert expensive.calls == 1
    row2 = task_row(app_db, task2)
    assert (row2["status"], row2["error_code"], row2["error"]) == (
        "failed", "insufficient_credits", "Insufficient credits"
    )
    assert list_shots(client, fx2["hdrs"], fx2["scene_id"]) == []
    assert _scene_status(client, fx2, fx2["scene_id"]) == "draft"
    assert ledgers(app_db, task2) == []
    assert balance(app_db, fx2["team_id"]) == Decimal("20.00")


def test_permissions_not_found_no_route_and_empty_episode(
    project_client: TestClient, app_db: ModuleType, sent_tasks: list[dict[str, Any]]
) -> None:
    client = project_client
    fx = seed_episode(client, app_db)
    sid = fx["scene_id"]
    expect(client.post(f"/api/v1/scenes/{sid}/storyboard/generate", json={}), 401)
    expect(client.post(f"/api/v1/episodes/{fx['episode_id']}/storyboard/generate", json={}), 401)

    viewer, vtokens, _ = member(client, app_db, fx["team_id"], "viewer")
    vh = headers(vtokens, fx["team_id"])
    expect(post_scene_generate(client, fx, hdrs=vh), 403, "FORBIDDEN")
    expect(post_episode_generate(client, fx, hdrs=vh), 403, "FORBIDDEN")
    added = client.post(
        f"/api/v1/projects/{fx['project_id']}/members",
        json={"user_id": viewer["id"], "role": "editor"},
        headers=fx["hdrs"],
    )
    expect(added, 201)
    expect(post_scene_generate(client, fx, hdrs=vh), 202)
    assert sent_tasks[-1]["name"] == "storyboard.generate_scene"

    other = seed_episode(client, app_db, suffix="P6O")
    expect(post_scene_generate(client, other, hdrs=fx["hdrs"]), 404, "NOT_FOUND")
    expect(post_episode_generate(client, other, hdrs=fx["hdrs"]), 404, "NOT_FOUND")
    deleted_scene = make_scene(fx["team_id"], fx["episode_id"], order_no=2)
    expect(
        client.delete(f"/api/v1/scenes/{deleted_scene['id']}", headers=fx["hdrs"]), 204
    )
    expect(
        post_scene_generate(client, fx, deleted_scene["id"]), 404, "NOT_FOUND"
    )

    no_route = seed_episode(client, app_db, seed=False, suffix="P6NR")
    expect(post_scene_generate(client, no_route), 409, "NO_ROUTE")
    assert _task_count(app_db, no_route["episode_id"]) == 0
    expect(post_episode_generate(client, no_route), 409, "NO_ROUTE")
    assert _task_count(app_db, no_route["episode_id"]) == 0

    empty = seed_episode(client, app_db, scenes=[], suffix="P6EM")
    empty_resp = post_episode_generate(client, empty)
    expect(empty_resp, 200)
    assert empty_resp.json() == {"tasks": [], "skipped": []}

    for bad in ({"replace": "maybe"}, {"replace": True, "extra": 1}):
        expect(
            post_scene_generate(client, fx, body=bad), 422, "VALIDATION_ERROR"
        )


def test_second_non_replace_task_does_not_append_duplicate_shots(
    project_client: TestClient, app_db: ModuleType, sent_tasks: list[dict[str, Any]]
) -> None:
    client = project_client
    fx = seed_episode(client, app_db, suffix="P6DUP")
    sid = fx["scene_id"]
    first = post_scene_generate(client, fx)
    second = post_scene_generate(client, fx)
    expect(first, 202)
    expect(second, 202)
    task1, task2 = first.json()["task_id"], second.json()["task_id"]
    assert task1 != task2 and len(sent_tasks) == 2

    run_worker(task1)
    run_worker(task2)
    assert [s["order_no"] for s in list_shots(client, fx["hdrs"], sid)] == [1, 2]
    assert task_row(app_db, task1)["status"] == "succeeded"
    row2 = task_row(app_db, task2)
    assert (row2["status"], row2["error_code"], row2["error"]) == (
        "failed", "invalid", "SCENE_HAS_SHOTS"
    )
    assert attempts(app_db, task2) == []
    assert ledgers(app_db, task2) == []
    assert balance(app_db, fx["team_id"]) == Decimal("100.00")
    assert len(audits(app_db, fx["team_id"], "storyboard.generated")) == 1
    failed = audits(app_db, fx["team_id"], "storyboard.generate_failed")
    assert len(failed) == 1 and failed[0].meta["error_code"] == "invalid"
    assert_clean(failed[0].meta)


def test_hook_rechecks_existing_shots_under_episode_lock(
    project_client: TestClient, app_db: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = project_client
    fx = seed_episode(client, app_db, suffix="P6RACE")
    sid = fx["scene_id"]
    resp = post_scene_generate(client, fx)
    expect(resp, 202)
    task_id = resp.json()["task_id"]
    base = adapter([valid_draft()], cost="1.00")

    class _ConcurrentShotLLM(base):  # type: ignore[misc, valid-type]
        def generate_text(self, req: Any) -> Any:
            # Another worker commits a shot after _execute's early check but before the hook.
            create_shot(client, fx["hdrs"], sid, action_desc="Concurrent")
            return super().generate_text(req)

    monkeypatch.setitem(ADAPTERS, "llm_mock", _ConcurrentShotLLM)
    run_worker(task_id)

    shots = list_shots(client, fx["hdrs"], sid)
    assert [s["action_desc"] for s in shots] == ["Concurrent"]
    task = task_row(app_db, task_id)
    assert (task["status"], task["error_code"], task["error"]) == (
        "failed", "invalid", "SCENE_HAS_SHOTS"
    )
    rows = attempts(app_db, task_id)
    assert [(a["status"], a["error_code"], a["error"]) for a in rows] == [
        ("failed", "invalid", "SCENE_HAS_SHOTS")
    ]
    assert Decimal(str(rows[0]["cost_credits"])) == 0
    assert ledgers(app_db, task_id) == []
    assert balance(app_db, fx["team_id"]) == Decimal("100.00")
    assert _scene_status(client, fx, sid) == "draft"


def test_episode_row_lock_serializes_quota_sections(
    project_client: TestClient, app_db: ModuleType
) -> None:
    from app.core.db import with_tenant
    from app.modules.v1.storyboard import storyboard_gen

    fx = seed_episode(project_client, app_db, suffix="P6LK")
    tid = uuid.UUID(fx["team_id"])
    eid = uuid.UUID(fx["episode_id"])
    locked = threading.Event()
    release = threading.Event()
    second_done = threading.Event()

    def _holder() -> None:
        with with_tenant(tid) as session:
            storyboard_gen._lock_episode(session, eid)
            locked.set()
            release.wait(5)

    def _waiter() -> None:
        with with_tenant(tid) as session:
            storyboard_gen._lock_episode(session, eid)
        second_done.set()

    t1 = threading.Thread(target=_holder)
    t1.start()
    assert locked.wait(5)
    t2 = threading.Thread(target=_waiter)
    t2.start()
    time.sleep(0.3)
    assert not second_done.is_set()
    release.set()
    t2.join(5)
    t1.join(5)
    assert second_done.is_set()
