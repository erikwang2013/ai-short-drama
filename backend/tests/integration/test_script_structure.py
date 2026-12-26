# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Integration tests for script structuring task, structured edit and confirm (P5)."""

import hashlib
import json
from collections.abc import Iterator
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
    member,
)
from script_test_support import P5_PREFIX
from script_test_support import TransientPrimaryAdapter as _TransientPrimaryAdapter
from script_test_support import adapter as _adapter
from script_test_support import attempts as _attempts
from script_test_support import blocked_payload as _blocked_payload
from script_test_support import fetch_one as _fetch_one
from script_test_support import ledgers as _ledgers
from script_test_support import post_structure as _post_structure
from script_test_support import records as _records
from script_test_support import run_worker as _run_worker
from script_test_support import script_state as _script
from script_test_support import seed_episode as _seed_episode
from script_test_support import structured_payload as _structured_payload
from script_test_support import task_row as _task_row
from sqlalchemy import text
from storyboard_test_support import SCENE_KEYS, make_episode, make_scene

from app.providers.base import ProviderError
from app.providers.registry import ADAPTERS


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
def _cleanup_p5_providers(app_db: ModuleType) -> Iterator[None]:
    yield
    with app_db.engine.begin() as conn:
        conn.execute(text("DELETE FROM erik_provider WHERE code LIKE :p"), {"p": f"{P5_PREFIX}%"})


def test_structure_task_worker_success(
    project_client: TestClient, app_db: ModuleType, sent_tasks: list[dict[str, Any]]
) -> None:
    client = project_client
    script = "INT. ROOM - NIGHT\nA calm conversation."
    fx = _seed_episode(client, app_db, script=script)
    resp = _post_structure(client, fx)
    expect(resp, 202)
    assert set(resp.json()) == {"task_id"}
    task_id = resp.json()["task_id"]
    assert sent_tasks == [{"name": "script.structure_episode", "args": [task_id], "queue": "llm"}]
    assert _script(client, fx)["script_status"] == "structuring"

    task = _task_row(app_db, task_id)
    assert (task["kind"], task["purpose"], task["status"]) == (
        "script_structure", "script_structure", "queued"
    )
    assert str(task["episode_id"]) == fx["episode_id"]
    assert str(task["project_id"]) == fx["project_id"]
    assert str(task["created_by"]) == fx["owner"]["id"]
    assert "structured_script" in task["prompt"] and script in task["prompt"]
    snap = task["input_snapshot"]
    assert snap["script_hash"] == hashlib.sha256(script.encode()).hexdigest()
    assert snap["episode_id"] == fx["episode_id"]
    assert snap["candidates"][0]["provider_model_id"] == fx["route"]["model_id"]
    assert (task["provider"], task["model"]) == (
        fx["route"]["provider_code"], fx["route"]["model_key"]
    )
    in_recs = _records(app_db, fx["episode_id"], "input")
    assert len(in_recs) == 1 and in_recs[0]["status"] == "passed"
    assert (in_recs[0]["target_type"], in_recs[0]["provider"], in_recs[0]["policy_version"]) == (
        "script", "local", "v1"
    )
    assert in_recs[0]["categories"] == [] and script not in json.dumps(in_recs[0]["raw"])
    req_audit = audits(app_db, fx["team_id"], "script.structure_requested")
    assert len(req_audit) == 1
    assert req_audit[0].meta == {
        "episode_id": fx["episode_id"], "task_id": task_id, "status": "structuring"
    }
    assert str(req_audit[0].actor_id) == fx["owner"]["id"]
    assert_clean(req_audit[0].meta)

    _run_worker(task_id)
    saved = _script(client, fx)
    assert saved["script_status"] == "structured"
    from app.modules.v1.script.schemas import StructuredScript

    structured = StructuredScript.model_validate(saved["structured_script"])
    assert len(structured.scenes) >= 2
    assert saved["structured_script"] == structured.model_dump(mode="json")
    done = _task_row(app_db, task_id)
    assert done["status"] == "succeeded" and done["error_code"] is None
    assert Decimal(str(done["cost_amount"])) == 0 and Decimal(str(done["cost_credits"])) == 0
    assert "structured_script" in done["output"]["content"]
    attempts = _attempts(app_db, task_id)
    assert [(a["attempt_no"], a["status"], str(a["provider_model_id"])) for a in attempts] == [
        (1, "succeeded", fx["route"]["model_id"])
    ]
    ledgers = _ledgers(app_db, task_id)
    assert len(ledgers) == 1 and ledgers[0]["kind"] == "consume"
    assert Decimal(str(ledgers[0]["amount"])) == 0
    out_recs = _records(app_db, fx["episode_id"], "output")
    assert len(out_recs) == 1 and out_recs[0]["status"] == "passed"
    assert out_recs[0]["policy_version"] == "v1"
    assert done["output"]["content"] not in json.dumps(out_recs[0]["raw"])
    done_audit = audits(app_db, fx["team_id"], "script.structured")
    assert len(done_audit) == 1
    assert done_audit[0].meta == {
        "episode_id": fx["episode_id"], "task_id": task_id, "status": "structured"
    }
    assert_clean(done_audit[0].meta)


