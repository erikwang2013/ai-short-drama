# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Regression tests for storyboard ordering, locking, dialogues, generation and quota."""

import threading
import uuid
from collections.abc import Callable, Iterator
from types import ModuleType
from typing import Any

import pytest
from fastapi.testclient import TestClient
from project_test_support import audits, expect
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from storyboard_gen_test_support import (
    P6_PREFIX,
    default_scene,
    post_episode_generate,
    post_scene_generate,
    seed_episode,
)
from storyboard_test_support import (
    base_flow,
    create_shot,
    list_shots,
    prev_next,
    seed_asset,
)

from app.core.errors import AppError


@pytest.fixture(autouse=True)
def sent_tasks(
    project_client: TestClient, app_db: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> Iterator[list[dict[str, Any]]]:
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
    yield calls
    with app_db.engine.begin() as conn:
        conn.execute(
            text("DELETE FROM erik_provider WHERE code LIKE :p"), {"p": f"{P6_PREFIX}%"}
        )


def _set_shot_limit(client: TestClient, hdrs: dict[str, str], limit: int) -> None:
    resp = client.patch(
        "/api/v1/tenants/current",
        json={"settings": {"limits": {"max_shots_per_episode": limit}}},
        headers=hdrs,
    )
    expect(resp, 200)


def _task_count(app_db: ModuleType, episode_id: str) -> int:
    with app_db.engine.connect() as conn:
        value = conn.execute(
            text("SELECT count(*) FROM erik_generation_task WHERE episode_id = :e"),
            {"e": episode_id},
        ).scalar_one()
    return int(value)


def _run_concurrent(*fns: Callable[[], Any]) -> list[tuple[str, Any]]:
    barrier = threading.Barrier(len(fns))
    results: list[tuple[str, Any] | None] = [None] * len(fns)

    def runner(index: int, fn: Callable[[], Any]) -> None:
        barrier.wait(10)
        try:
            results[index] = ("ok", fn())
        except Exception as exc:  # noqa: BLE001
            results[index] = ("err", exc)

    threads = [
        threading.Thread(target=runner, args=(index, fn))
        for index, fn in enumerate(fns)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    assert all(not thread.is_alive() for thread in threads)
    return [result for result in results if result is not None]


def _thread_create(
    tenant_id: str,
    episode_id: str,
    scene_id: str,
    order_no: int | None,
) -> Callable[[], str]:
    def run() -> str:
        from app.core.db import with_tenant
        from app.modules.v1.storyboard import service

        with with_tenant(tenant_id) as session:
            shot = service.create_shot(
                session,
                uuid.UUID(tenant_id),
                uuid.UUID(episode_id),
                uuid.UUID(scene_id),
                order_no=order_no,
                actor_id=None,
            )
            return str(shot.id)

    return run


def _thread_generate(tenant_id: str, scene_id: str, actor_id: str) -> Callable[[], str]:
    def run() -> str:
        from app.core.db import with_tenant
        from app.modules.v1.storyboard import storyboard_gen

        with with_tenant(tenant_id) as session:
            task_id = storyboard_gen.request_scene_generation(
                session,
                tenant_id=uuid.UUID(tenant_id),
                scene_id=uuid.UUID(scene_id),
                actor_id=uuid.UUID(actor_id),
                replace=True,
            )
            assert task_id is not None
            return str(task_id)

    return run


def test_reorder_two_phase_permutation_and_db_index(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    fx = base_flow(client, app_db)
    hdrs, sid = fx["hdrs"], fx["scene_id"]
    a = create_shot(client, hdrs, sid, action_desc="A")
    b = create_shot(client, hdrs, sid, action_desc="B")
    c = create_shot(client, hdrs, sid, action_desc="C")
    d = create_shot(client, hdrs, sid, action_desc="D")
    url = f"/api/v1/scenes/{sid}/shots/reorder"

    first = [d["id"], b["id"], a["id"], c["id"]]
    resp = client.post(url, json={"shot_ids": first}, headers=hdrs)
    expect(resp, 200)
    body = resp.json()
    assert [(s["id"], s["order_no"]) for s in body] == [
        (d["id"], 1), (b["id"], 2), (a["id"], 3), (c["id"], 4)
    ]
    assert prev_next(body) == [
        (None, b["id"]), (d["id"], a["id"]), (b["id"], c["id"]), (a["id"], None)
    ]

    reverse = [c["id"], a["id"], b["id"], d["id"]]
    resp2 = client.post(url, json={"shot_ids": reverse}, headers=hdrs)
    expect(resp2, 200)
    body2 = resp2.json()
    assert [(s["id"], s["order_no"]) for s in body2] == [
        (c["id"], 1), (a["id"], 2), (b["id"], 3), (d["id"], 4)
    ]
    assert prev_next(body2) == [
        (None, a["id"]), (c["id"], b["id"]), (a["id"], d["id"]), (b["id"], None)
    ]

    with app_db.engine.connect() as conn:
        row = conn.execute(
            text("SELECT indexname FROM pg_indexes WHERE indexname = 'shot_scene_order_uq'")
        ).scalar_one()
        assert row == "shot_scene_order_uq"
    with pytest.raises(IntegrityError):
        with app_db.engine.begin() as conn:
            conn.execute(
                text("UPDATE erik_shot SET order_no = 1 WHERE id = :id"),
                {"id": body2[1]["id"]},
            )


def test_shot_order_conflict_on_create_and_restore(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    fx = base_flow(client, app_db)
    hdrs, sid = fx["hdrs"], fx["scene_id"]
    a = create_shot(client, hdrs, sid, action_desc="A")
    b = create_shot(client, hdrs, sid, action_desc="B")
    duplicate = client.post(f"/api/v1/scenes/{sid}/shots", json={"order_no": 1}, headers=hdrs)
    expect(duplicate, 409, "CONFLICT")
    assert [s["id"] for s in list_shots(client, hdrs, sid)] == [a["id"], b["id"]]

    expect(client.delete(f"/api/v1/shots/{a['id']}", headers=hdrs), 204)
    c = create_shot(client, hdrs, sid, action_desc="C", order_no=1)
    conflict = client.post(f"/api/v1/shots/{a['id']}/restore", headers=hdrs)
    expect(conflict, 409, "CONFLICT")
    expect(client.get(f"/api/v1/shots/{a['id']}", headers=hdrs), 404, "NOT_FOUND")
    assert [(s["id"], s["order_no"]) for s in list_shots(client, hdrs, sid)] == [
        (c["id"], 1), (b["id"], 2)
    ]

    expect(client.delete(f"/api/v1/shots/{c['id']}", headers=hdrs), 204)
    restored = client.post(f"/api/v1/shots/{a['id']}/restore", headers=hdrs)
    expect(restored, 200)
    assert restored.json()["order_no"] == 1
    listed = list_shots(client, hdrs, sid)
    assert [(s["id"], s["order_no"]) for s in listed] == [
        (a["id"], 1), (b["id"], 2)
    ]
    assert prev_next(listed) == [(None, b["id"]), (a["id"], None)]


def test_concurrent_shot_create_order_conflict_and_quota(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    fx = base_flow(client, app_db, "RACE")
    results = _run_concurrent(
        _thread_create(fx["team_id"], fx["episode_id"], fx["scene_id"], 7),
        _thread_create(fx["team_id"], fx["episode_id"], fx["scene_id"], 7),
    )
    ok = [value for kind, value in results if kind == "ok"]
    errs = [value for kind, value in results if kind == "err"]
    assert len(ok) == 1 and len(errs) == 1
    assert isinstance(errs[0], AppError)
    assert (errs[0].code, errs[0].status_code) == ("CONFLICT", 409)
    shots = list_shots(client, fx["hdrs"], fx["scene_id"])
    assert [(s["id"], s["order_no"]) for s in shots] == [(ok[0], 7)]

    fx2 = base_flow(client, app_db, "QUOTA")
    _set_shot_limit(client, fx2["hdrs"], 1)
    results2 = _run_concurrent(
        _thread_create(fx2["team_id"], fx2["episode_id"], fx2["scene_id"], None),
        _thread_create(fx2["team_id"], fx2["episode_id"], fx2["scene_id"], None),
    )
    ok2 = [value for kind, value in results2 if kind == "ok"]
    errs2 = [value for kind, value in results2 if kind == "err"]
    assert len(ok2) == 1 and len(errs2) == 1
    assert isinstance(errs2[0], AppError)
    assert (errs2[0].code, errs2[0].status_code) == ("QUOTA_EXCEEDED", 409)
    assert [(s["id"], s["order_no"]) for s in list_shots(client, fx2["hdrs"], fx2["scene_id"])] == [
        (ok2[0], 1)
    ]


def test_reorder_rejects_locked_shot_without_partial_update(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    fx = base_flow(client, app_db)
    hdrs, sid, tid = fx["hdrs"], fx["scene_id"], fx["team_id"]
    a = create_shot(client, hdrs, sid, action_desc="A")
    b = create_shot(client, hdrs, sid, action_desc="B")
    c = create_shot(client, hdrs, sid, action_desc="C")
    before = list_shots(client, hdrs, sid)
    expect(client.post(f"/api/v1/shots/{b['id']}/lock", headers=hdrs), 200)

    url = f"/api/v1/scenes/{sid}/shots/reorder"
    resp = client.post(url, json={"shot_ids": [c["id"], b["id"], a["id"]]}, headers=hdrs)
    expect(resp, 409, "SHOT_LOCKED")
    after = list_shots(client, hdrs, sid)
    assert [(s["id"], s["order_no"]) for s in after] == [
        (s["id"], s["order_no"]) for s in before
    ]
    assert prev_next(after) == prev_next(before)
    assert audits(app_db, tid, "shot.reorder") == []

    expect(client.post(f"/api/v1/shots/{b['id']}/unlock", headers=hdrs), 200)
    ok = client.post(url, json={"shot_ids": [c["id"], b["id"], a["id"]]}, headers=hdrs)
    expect(ok, 200)
    assert [(s["id"], s["order_no"]) for s in ok.json()] == [
        (c["id"], 1), (b["id"], 2), (a["id"], 3)
    ]


def test_dialogue_put_bumps_rev_and_stales_if_match(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    fx = base_flow(client, app_db)
    hdrs = fx["hdrs"]
    char_asset, _ = seed_asset(app_db, fx["team_id"])
    shot = create_shot(client, hdrs, fx["scene_id"], action_desc="Base")
    url = f"/api/v1/shots/{shot['id']}"
    dialogue_url = f"{url}/dialogues"
    put_body = {"items": [{"text": "Hello", "character_id": char_asset}]}

    expect(client.put(dialogue_url, json=put_body, headers=hdrs), 200)
    body = client.get(url, headers=hdrs).json()
    assert body["dialogue"] == "Hello" and body["rev"] == 2

    stale = client.patch(
        url, json={"action_desc": "Old editor"}, headers={**hdrs, "If-Match": "1"}
    )
    expect(stale, 409, "STALE_WRITE")
    ok = client.patch(
        url, json={"action_desc": "Current editor"}, headers={**hdrs, "If-Match": "2"}
    )
    expect(ok, 200)
    assert ok.json()["rev"] == 3 and ok.json()["action_desc"] == "Current editor"

    expect(client.put(dialogue_url, json={"items": []}, headers=hdrs), 200)
    cleared = client.get(url, headers=hdrs).json()
    assert cleared["dialogue"] == "" and cleared["rev"] == 4
    stale2 = client.patch(
        url, json={"action_desc": "Stale again"}, headers={**hdrs, "If-Match": "3"}
    )
    expect(stale2, 409, "STALE_WRITE")

    invalid = client.put(
        dialogue_url,
        json={"items": [{"text": "Nope", "character_id": str(uuid.uuid4())}]},
        headers=hdrs,
    )
    expect(invalid, 422, "INVALID_CHARACTER")
    assert client.get(url, headers=hdrs).json()["rev"] == 4

    expect(client.post(f"{url}/lock", headers=hdrs), 200)
    locked = client.put(dialogue_url, json={"items": [{"text": "Blocked"}]}, headers=hdrs)
    expect(locked, 409, "SHOT_LOCKED")
    current = client.get(url, headers=hdrs).json()
    assert current["rev"] == 4 and current["dialogue"] == ""

    expect(client.post(f"{url}/unlock", headers=hdrs), 200)
    unlocked = client.put(dialogue_url, json={"items": [{"text": "Edited"}]}, headers=hdrs)
    expect(unlocked, 200)
    final = client.get(url, headers=hdrs).json()
    assert final["rev"] == 5 and final["dialogue"] == "Edited"


def test_storyboard_generation_active_task_guard(
    project_client: TestClient, app_db: ModuleType, sent_tasks: list[dict[str, Any]]
) -> None:
    client = project_client
    fx = seed_episode(client, app_db, suffix="SFIXA")
    sid = fx["scene_id"]
    old = create_shot(client, fx["hdrs"], sid, action_desc="Old")
    first = post_scene_generate(client, fx, body={"replace": True})
    expect(first, 202)
    assert len(sent_tasks) == 1
    assert list_shots(client, fx["hdrs"], sid) == []

    again = post_scene_generate(client, fx, body={"replace": True})
    expect(again, 409, "TASK_ALREADY_ACTIVE")
    assert len(sent_tasks) == 1
    assert _task_count(app_db, fx["episode_id"]) == 1
    assert list_shots(client, fx["hdrs"], sid) == []
    trash = client.get(
        f"/api/v1/trash?project_id={fx['project_id']}", headers=fx["hdrs"]
    )
    expect(trash, 200)
    assert old["id"] in {item["id"] for item in trash.json() if item["type"] == "shot"}

    fx2 = seed_episode(
        client,
        app_db,
        scenes=[
            {**default_scene(), "title": "Scene One"},
            {**default_scene(), "title": "Scene Two"},
            {**default_scene(), "title": "Scene Three"},
        ],
        suffix="SFIXF",
    )
    s1, s2, s3 = [scene["id"] for scene in fx2["scenes"]]
    started = post_scene_generate(client, fx2)
    expect(started, 202)
    fan = post_episode_generate(client, fx2)
    expect(fan, 200)
    body = fan.json()
    assert body["skipped"] == [s1]
    assert [task["scene_id"] for task in body["tasks"]] == [s2, s3]
    assert _task_count(app_db, fx2["episode_id"]) == 3
    assert len(sent_tasks) == 4

    fx3 = seed_episode(client, app_db, suffix="SFIXC")
    create_shot(client, fx3["hdrs"], fx3["scene_id"], action_desc="Old")
    results = _run_concurrent(
        _thread_generate(fx3["team_id"], fx3["scene_id"], fx3["owner"]["id"]),
        _thread_generate(fx3["team_id"], fx3["scene_id"], fx3["owner"]["id"]),
    )
    ok = [value for kind, value in results if kind == "ok"]
    errs = [value for kind, value in results if kind == "err"]
    assert len(ok) == 1 and len(errs) == 1
    assert isinstance(errs[0], AppError)
    assert (errs[0].code, errs[0].status_code) == ("TASK_ALREADY_ACTIVE", 409)
    assert _task_count(app_db, fx3["episode_id"]) == 1
    assert list_shots(client, fx3["hdrs"], fx3["scene_id"]) == []
    assert len(audits(app_db, fx3["team_id"], "storyboard.generate_requested")) == 1


def test_direct_shot_paths_enforce_episode_quota(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    fx = base_flow(client, app_db)
    hdrs, sid = fx["hdrs"], fx["scene_id"]
    _set_shot_limit(client, hdrs, 2)

    a = create_shot(client, hdrs, sid, action_desc="A")
    b = create_shot(client, hdrs, sid, action_desc="B")
    over = client.post(f"/api/v1/scenes/{sid}/shots", json={"action_desc": "C"}, headers=hdrs)
    expect(over, 409, "QUOTA_EXCEEDED")
    dup = client.post(f"/api/v1/shots/{a['id']}/duplicate", headers=hdrs)
    expect(dup, 409, "QUOTA_EXCEEDED")
    assert [s["id"] for s in list_shots(client, hdrs, sid)] == [a["id"], b["id"]]

    expect(client.delete(f"/api/v1/shots/{a['id']}", headers=hdrs), 204)
    c = create_shot(client, hdrs, sid, action_desc="C")
    expect(client.post(f"/api/v1/shots/{a['id']}/restore", headers=hdrs), 409, "QUOTA_EXCEEDED")
    expect(client.get(f"/api/v1/shots/{a['id']}", headers=hdrs), 404, "NOT_FOUND")
    assert [s["id"] for s in list_shots(client, hdrs, sid)] == [b["id"], c["id"]]

    expect(client.delete(f"/api/v1/shots/{b['id']}", headers=hdrs), 204)
    restored = client.post(f"/api/v1/shots/{a['id']}/restore", headers=hdrs)
    expect(restored, 200)
    listed = list_shots(client, hdrs, sid)
    assert [(s["id"], s["order_no"]) for s in listed] == [(a["id"], 1), (c["id"], 3)]
    assert prev_next(listed) == [(None, c["id"]), (a["id"], None)]


def test_if_match_boundary_values(
    project_client: TestClient, app_db: ModuleType
) -> None:
    from app.modules.v1.storyboard.router import _parse_if_match

    for raw in (
        "", "   ", "0", "-0", "-1", "+1", "1.0", "1e2", "1 2", "abc",
        "\"\"", "\"0\"", "\"-1\"", "\"abc\"", "\"1a\"", "²", "①", "١",
    ):
        with pytest.raises(AppError) as exc_info:
            _parse_if_match(raw)
        assert (exc_info.value.code, exc_info.value.status_code) == ("VALIDATION_ERROR", 400)
    assert _parse_if_match("2") == 2
    assert _parse_if_match(" 2 ") == 2
    assert _parse_if_match(' "3" ') == 3

    client = project_client
    fx = base_flow(client, app_db)
    hdrs = fx["hdrs"]
    shot = create_shot(client, hdrs, fx["scene_id"])
    url = f"/api/v1/shots/{shot['id']}"
    missing = client.patch(url, json={"action_desc": "x"}, headers=hdrs)
    expect(missing, 428, "PRECONDITION_REQUIRED")
    for raw in ("", " ", "0", "-1", "+1", "1.0", "abc", '"0"', '"-1"', '"abc"'):
        resp = client.patch(
            url, json={"action_desc": "x"}, headers={**hdrs, "If-Match": raw}
        )
        expect(resp, 400, "VALIDATION_ERROR")
    assert client.get(url, headers=hdrs).json()["rev"] == 1

    ok = client.patch(
        url, json={"action_desc": "Quoted"}, headers={**hdrs, "If-Match": '"1"'}
    )
    expect(ok, 200)
    assert ok.json()["rev"] == 2 and ok.json()["action_desc"] == "Quoted"
    stale = client.patch(
        url, json={"action_desc": "Stale"}, headers={**hdrs, "If-Match": '"1"'}
    )
    expect(stale, 409, "STALE_WRITE")


def test_openapi_documents_storyboard_generation_responses(
    project_client: TestClient,
) -> None:
    resp = project_client.get("/openapi.json")
    expect(resp, 200)
    doc = resp.json()

    def resolve(schema: dict[str, Any]) -> dict[str, Any]:
        if "$ref" in schema:
            name = schema["$ref"].rsplit("/", 1)[-1]
            return doc["components"]["schemas"][name]
        return schema

    paths = doc["paths"]
    scene_responses = paths["/api/v1/scenes/{id}/storyboard/generate"]["post"]["responses"]
    assert scene_responses["202"]["description"] == "Storyboard generation task accepted"
    scene_202 = resolve(scene_responses["202"]["content"]["application/json"]["schema"])
    assert {"task_id", "skipped"} <= set(scene_202["properties"])
    assert "200" in scene_responses and "skipped" in scene_responses["200"]["description"]
    assert "application/json" in scene_responses["200"]["content"]

    episode_responses = paths["/api/v1/episodes/{id}/storyboard/generate"]["post"]["responses"]
    assert "202" not in episode_responses
    assert "200" in episode_responses
    assert "skipped" in episode_responses["200"]["description"]
    episode_200 = resolve(episode_responses["200"]["content"]["application/json"]["schema"])
    assert {"tasks", "skipped"} <= set(episode_200["properties"])
