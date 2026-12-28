# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Regression tests for script structuring idempotency, failure cleanup and docs."""

import json
from collections.abc import Iterator
from types import ModuleType
from typing import Any

import pytest
from fastapi.testclient import TestClient
from project_test_support import audits, expect
from script_test_support import P5_PREFIX
from script_test_support import adapter as _adapter
from script_test_support import blocked_payload as _blocked_payload
from script_test_support import fetch_one as _fetch_one
from script_test_support import post_structure as _post_structure
from script_test_support import records as _records
from script_test_support import run_worker as _run_worker
from script_test_support import script_state as _script
from script_test_support import seed_episode as _seed_episode
from script_test_support import structured_payload as _structured_payload
from script_test_support import task_row as _task_row
from sqlalchemy import text
from storyboard_test_support import make_episode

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
def _cleanup_p5_providers(app_db: ModuleType) -> Iterator[None]:
    yield
    with app_db.engine.begin() as conn:
        conn.execute(text("DELETE FROM erik_provider WHERE code LIKE :p"), {"p": f"{P5_PREFIX}%"})


def _task_count(app_db: ModuleType, episode_id: str) -> int:
    row = _fetch_one(
        app_db,
        "SELECT count(*) AS n FROM erik_generation_task WHERE episode_id = :e",
        e=episode_id,
    )
    assert row is not None
    return int(row["n"])


def _requested_audits(app_db: ModuleType, tenant_id: str) -> list[Any]:
    return audits(app_db, tenant_id, "script.structure_requested")


def test_structure_idempotency_replay_conflict_and_header_validation(
    project_client: TestClient, app_db: ModuleType, monkeypatch: pytest.MonkeyPatch,
    sent_tasks: list[dict[str, Any]],
) -> None:
    client = project_client

    # Header absent: no synthetic idempotency key/dedupe to a single task.
    fx = _seed_episode(client, app_db, script="A calm night.")
    first = _post_structure(client, fx)
    expect(first, 202)
    task1 = first.json()["task_id"]
    row1 = _task_row(app_db, task1)
    assert row1["idempotency_key"] is None and row1["idempotency_hash"] is None
    assert len(sent_tasks) == 1
    monkeypatch.setitem(ADAPTERS, "llm_mock", _adapter([_structured_payload("First")]))
    _run_worker(task1)
    assert _script(client, fx)["script_status"] == "structured"
    second = _post_structure(client, fx)
    expect(second, 202)
    task2 = second.json()["task_id"]
    assert task2 != task1
    assert len(sent_tasks) == 2 and sent_tasks[1]["args"] == [task2]
    assert _task_row(app_db, task2)["idempotency_key"] is None
    assert len(_requested_audits(app_db, fx["team_id"])) == 2

    # Same key + same payload replays the original task without audit/enqueue.
    fx2 = _seed_episode(client, app_db, script="A calm night.", suffix="P5I")
    created = _post_structure(client, fx2, idem="idem-replay-1")
    expect(created, 202)
    task_a = created.json()["task_id"]
    assert created.json() == {"task_id": task_a}
    assert sent_tasks[-1] == {
        "name": "script.structure_episode", "args": [task_a], "queue": "llm"
    }
    assert _task_row(app_db, task_a)["idempotency_key"] == "idem-replay-1"
    sent_n = len(sent_tasks)
    assert _task_count(app_db, fx2["episode_id"]) == 1
    assert len(_requested_audits(app_db, fx2["team_id"])) == 1
    assert len(_records(app_db, fx2["episode_id"], "input")) == 1

    replay = _post_structure(client, fx2, idem="idem-replay-1")
    expect(replay, 202)
    assert replay.json() == {"task_id": task_a}
    assert _script(client, fx2)["script_status"] == "structuring"
    assert len(sent_tasks) == sent_n
    assert _task_count(app_db, fx2["episode_id"]) == 1
    assert len(_requested_audits(app_db, fx2["team_id"])) == 1
    assert len(_records(app_db, fx2["episode_id"], "input")) == 1

    monkeypatch.setitem(ADAPTERS, "llm_mock", _adapter([_structured_payload()]))
    _run_worker(task_a)
    assert _script(client, fx2)["script_status"] == "structured"
    replay_done = _post_structure(client, fx2, idem="idem-replay-1")
    expect(replay_done, 202)
    assert replay_done.json() == {"task_id": task_a}
    assert len(sent_tasks) == sent_n
    assert _task_count(app_db, fx2["episode_id"]) == 1
    assert len(_requested_audits(app_db, fx2["team_id"])) == 1
    assert len(_records(app_db, fx2["episode_id"], "input")) == 1

    # Same key + different payload (changed script) -> 409 without side effects.
    reimport = client.post(
        f"/api/v1/episodes/{fx2['episode_id']}/script",
        json={"text": "A different script."}, headers=fx2["hdrs"],
    )
    expect(reimport, 200)
    conflict = _post_structure(client, fx2, idem="idem-replay-1")
    expect(conflict, 409, "IDEMPOTENCY_CONFLICT")
    state = _script(client, fx2)
    assert state["script_status"] == "imported"
    assert state["script_raw"] == "A different script."
    assert state["structured_script"] is None
    assert _task_count(app_db, fx2["episode_id"]) == 1
    assert len(_requested_audits(app_db, fx2["team_id"])) == 1
    assert len(_records(app_db, fx2["episode_id"], "input")) == 1
    assert len(sent_tasks) == sent_n

    # Same key + same script on a different episode -> 409 conflict.
    ep_other = make_episode(client, fx2["hdrs"], fx2["project_id"])
    other_fx = {"episode_id": ep_other["id"], "hdrs": fx2["hdrs"]}
    imported = client.post(
        f"/api/v1/episodes/{ep_other['id']}/script",
        json={"text": "A calm night."}, headers=fx2["hdrs"],
    )
    expect(imported, 200)
    expect(_post_structure(client, other_fx, idem="idem-replay-1"),
           409, "IDEMPOTENCY_CONFLICT")
    assert _task_count(app_db, ep_other["id"]) == 0
    assert _script(client, other_fx)["script_status"] == "imported"
    assert len(sent_tasks) == sent_n

    # Invalid header values are rejected before any write or enqueue.
    fx3 = _seed_episode(client, app_db, script="A calm night.", suffix="P5H")
    for bad_key in ("", "   ", "k" * 201):
        resp = client.post(
            f"/api/v1/episodes/{fx3['episode_id']}/script/structure",
            headers={**fx3["hdrs"], "Idempotency-Key": bad_key},
        )
        expect(resp, 422, "VALIDATION_ERROR")
    assert _task_count(app_db, fx3["episode_id"]) == 0
    assert _script(client, fx3)["script_status"] == "imported"
    assert _records(app_db, fx3["episode_id"]) == []
    assert _requested_audits(app_db, fx3["team_id"]) == []
    assert len(sent_tasks) == sent_n