def test_structure_blocked_input_returns_422_without_task(
    project_client: TestClient, app_db: ModuleType, blocklist: None,
    sent_tasks: list[dict[str, Any]],
) -> None:
    client = project_client
    script = "This script mentions BLOCK in the text."
    fx = _seed_episode(client, app_db, script=script)
    expect(_post_structure(client, fx), 422, "CONTENT_BLOCKED")
    assert sent_tasks == []
    assert _fetch_one(
        app_db, "SELECT id FROM erik_generation_task WHERE episode_id = :e", e=fx["episode_id"]
    ) is None
    assert _script(client, fx)["script_status"] == "imported"
    recs = _records(app_db, fx["episode_id"], "input")
    assert len(recs) == 1
    assert (recs[0]["status"], recs[0]["provider"], recs[0]["policy_version"]) == (
        "blocked", "local_blocklist", "v1"
    )
    assert recs[0]["categories"] == [{"category": "local_blocklist"}]
    assert script not in json.dumps(recs[0]["raw"])
    assert script not in json.dumps(recs[0]["categories"])


def test_structure_blocked_output_fails_task(
    project_client: TestClient, app_db: ModuleType, blocklist: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = project_client
    fx = _seed_episode(client, app_db, script="A calm night scene.")
    resp = _post_structure(client, fx)
    expect(resp, 202)
    task_id = resp.json()["task_id"]
    monkeypatch.setitem(ADAPTERS, "llm_mock", _adapter([_blocked_payload()], cost="1.00"))
    _run_worker(task_id)

    saved = _script(client, fx)
    assert saved["script_status"] == "imported" and saved["structured_script"] is None
    task = _task_row(app_db, task_id)
    assert (task["status"], task["error_code"]) == ("failed", "moderation_blocked")
    assert Decimal(str(task["cost_amount"])) == Decimal("1.000000")
    assert Decimal(str(task["cost_credits"])) == 0
    attempts = _attempts(app_db, task_id)
    assert len(attempts) == 1 and attempts[0]["status"] == "failed"
    assert attempts[0]["error_code"] == "moderation_blocked"
    assert Decimal(str(attempts[0]["cost_amount"])) == Decimal("1.000000")
    assert Decimal(str(attempts[0]["cost_credits"])) == 0
    assert _ledgers(app_db, task_id) == []
    out_recs = _records(app_db, fx["episode_id"], "output")
    assert len(out_recs) == 1
    assert (out_recs[0]["status"], out_recs[0]["provider"]) == ("blocked", "local_blocklist")
    assert "BLOCK" not in json.dumps(out_recs[0]["raw"])
    assert "BLOCK" not in json.dumps(out_recs[0]["categories"])
    fail_audit = audits(app_db, fx["team_id"], "script.structure_failed")
    assert len(fail_audit) == 1
    assert fail_audit[0].meta == {
        "episode_id": fx["episode_id"], "task_id": task_id,
        "status": "imported", "error_code": "moderation_blocked",
    }
    assert_clean(fail_audit[0].meta)


def test_structure_invalid_json_retry_and_exhaustion(
    project_client: TestClient, app_db: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = project_client
    fx = _seed_episode(client, app_db, script="A quiet night.")
    resp = _post_structure(client, fx)
    expect(resp, 202)
    task_id = resp.json()["task_id"]
    adapter = _adapter(["not json at all", _structured_payload()], cost="1.00")
    monkeypatch.setitem(ADAPTERS, "llm_mock", adapter)
    _run_worker(task_id)

    assert adapter.calls == 2
    assert _script(client, fx)["script_status"] == "structured"
    task = _task_row(app_db, task_id)
    assert task["status"] == "succeeded" and task["error_code"] is None
    assert Decimal(str(task["cost_amount"])) == Decimal("2.000000")
    assert Decimal(str(task["cost_credits"])) == Decimal("10.00")
    attempts = _attempts(app_db, task_id)
    assert [(a["attempt_no"], a["status"], a["error_code"]) for a in attempts] == [
        (1, "failed", "invalid"), (2, "succeeded", None)
    ]
    assert Decimal(str(attempts[0]["cost_amount"])) == Decimal("1.000000")
    assert Decimal(str(attempts[0]["cost_credits"])) == 0
    assert Decimal(str(attempts[1]["cost_credits"])) == Decimal("10.00")
    ledgers = _ledgers(app_db, task_id)
    assert len(ledgers) == 1 and Decimal(str(ledgers[0]["amount"])) == Decimal("-10.00")
    assert Decimal(str(ledgers[0]["balance_after"])) == Decimal("90.00")

    fx2 = _seed_episode(client, app_db, script="A quiet night.", suffix="P5X")
    resp2 = _post_structure(client, fx2)
    expect(resp2, 202)
    task2 = resp2.json()["task_id"]
    bad_adapter = _adapter(["still not json"], cost="1.00")
    monkeypatch.setitem(ADAPTERS, "llm_mock", bad_adapter)
    _run_worker(task2)
    assert bad_adapter.calls == 2
    assert _script(client, fx2)["script_status"] == "imported"
    task2_row = _task_row(app_db, task2)
    assert (task2_row["status"], task2_row["error_code"]) == ("failed", "invalid")
    assert Decimal(str(task2_row["cost_amount"])) == Decimal("2.000000")
    assert Decimal(str(task2_row["cost_credits"])) == 0
    attempts2 = _attempts(app_db, task2)
    assert [(a["attempt_no"], a["status"], a["error_code"]) for a in attempts2] == [
        (1, "failed", "invalid"), (2, "failed", "invalid")
    ]
    assert _ledgers(app_db, task2) == []
    fail_audit = audits(app_db, fx2["team_id"], "script.structure_failed")
    assert len(fail_audit) == 1 and fail_audit[0].meta["error_code"] == "invalid"
    assert_clean(fail_audit[0].meta)


def test_structure_transient_fallback_and_content_error_no_fallback(
    project_client: TestClient, app_db: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = project_client
    fx = _seed_episode(client, app_db, script="A calm night.", second_route=True)
    resp = _post_structure(client, fx)
    expect(resp, 202)
    task_id = resp.json()["task_id"]
    _TransientPrimaryAdapter.calls = 0
    monkeypatch.setitem(ADAPTERS, "llm_mock", _TransientPrimaryAdapter)
    _run_worker(task_id)

    assert _TransientPrimaryAdapter.calls == 2
    assert _script(client, fx)["script_status"] == "structured"
    task = _task_row(app_db, task_id)
    assert task["status"] == "succeeded"
    assert (task["provider"], task["model"]) == (
        fx["route"]["fallback_provider_code"], fx["route"]["fallback_model_key"]
    )
    attempts = _attempts(app_db, task_id)
    assert [
        (a["attempt_no"], a["status"], a["error_code"], str(a["provider_model_id"]))
        for a in attempts
    ] == [
        (1, "failed", "transient", fx["route"]["model_id"]),
        (2, "succeeded", None, fx["route"]["fallback_model_id"]),
    ]

    fx2 = _seed_episode(client, app_db, script="A calm night.", second_route=True, suffix="P5C")
    resp2 = _post_structure(client, fx2)
    expect(resp2, 202)
    task2 = resp2.json()["task_id"]
    content_adapter = _adapter(
        [ProviderError("content", "blocked by provider policy")], cost="1.00"
    )
    monkeypatch.setitem(ADAPTERS, "llm_mock", content_adapter)
    _run_worker(task2)
    assert content_adapter.calls == 1
    assert _script(client, fx2)["script_status"] == "imported"
    task2_row = _task_row(app_db, task2)
    assert (task2_row["status"], task2_row["error_code"]) == ("failed", "content")
    attempts2 = _attempts(app_db, task2)
    assert [(a["attempt_no"], a["status"], a["error_code"]) for a in attempts2] == [
        (1, "failed", "content")
    ]


def test_patch_structured_script_and_get(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    fx = _seed_episode(client, app_db)
    resp = _post_structure(client, fx)
    expect(resp, 202)
    _run_worker(resp.json()["task_id"])
    assert _script(client, fx)["script_status"] == "structured"

    payload = _structured_payload("Edited Scene")
    url = f"/api/v1/episodes/{fx['episode_id']}/script/structured"
    patched = client.patch(url, json=payload, headers=fx["hdrs"])
    expect(patched, 200)
    assert patched.json() == {"structured_script": payload, "script_status": "structured"}
    after = _script(client, fx)
    assert after["structured_script"] == payload and after["script_status"] == "structured"
    edit_audit = audits(app_db, fx["team_id"], "script.structured_edit")
    assert len(edit_audit) == 1
    assert edit_audit[0].meta == {"episode_id": fx["episode_id"], "status": "structured"}
    assert_clean(edit_audit[0].meta)

    for bad in (
        {},
        {"scenes": []},
        {"scenes": [{"title": "Only title"}]},
        {"scenes": [payload["scenes"][0]], "extra": 1},
        {"scenes": [{**payload["scenes"][0], "dialogues": [{"character": "A"}]}]},
    ):
        expect(client.patch(url, json=bad, headers=fx["hdrs"]), 422, "VALIDATION_ERROR")

    empty = make_episode(client, fx["hdrs"], fx["project_id"], order_no=2)
    expect(
        client.patch(
            f"/api/v1/episodes/{empty['id']}/script/structured", json=payload, headers=fx["hdrs"]
        ),
        409,
        "STATE_CONFLICT",
    )
    _, vtokens, _ = member(client, app_db, fx["team_id"], "viewer")
    expect(
        client.patch(url, json=payload, headers=headers(vtokens, fx["team_id"])),
        403,
        "FORBIDDEN",
    )
    other = _seed_episode(client, app_db, suffix="Other")
    expect(
        client.patch(
            f"/api/v1/episodes/{other['episode_id']}/script/structured",
            json=payload, headers=fx["hdrs"],
        ),
        404,
        "NOT_FOUND",
    )


def test_confirm_creates_scenes_in_order_and_rejects_reconfirm(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    fx = _seed_episode(client, app_db)
    resp = _post_structure(client, fx)
    expect(resp, 202)
    _run_worker(resp.json()["task_id"])
    script = _script(client, fx)
    assert script["script_status"] == "structured"
    scene_specs = script["structured_script"]["scenes"]
    assert len(scene_specs) >= 2

    url = f"/api/v1/episodes/{fx['episode_id']}/script/confirm"
    confirmed = client.post(url, headers=fx["hdrs"])
    expect(confirmed, 200)
    scenes = confirmed.json()
    assert len(scenes) == len(scene_specs)
    assert all(set(scene) == SCENE_KEYS for scene in scenes)
    assert [s["order_no"] for s in scenes] == list(range(1, len(scene_specs) + 1))
    for scene, spec in zip(scenes, scene_specs, strict=True):
        assert scene["episode_id"] == fx["episode_id"]
        assert (scene["title"], scene["location_desc"], scene["time_of_day"]) == (
            spec["title"], spec["location"], spec["time_of_day"]
        )
        assert scene["summary"] == spec["summary"] and scene["status"] == "draft"
    assert _script(client, fx)["script_status"] == "confirmed"
    confirm_audit = audits(app_db, fx["team_id"], "script.confirm")
    assert len(confirm_audit) == 1
    assert confirm_audit[0].meta == {
        "episode_id": fx["episode_id"], "scene_count": len(scene_specs), "status": "confirmed"
    }
    assert_clean(confirm_audit[0].meta)
    scene_audits = audits(app_db, fx["team_id"], "scene.create")
    assert [a.meta["order_no"] for a in scene_audits] == list(range(1, len(scene_specs) + 1))

    expect(client.post(url, headers=fx["hdrs"]), 409, "SCENES_EXIST")
    expect(
        client.patch(
            f"/api/v1/episodes/{fx['episode_id']}/script/structured",
            json=_structured_payload("Changed"), headers=fx["hdrs"],
        ),
        409,
        "STATE_CONFLICT",
    )
    assert len(audits(app_db, fx["team_id"], "script.confirm")) == 1

    fx2 = _seed_episode(client, app_db, suffix="P5S")
    resp2 = _post_structure(client, fx2)
    expect(resp2, 202)
    _run_worker(resp2.json()["task_id"])
    make_scene(fx2["team_id"], fx2["episode_id"], order_no=1, title="Preexisting")
    expect(
        client.post(f"/api/v1/episodes/{fx2['episode_id']}/script/confirm", headers=fx2["hdrs"]),
        409,
        "SCENES_EXIST",
    )
    assert _script(client, fx2)["script_status"] == "structured"
    listed = client.get(f"/api/v1/episodes/{fx2['episode_id']}/scenes", headers=fx2["hdrs"])
    expect(listed, 200)
    assert [s["title"] for s in listed.json()] == ["Preexisting"]


def test_structure_permissions_states_and_no_route(
    project_client: TestClient, app_db: ModuleType, sent_tasks: list[dict[str, Any]]
) -> None:
    client = project_client
    fx = _seed_episode(client, app_db, script="A calm night.")
    expect(client.post(f"/api/v1/episodes/{fx['episode_id']}/script/structure"), 401)
    for role in ("viewer", "reviewer"):
        _, tokens, _ = member(client, app_db, fx["team_id"], role)
        expect(_post_structure(client, fx, headers(tokens, fx["team_id"])), 403, "FORBIDDEN")

    viewer, vtokens, _ = member(client, app_db, fx["team_id"], "viewer")
    added = client.post(
        f"/api/v1/projects/{fx['project_id']}/members",
        json={"user_id": viewer["id"], "role": "editor"}, headers=fx["hdrs"],
    )
    expect(added, 201)
    expect(_post_structure(client, fx, hdrs=headers(vtokens, fx["team_id"])), 202)
    assert sent_tasks[-1]["name"] == "script.structure_episode"
    expect(_post_structure(client, fx), 409, "STATE_CONFLICT")

    empty = make_episode(client, fx["hdrs"], fx["project_id"], order_no=2)
    expect(
        _post_structure(client, {"episode_id": empty["id"]}, hdrs=fx["hdrs"]),
        409,
        "STATE_CONFLICT",
    )
    other = _seed_episode(client, app_db, suffix="Other")
    expect(_post_structure(client, other, hdrs=fx["hdrs"]), 404, "NOT_FOUND")

    deleted = make_episode(client, fx["hdrs"], fx["project_id"], order_no=3)
    expect(
        client.post(
            f"/api/v1/episodes/{deleted['id']}/script", json={"text": "INT. X"},
            headers=fx["hdrs"],
        ),
        200,
    )
    expect(client.delete(f"/api/v1/episodes/{deleted['id']}", headers=fx["hdrs"]), 204)
    expect(
        _post_structure(client, {"episode_id": deleted["id"]}, hdrs=fx["hdrs"]),
        404,
        "NOT_FOUND",
    )

    no_route = _seed_episode(client, app_db, script="A calm night.", seed=False, suffix="NoR")
    expect(_post_structure(client, no_route), 409, "NO_ROUTE")
    assert _script(client, no_route)["script_status"] == "imported"
    assert _fetch_one(
        app_db,
        "SELECT id FROM erik_generation_task WHERE episode_id = :e",
        e=no_route["episode_id"],
    ) is None
