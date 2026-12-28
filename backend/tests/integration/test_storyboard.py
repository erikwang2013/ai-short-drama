# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Integration tests for scene/shot CRUD, optimistic lock, reorder, duplicate (P3)."""

import json
import uuid
from decimal import Decimal
from types import ModuleType
from typing import Any

from fastapi.testclient import TestClient
from project_test_support import assert_clean, audits, dt, expect
from sqlalchemy import text
from storyboard_test_support import (
    SCENE_KEYS,
    SHOT_KEYS,
    assert_if_match_hardening,
    base_flow,
    create_shot,
    list_shots,
    make_scene,
    patch_shot,
    prev_next,
    run_apply_patch_audit_scenario,
    run_batch_update_scenario,
    run_isolation_scenario,
    seed_asset,
)


def test_shot_patch_requires_if_match_and_conflict(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    fx = base_flow(client, app_db)
    hdrs, sid, tid = fx["hdrs"], fx["scene_id"], fx["team_id"]
    base = f"/api/v1/scenes/{sid}/shots"

    first = client.post(base, json={"action_desc": "Open", "shot_size": "wide"}, headers=hdrs)
    expect(first, 201)
    s1 = first.json()
    assert set(s1) == SHOT_KEYS
    assert s1["order_no"] == 1 and s1["status"] == "draft" and s1["rev"] == 1
    assert s1["locked"] is False and s1["prev_shot_id"] is None and s1["next_shot_id"] is None
    assert Decimal(str(s1["duration_sec"])) == Decimal("3")
    assert s1["character_ids"] == [] and s1["continuity_anchor"] == {}
    assert s1["episode_id"] == fx["episode_id"] and s1["project_id"] == fx["project_id"]
    assert s1["scene_id"] == sid and s1["current_version_id"] is None

    s2 = create_shot(client, hdrs, sid)
    assert s2["order_no"] == 2 and s2["prev_shot_id"] == s1["id"]
    expect(client.post(base, json={"order_no": 1}, headers=hdrs), 409, "CONFLICT")
    s5 = create_shot(client, hdrs, sid, order_no=5)
    assert s5["order_no"] == 5
    assert create_shot(client, hdrs, sid)["order_no"] == 6
    listed = list_shots(client, hdrs, sid)
    assert [s["order_no"] for s in listed] == [1, 2, 5, 6]
    assert prev_next(listed) == [
        (None, s2["id"]),
        (s1["id"], s5["id"]),
        (s2["id"], listed[3]["id"]),
        (s5["id"], None),
    ]

    url = f"/api/v1/shots/{s1['id']}"
    expect(
        client.patch(url, json={"action_desc": "x"}, headers=hdrs),
        428,
        "PRECONDITION_REQUIRED",
    )
    for v in ("abc", "0", "-1", "+1", "1.0"):
        bad = client.patch(url, json={"action_desc": "x"}, headers={**hdrs, "If-Match": v})
        expect(bad, 400, "VALIDATION_ERROR")
    assert_if_match_hardening()
    ok = patch_shot(
        client, hdrs, s1["id"], 1, {"action_desc": "New action", "camera_move": "push"}
    )
    expect(ok, 200)
    body = ok.json()
    assert body["rev"] == 2 and body["action_desc"] == "New action"
    assert body["camera_move"] == "push"
    assert dt(body["updated_at"]) >= dt(s1["updated_at"])
    expect(patch_shot(client, hdrs, s1["id"], 1, {"action_desc": "Stale"}), 409, "STALE_WRITE")
    assert client.get(url, headers=hdrs).json()["action_desc"] == "New action"
    again = patch_shot(client, hdrs, s1["id"], 2, {"action_desc": "Second"})
    expect(again, 200)
    assert again.json()["rev"] == 3
    assert client.get(url, headers=hdrs).json()["rev"] == 3

    scene_creates = audits(app_db, tid, "scene.create")
    assert len(scene_creates) == 1
    assert scene_creates[0].meta == {
        "episode_id": fx["episode_id"],
        "order_no": 1,
        "status": "draft",
    }
    shot_creates = audits(app_db, tid, "shot.create")
    assert len(shot_creates) == 4
    assert shot_creates[0].meta == {
        "scene_id": sid,
        "episode_id": fx["episode_id"],
        "order_no": 1,
        "status": "draft",
    }
    updates = audits(app_db, tid, "shot.update")
    assert [r.meta for r in updates] == [
        {"fields": ["action_desc", "camera_move"]},
        {"fields": ["action_desc"]},
    ]
    for row in updates:
        assert row.target_type == "shot" and str(row.target_id) == s1["id"]
        assert_clean(row.meta)
        assert "New action" not in json.dumps(row.meta)


def test_shot_locked_rejects_edit(project_client: TestClient, app_db: ModuleType) -> None:
    client = project_client
    fx = base_flow(client, app_db)
    hdrs, sid, tid = fx["hdrs"], fx["scene_id"], fx["team_id"]
    shot = create_shot(client, hdrs, sid, action_desc="Base")
    url = f"/api/v1/shots/{shot['id']}"

    locked = client.post(f"{url}/lock", headers=hdrs)
    expect(locked, 200)
    body = locked.json()
    assert body["locked"] is True and body["rev"] == 1
    expect(client.post(f"{url}/lock", headers=hdrs), 200)
    expect(patch_shot(client, hdrs, shot["id"], 1, {"action_desc": "No"}), 409, "SHOT_LOCKED")
    expect(patch_shot(client, hdrs, shot["id"], 99, {"action_desc": "No"}), 409, "SHOT_LOCKED")
    expect(client.delete(url, headers=hdrs), 409, "SHOT_LOCKED")
    assert client.get(url, headers=hdrs).json()["action_desc"] == "Base"

    unlocked = client.post(f"{url}/unlock", headers=hdrs)
    expect(unlocked, 200)
    assert unlocked.json()["locked"] is False and unlocked.json()["rev"] == 1
    ok = patch_shot(client, hdrs, shot["id"], 1, {"action_desc": "Edited"})
    expect(ok, 200)
    assert ok.json()["rev"] == 2 and ok.json()["action_desc"] == "Edited"
    expect(client.delete(url, headers=hdrs), 204)
    expect(client.post(f"{url}/lock", headers=hdrs), 404, "NOT_FOUND")
    expect(client.post(f"/api/v1/shots/{uuid.uuid4()}/unlock", headers=hdrs), 404, "NOT_FOUND")

    assert len(audits(app_db, tid, "shot.lock")) == 2
    unlocked_audits = audits(app_db, tid, "shot.unlock")
    assert len(unlocked_audits) == 1
    assert unlocked_audits[0].meta == {"locked": False}
    assert_clean(unlocked_audits[0].meta)


def test_patch_structured_resets_approved_to_storyboard_ready(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    fx = base_flow(client, app_db)
    hdrs = fx["hdrs"]
    shot = create_shot(client, hdrs, fx["scene_id"], action_desc="V1")

    def set_status(status: str, error: str, stage: str) -> None:
        with app_db.engine.begin() as conn:
            conn.execute(
                text(
                    "UPDATE erik_shot SET status = :s, last_error = :e, failed_stage = :f "
                    "WHERE id = :id"
                ),
                {"s": status, "e": error, "f": stage, "id": shot["id"]},
            )

    set_status("approved", "boom", "keyframe")
    ok = patch_shot(client, hdrs, shot["id"], 1, {"action_desc": "V2"})
    expect(ok, 200)
    body = ok.json()
    assert body["status"] == "storyboard_ready" and body["rev"] == 2
    assert body["last_error"] is None and body["failed_stage"] is None

    set_status("rendered", "render fail", "video")
    ok2 = patch_shot(client, hdrs, shot["id"], 2, {"prompt": "new prompt"})
    expect(ok2, 200)
    body2 = ok2.json()
    assert body2["status"] == "storyboard_ready" and body2["rev"] == 3
    assert body2["last_error"] is None and body2["failed_stage"] is None


def test_reorder_maintains_prev_next(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    fx = base_flow(client, app_db)
    hdrs, sid, tid = fx["hdrs"], fx["scene_id"], fx["team_id"]
    a = create_shot(client, hdrs, sid, action_desc="A")
    b = create_shot(client, hdrs, sid, action_desc="B")
    c = create_shot(client, hdrs, sid, action_desc="C")
    listed = list_shots(client, hdrs, sid)
    assert [s["id"] for s in listed] == [a["id"], b["id"], c["id"]]
    assert prev_next(listed) == [(None, b["id"]), (a["id"], c["id"]), (b["id"], None)]

    reorder = f"/api/v1/scenes/{sid}/shots/reorder"
    extra = str(uuid.uuid4())
    for bad in (
        [a["id"], b["id"]],
        [a["id"], b["id"], c["id"], extra],
        [a["id"], a["id"], b["id"]],
        [],
    ):
        expect(
            client.post(reorder, json={"shot_ids": bad}, headers=hdrs),
            422,
            "VALIDATION_ERROR",
        )
    expect(client.post(reorder, json={"shot_ids": "x"}, headers=hdrs), 422)
    expect(client.post(reorder, json={"shot_ids": [a["id"]], "x": 1}, headers=hdrs), 422)

    expect(client.delete(f"/api/v1/shots/{b['id']}", headers=hdrs), 204)
    remaining = list_shots(client, hdrs, sid)
    assert [s["id"] for s in remaining] == [a["id"], c["id"]]
    assert prev_next(remaining) == [(None, c["id"]), (a["id"], None)]
    for bad in ([a["id"], c["id"], b["id"]], [c["id"]], [a["id"], c["id"], extra]):
        resp = client.post(reorder, json={"shot_ids": bad}, headers=hdrs)
        expect(resp, 422, "VALIDATION_ERROR")

    ok = client.post(reorder, json={"shot_ids": [c["id"], a["id"]]}, headers=hdrs)
    expect(ok, 200)
    body = ok.json()
    assert [(s["id"], s["order_no"]) for s in body] == [(c["id"], 1), (a["id"], 2)]
    assert prev_next(body) == [(None, a["id"]), (c["id"], None)]
    listed = list_shots(client, hdrs, sid)
    assert [(s["id"], s["order_no"]) for s in listed] == [(c["id"], 1), (a["id"], 2)]
    assert prev_next(listed) == [(None, a["id"]), (c["id"], None)]

    reorders = audits(app_db, tid, "shot.reorder")
    assert len(reorders) == 1
    assert reorders[0].meta == {"scene_id": sid, "shot_ids": [c["id"], a["id"]]}
    assert_clean(reorders[0].meta)
    expect(client.post("/api/v1/scenes/not-a-uuid/shots/reorder", json={}, headers=hdrs), 422)
    missing = f"/api/v1/scenes/{uuid.uuid4()}/shots/reorder"
    expect(client.post(missing, json={"shot_ids": []}, headers=hdrs), 404, "NOT_FOUND")


def test_duplicate_appends_and_links(project_client: TestClient, app_db: ModuleType) -> None:
    client = project_client
    fx = base_flow(client, app_db)
    hdrs, sid, tid = fx["hdrs"], fx["scene_id"], fx["team_id"]
    asset_id, version_id = seed_asset(app_db, tid)
    asset2, _ = seed_asset(app_db, tid, asset_type="scene", name="S")
    full = {
        "duration_sec": "4.5",
        "shot_size": "close",
        "camera_angle": "low",
        "camera_move": "pan",
        "action_desc": "Run",
        "dialogue": "Hi",
        "emotion": "fear",
        "character_ids": [asset_id],
        "scene_asset_id": asset2,
        "prop_ids": [asset_id],
        "costume_ids": [asset_id],
        "ref_image_ids": [version_id],
        "prompt": "prompt text",
        "negative_prompt": "neg",
        "continuity_anchor": {"axis": "left"},
        "budget_credits": "12.50",
    }
    s1 = create_shot(client, hdrs, sid, **full)
    s2 = create_shot(client, hdrs, sid, action_desc="Second")
    expect(client.post(f"/api/v1/shots/{s1['id']}/lock", headers=hdrs), 200)

    dup = client.post(f"/api/v1/shots/{s1['id']}/duplicate", headers=hdrs)
    expect(dup, 201)
    d = dup.json()
    assert set(d) == SHOT_KEYS
    assert d["id"] != s1["id"] and d["order_no"] == 3
    assert d["status"] == "storyboard_ready" and d["rev"] == 1 and d["locked"] is False
    assert d["current_version_id"] is None and d["last_error"] is None
    assert d["failed_stage"] is None
    assert d["prev_shot_id"] == s2["id"] and d["next_shot_id"] is None
    for key in (
        "scene_id", "episode_id", "project_id", "shot_size", "camera_angle",
        "camera_move", "action_desc", "dialogue", "emotion", "character_ids",
        "scene_asset_id", "prop_ids", "costume_ids", "ref_image_ids", "prompt",
        "negative_prompt", "continuity_anchor",
    ):
        assert d[key] == s1[key], key
    assert Decimal(str(d["duration_sec"])) == Decimal("4.5")
    assert Decimal(str(d["budget_credits"])) == Decimal("12.50")

    listed = list_shots(client, hdrs, sid)
    assert [s["id"] for s in listed] == [s1["id"], s2["id"], d["id"]]
    assert prev_next(listed) == [
        (None, s2["id"]),
        (s1["id"], d["id"]),
        (s2["id"], None),
    ]
    source = client.get(f"/api/v1/shots/{s1['id']}", headers=hdrs).json()
    assert source["locked"] is True and source["status"] == "draft" and source["rev"] == 1

    dups = audits(app_db, tid, "shot.duplicate")
    assert len(dups) == 1
    assert dups[0].meta == {
        "source_shot_id": s1["id"],
        "new_shot_id": d["id"],
        "order_no": 3,
    }
    assert_clean(dups[0].meta)
    missing = f"/api/v1/shots/{uuid.uuid4()}/duplicate"
    expect(client.post(missing, headers=hdrs), 404, "NOT_FOUND")


def test_batch_update_atomic_on_conflict(project_client: TestClient, app_db: ModuleType) -> None:
    run_batch_update_scenario(project_client, app_db)


def test_client_cannot_write_status_or_tenant(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    fx = base_flow(client, app_db)
    hdrs, sid, tid = fx["hdrs"], fx["scene_id"], fx["team_id"]
    shot = create_shot(client, hdrs, sid, action_desc="Base")
    shot_url = f"/api/v1/shots/{shot['id']}"
    scene_url = f"/api/v1/scenes/{sid}"
    forbidden: list[dict[str, Any]] = [
        {"status": "approved"},
        {"current_version_id": str(uuid.uuid4())},
        {"tenant_id": tid},
        {"created_by": fx["owner"]["id"]},
        {"id": str(uuid.uuid4())},
        {"rev": 5},
        {"locked": True},
        {"prev_shot_id": str(uuid.uuid4())},
        {"next_shot_id": str(uuid.uuid4())},
        {"deleted_at": "2026-01-01T00:00:00Z"},
        {"created_at": "2026-01-01T00:00:00Z"},
        {"updated_at": "2026-01-01T00:00:00Z"},
        {"scene_id": sid},
        {"episode_id": fx["episode_id"]},
        {"project_id": fx["project_id"]},
        {"unknown": 1},
    ]
    for body in forbidden:
        expect(
            client.post(f"{scene_url}/shots", json=body, headers=hdrs), 422, "VALIDATION_ERROR"
        )
        expect(patch_shot(client, hdrs, shot["id"], 1, body), 422, "VALIDATION_ERROR")
    invalid_values: list[dict[str, Any]] = [
        {"order_no": 0},
        {"order_no": -1},
        {"duration_sec": "-1"},
        {"duration_sec": "1000"},
        {"budget_credits": "-0.01"},
        {"character_ids": "x"},
        {"continuity_anchor": None},
        {"scene_asset_id": "nope"},
    ]
    for body in invalid_values:
        expect(
            client.post(f"{scene_url}/shots", json=body, headers=hdrs), 422, "VALIDATION_ERROR"
        )
        expect(patch_shot(client, hdrs, shot["id"], 1, body), 422, "VALIDATION_ERROR")
    expect(patch_shot(client, hdrs, shot["id"], 1, {}), 422, "VALIDATION_ERROR")
    expect(patch_shot(client, hdrs, shot["id"], 1, {"order_no": 9}), 422, "VALIDATION_ERROR")
    still = client.get(shot_url, headers=hdrs).json()
    assert still["rev"] == 1 and still["status"] == "draft" and still["action_desc"] == "Base"

    for body in (
        {"status": "storyboard_ready"},
        {"order_no": 2},
        {"tenant_id": tid},
        {"episode_id": fx["episode_id"]},
        {"id": str(uuid.uuid4())},
        {"deleted_at": "2026-01-01T00:00:00Z"},
        {"created_at": "2026-01-01T00:00:00Z"},
        {"updated_at": "2026-01-01T00:00:00Z"},
        {"unknown": 1},
        {},
    ):
        expect(client.patch(scene_url, json=body, headers=hdrs), 422, "VALIDATION_ERROR")
    patched = client.patch(
        scene_url,
        json={
            "title": "New title",
            "location_desc": "Room",
            "time_of_day": "night",
            "summary": "S",
        },
        headers=hdrs,
    )
    expect(patched, 200)
    body = patched.json()
    assert set(body) == SCENE_KEYS
    assert body["title"] == "New title" and body["location_desc"] == "Room"
    assert body["time_of_day"] == "night" and body["summary"] == "S"
    clear = client.patch(scene_url, json={"title": None, "location_desc": None}, headers=hdrs)
    expect(clear, 200)
    assert clear.json()["title"] is None and clear.json()["location_desc"] is None
    assert clear.json()["time_of_day"] == "night"
    assert dt(clear.json()["updated_at"]) >= dt(patched.json()["updated_at"])

    scene_updates = audits(app_db, tid, "scene.update")
    assert [r.meta for r in scene_updates] == [
        {"fields": ["location_desc", "summary", "time_of_day", "title"]},
        {"fields": ["location_desc", "title"]},
    ]
    for row in scene_updates:
        assert_clean(row.meta)
        assert "New title" not in json.dumps(row.meta)
    expect(client.patch(f"/api/v1/scenes/{uuid.uuid4()}", json={"title": "x"}, headers=hdrs), 404)


def test_soft_delete_scene_shot_404_and_restore(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    fx = base_flow(client, app_db)
    hdrs, sid, tid = fx["hdrs"], fx["scene_id"], fx["team_id"]
    ep_id, pid = fx["episode_id"], fx["project_id"]
    a = create_shot(client, hdrs, sid, action_desc="A")
    b = create_shot(client, hdrs, sid, action_desc="B")
    shot_a, shot_b = f"/api/v1/shots/{a['id']}", f"/api/v1/shots/{b['id']}"
    scene_url = f"/api/v1/scenes/{sid}"

    expect(client.delete(shot_a, headers=hdrs), 204)
    expect(client.get(shot_a, headers=hdrs), 404, "NOT_FOUND")
    assert [s["id"] for s in list_shots(client, hdrs, sid)] == [b["id"]]
    trashed = client.get("/api/v1/trash", headers=hdrs).json()
    shot_items = [i for i in trashed if i["type"] == "shot"]
    assert len(shot_items) == 1
    item = shot_items[0]
    assert item["id"] == a["id"] and item["project_id"] == pid
    assert item["episode_id"] == ep_id and item["scene_id"] == sid
    assert item["order_no"] == 1 and item["deleted_at"]
    restored = client.post(f"{shot_a}/restore", headers=hdrs)
    expect(restored, 200)
    assert restored.json()["id"] == a["id"]
    expect(client.post(f"{shot_a}/restore", headers=hdrs), 404, "NOT_FOUND")
    listed = list_shots(client, hdrs, sid)
    assert [s["id"] for s in listed] == [a["id"], b["id"]]
    assert prev_next(listed) == [(None, b["id"]), (a["id"], None)]

    # Delete a shot, then its scene: hidden until the scene returns.
    expect(client.delete(shot_a, headers=hdrs), 204)
    expect(client.delete(scene_url, headers=hdrs), 204)
    expect(client.get(f"{scene_url}/shots", headers=hdrs), 404, "NOT_FOUND")
    expect(client.get(shot_b, headers=hdrs), 404, "NOT_FOUND")
    expect(patch_shot(client, hdrs, b["id"], 1, {"action_desc": "x"}), 404)
    expect(client.patch(scene_url, json={"title": "x"}, headers=hdrs), 404)
    expect(client.delete(scene_url, headers=hdrs), 404)
    expect(client.post(f"{shot_a}/restore", headers=hdrs), 404, "NOT_FOUND")
    assert client.get(f"/api/v1/episodes/{ep_id}/scenes", headers=hdrs).json() == []
    trashed = client.get("/api/v1/trash", headers=hdrs).json()
    scene_items = [i for i in trashed if i["type"] == "scene"]
    assert [(i["id"], i["project_id"], i["episode_id"]) for i in scene_items] == [
        (sid, pid, ep_id)
    ]
    by_proj = client.get("/api/v1/trash", params={"project_id": pid}, headers=hdrs).json()
    assert any(i["type"] == "scene" and i["id"] == sid for i in by_proj)

    back = client.post(f"{scene_url}/restore", headers=hdrs)
    expect(back, 200)
    assert back.json()["id"] == sid and back.json()["order_no"] == 1
    assert client.get(shot_b, headers=hdrs).status_code == 200
    expect(client.post(f"{shot_a}/restore", headers=hdrs), 200)
    listed = list_shots(client, hdrs, sid)
    assert [s["id"] for s in listed] == [a["id"], b["id"]]
    assert prev_next(listed) == [(None, b["id"]), (a["id"], None)]

    # Scene order conflict on restore, then parent episode deleted.
    s2 = make_scene(tid, ep_id, order_no=2, title="Two")
    expect(client.delete(scene_url, headers=hdrs), 204)
    replacement = make_scene(tid, ep_id, order_no=1, title="Replacement")
    expect(client.post(f"{scene_url}/restore", headers=hdrs), 409, "CONFLICT")
    expect(client.delete(f"/api/v1/scenes/{replacement['id']}", headers=hdrs), 204)
    expect(client.delete(f"/api/v1/episodes/{ep_id}", headers=hdrs), 204)
    expect(client.post(f"{scene_url}/restore", headers=hdrs), 404, "NOT_FOUND")
    expect(client.get(f"/api/v1/episodes/{ep_id}/scenes", headers=hdrs), 404)
    expect(client.post(f"/api/v1/episodes/{ep_id}/restore", headers=hdrs), 200)
    expect(client.post(f"{scene_url}/restore", headers=hdrs), 200)
    scenes = client.get(f"/api/v1/episodes/{ep_id}/scenes", headers=hdrs)
    expect(scenes, 200)
    assert [s["id"] for s in scenes.json()] == [sid, s2["id"]]

    scene_deletes = audits(app_db, tid, "scene.delete")
    assert [str(r.target_id) for r in scene_deletes] == [sid, sid, replacement["id"]]
    scene_restores = audits(app_db, tid, "scene.restore")
    assert [str(r.target_id) for r in scene_restores] == [sid, sid]
    shot_deletes = audits(app_db, tid, "shot.delete")
    assert [str(r.target_id) for r in shot_deletes] == [a["id"], a["id"]]
    shot_restores = audits(app_db, tid, "shot.restore")
    assert [str(r.target_id) for r in shot_restores] == [a["id"], a["id"]]
    for row in [*scene_deletes, *scene_restores, *shot_deletes, *shot_restores]:
        assert_clean(row.meta)


def test_shot_fields_tenant_isolation(project_client: TestClient, app_db: ModuleType) -> None:
    run_isolation_scenario(project_client, app_db)


def test_apply_shot_patch_audits_without_actor_and_rolls_back(
    project_client: TestClient, app_db: ModuleType
) -> None:
    run_apply_patch_audit_scenario(project_client, app_db)