def test_restructure_failure_clears_stale_structured_script(
    project_client: TestClient, app_db: ModuleType, monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = project_client
    fx = _seed_episode(client, app_db, script="A calm night.", suffix="P5F")
    assert _script(client, fx)["structured_script"] is None

    resp = _post_structure(client, fx)
    expect(resp, 202)
    task1 = resp.json()["task_id"]
    monkeypatch.setitem(ADAPTERS, "llm_mock", _adapter([_structured_payload("Kept")]))
    _run_worker(task1)
    initial = _script(client, fx)
    assert initial["script_status"] == "structured"
    assert initial["structured_script"] is not None

    # Re-structure fails on invalid output twice -> stale script must be cleared.
    resp2 = _post_structure(client, fx)
    expect(resp2, 202)
    task2 = resp2.json()["task_id"]
    assert task2 != task1
    assert _script(client, fx)["script_status"] == "structuring"
    invalid_adapter = _adapter(["not json"], cost="1.00")
    monkeypatch.setitem(ADAPTERS, "llm_mock", invalid_adapter)
    _run_worker(task2)
    assert invalid_adapter.calls == 2
    after_invalid = _script(client, fx)
    assert after_invalid["script_status"] == "imported"
    assert after_invalid["structured_script"] is None
    task2_row = _task_row(app_db, task2)
    assert (task2_row["status"], task2_row["error_code"]) == ("failed", "invalid")
    fail_audits = audits(app_db, fx["team_id"], "script.structure_failed")
    assert len(fail_audits) == 1
    assert fail_audits[0].meta == {
        "episode_id": fx["episode_id"], "task_id": task2,
        "status": "imported", "error_code": "invalid",
    }

    # Build structured state again, then fail re-structure on moderation block.
    resp3 = _post_structure(client, fx)
    expect(resp3, 202)
    task3 = resp3.json()["task_id"]
    monkeypatch.setitem(ADAPTERS, "llm_mock", _adapter([_structured_payload("Fresh")]))
    _run_worker(task3)
    rebuilt = _script(client, fx)
    assert rebuilt["script_status"] == "structured"
    assert rebuilt["structured_script"] is not None

    monkeypatch.setenv("MODERATION_BLOCKLIST", "BLOCK")
    from app.core.config import get_settings

    get_settings.cache_clear()
    try:
        resp4 = _post_structure(client, fx)
        expect(resp4, 202)
        task4 = resp4.json()["task_id"]
        monkeypatch.setitem(ADAPTERS, "llm_mock", _adapter([_blocked_payload()]))
        _run_worker(task4)
    finally:
        monkeypatch.delenv("MODERATION_BLOCKLIST", raising=False)
        get_settings.cache_clear()
    after_blocked = _script(client, fx)
    assert after_blocked["script_status"] == "imported"
    assert after_blocked["structured_script"] is None
    task4_row = _task_row(app_db, task4)
    assert (task4_row["status"], task4_row["error_code"]) == ("failed", "moderation_blocked")
    fail_audits = audits(app_db, fx["team_id"], "script.structure_failed")
    assert len(fail_audits) == 2
    assert fail_audits[1].meta == {
        "episode_id": fx["episode_id"], "task_id": task4,
        "status": "imported", "error_code": "moderation_blocked",
    }
    out_statuses = [r["status"] for r in _records(app_db, fx["episode_id"], "output")]
    assert out_statuses == ["passed", "passed", "blocked"]


def test_blocked_restructure_persists_only_moderation_record(
    project_client: TestClient, app_db: ModuleType, monkeypatch: pytest.MonkeyPatch,
    sent_tasks: list[dict[str, Any]],
) -> None:
    from app.core.config import get_settings

    client = project_client
    script = "A script with BLOCK inside."
    fx = _seed_episode(client, app_db, script=script, suffix="P5B")
    resp = _post_structure(client, fx)
    expect(resp, 202)
    task_id = resp.json()["task_id"]
    monkeypatch.setitem(ADAPTERS, "llm_mock", _adapter([_structured_payload("Saved")]))
    _run_worker(task_id)
    before = _script(client, fx)
    assert before["script_status"] == "structured"
    assert before["structured_script"] is not None
    before_row = _fetch_one(
        app_db,
        "SELECT script_status, script_raw, structured_script::text AS structured, "
        "updated_at FROM erik_episode WHERE id = :id",
        id=fx["episode_id"],
    )
    assert before_row is not None

    monkeypatch.setenv("MODERATION_BLOCKLIST", "BLOCK")
    get_settings.cache_clear()
    try:
        blocked = _post_structure(client, fx)
        expect(blocked, 422, "CONTENT_BLOCKED")
        assert len(sent_tasks) == 1
        after = _script(client, fx)
        assert after == before
        after_row = _fetch_one(
            app_db,
            "SELECT script_status, script_raw, structured_script::text AS structured, "
            "updated_at FROM erik_episode WHERE id = :id",
            id=fx["episode_id"],
        )
        assert after_row == before_row
        assert _task_count(app_db, fx["episode_id"]) == 1
        assert len(_requested_audits(app_db, fx["team_id"])) == 1
        assert len(sent_tasks) == 1
        input_recs = _records(app_db, fx["episode_id"], "input")
        assert [(r["status"], r["provider"]) for r in input_recs] == [
            ("passed", "local"), ("blocked", "local_blocklist")
        ]
        blocked_rec = input_recs[-1]
        assert blocked_rec["policy_version"] == "v1"
        assert blocked_rec["categories"] == [{"category": "local_blocklist"}]
        assert script not in json.dumps(blocked_rec["raw"])
        assert script not in json.dumps(blocked_rec["categories"])
    finally:
        monkeypatch.delenv("MODERATION_BLOCKLIST", raising=False)
        get_settings.cache_clear()


def test_structure_openapi_documents_202_and_idempotency_header(
    project_client: TestClient,
) -> None:
    spec = project_client.app.openapi()
    op = spec["paths"]["/api/v1/episodes/{id}/script/structure"]["post"]
    assert "202" in op["responses"]
    accepted = op["responses"]["202"]
    assert accepted["description"]
    assert accepted["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/StructureAcceptedOut"
    }
    assert "409" in op["responses"]
    assert "IDEMPOTENCY_CONFLICT" in op["responses"]["409"]["description"]

    headers = {p["name"]: p for p in op.get("parameters", []) if p["in"] == "header"}
    assert "Idempotency-Key" in headers
    header = headers["Idempotency-Key"]
    assert header.get("required") in (None, False)
    assert header["description"]
    assert "200" in json.dumps(header["schema"])
    accepted_model = spec["components"]["schemas"]["StructureAcceptedOut"]
    assert set(accepted_model["properties"]) == {"task_id"}


def test_enqueue_failure_compensates_and_idempotent_retry_reenqueues(
    project_client: TestClient, app_db: ModuleType, monkeypatch: pytest.MonkeyPatch,
    sent_tasks: list[dict[str, Any]],
) -> None:
    from app.workers.celery_app import celery_app

    client = project_client
    fx = _seed_episode(client, app_db, script="A calm night.", suffix="P5ENQ")

    def _boom(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("broker down")

    monkeypatch.setattr(celery_app, "send_task", _boom)
    failed = _post_structure(client, fx, idem="enqueue-fail-1")
    expect(failed, 503, "STRUCTURE_ENQUEUE_FAILED")
    task = _fetch_one(
        app_db,
        "SELECT id, status, error_code FROM erik_generation_task "
        "WHERE episode_id = :e ORDER BY created_at DESC LIMIT 1",
        e=fx["episode_id"],
    )
    assert task is not None
    assert (task["status"], task["error_code"]) == ("failed", "enqueue_failed")
    assert _script(client, fx)["script_status"] == "imported"

    def _record(name: str, args: list[Any] | None = None, **kwargs: Any) -> None:
        sent_tasks.append({"name": name, "args": args or [], "queue": kwargs.get("queue")})

    monkeypatch.setattr(celery_app, "send_task", _record)
    retry = _post_structure(client, fx, idem="enqueue-fail-1")
    expect(retry, 202)
    assert retry.json()["task_id"] == str(task["id"])
    retried = _task_row(app_db, str(task["id"]))
    assert retried["status"] == "queued" and retried["error_code"] is None
    assert _script(client, fx)["script_status"] == "structuring"
    assert sent_tasks[-1]["args"] == [str(task["id"])]


def test_import_during_structure_marks_old_task_stale_without_overwrite(
    project_client: TestClient, app_db: ModuleType, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import uuid

    from app.core.db import with_tenant
    from app.modules.v1.project import _episode_service
    from app.providers.base import ProviderResult, ProviderRuntime, TextReq

    client = project_client
    fx = _seed_episode(client, app_db, script="Old script body.", suffix="P5RACE")
    resp = _post_structure(client, fx)
    expect(resp, 202)
    task_id = resp.json()["task_id"]
    new_script = "New script body after import."
    tenant_id = uuid.UUID(fx["team_id"])
    episode_id = uuid.UUID(fx["episode_id"])
    actor_id = uuid.UUID(fx["owner"]["id"])

    class _ImportingAdapter:
        supported_kinds = {"llm"}

        def __init__(self, runtime: ProviderRuntime) -> None:
            self.runtime = runtime

        def generate_text(self, req: TextReq) -> ProviderResult:
            with with_tenant(tenant_id) as session:
                _episode_service.import_script(
                    session,
                    tenant_id=tenant_id,
                    episode_id=episode_id,
                    text=new_script,
                    actor_id=actor_id,
                )
            return ProviderResult(
                content=json.dumps(_structured_payload("Old Scene")),
                raw={},
                duration_ms=4,
                cost_amount=0,
            )

    monkeypatch.setitem(ADAPTERS, "llm_mock", _ImportingAdapter)
    _run_worker(task_id)
    saved = _script(client, fx)
    assert saved["script_raw"] == new_script
    assert saved["script_status"] == "imported"
    assert saved["structured_script"] is None
    task = _task_row(app_db, task_id)
    assert (task["status"], task["error_code"]) == ("failed", "stale")
