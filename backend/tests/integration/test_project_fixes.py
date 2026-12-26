# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Regression tests for project/episode/trash/preflight defect fixes."""

import uuid
from datetime import datetime, timezone
from types import ModuleType
from typing import Any

from fastapi.testclient import TestClient
from project_test_support import (
    expect,
    headers,
    member,
    owner_team,
    project,
    scalar,
)
from sqlalchemy import text
from storyboard_test_support import create_shot, make_episode, make_scene


def _deleted_at(app_db: ModuleType, table: str, row_id: str) -> Any:
    return scalar(
        app_db, f"SELECT deleted_at FROM erik_{table} WHERE id = :id", id=row_id
    )


def test_trash_pagination_order_filter_and_bounds(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    _owner, tokens, team_id = owner_team(client, "TrashPage")
    hdrs = headers(tokens, team_id)
    pid = project(client, hdrs, "Paged Drama")["id"]
    pid2 = project(client, hdrs, "Other Drama")["id"]
    ep_ids = [make_episode(client, hdrs, pid, title=f"Ep {i}")["id"] for i in range(4)]
    ep_other = make_episode(client, hdrs, pid2, title="Other Ep")["id"]
    for ep_id in [*ep_ids, ep_other]:
        expect(client.delete(f"/api/v1/episodes/{ep_id}", headers=hdrs), 204)

    times = {
        ep_ids[0]: datetime(2026, 1, 1, tzinfo=timezone.utc),
        ep_ids[1]: datetime(2026, 1, 2, tzinfo=timezone.utc),
        ep_ids[2]: datetime(2026, 1, 2, tzinfo=timezone.utc),
        ep_ids[3]: datetime(2026, 1, 4, tzinfo=timezone.utc),
        ep_other: datetime(2026, 1, 10, tzinfo=timezone.utc),
    }
    with app_db.engine.begin() as conn:
        for ep_id, ts in times.items():
            conn.execute(
                text("UPDATE erik_episode SET deleted_at = :ts WHERE id = :id"),
                {"ts": ts, "id": ep_id},
            )
    tie = sorted([ep_ids[1], ep_ids[2]], key=lambda x: uuid.UUID(x), reverse=True)
    expected = [ep_ids[3], *tie, ep_ids[0]]

    def ids(params: dict[str, Any] | None = None) -> list[str]:
        resp = client.get("/api/v1/trash", params=params, headers=hdrs)
        expect(resp, 200)
        return [item["id"] for item in resp.json()]

    assert ids({"project_id": pid}) == expected
    assert ids({"project_id": pid, "limit": 2}) == expected[:2]
    assert ids({"project_id": pid, "limit": 2, "offset": 2}) == expected[2:]
    assert ids({"project_id": pid, "limit": 1, "offset": 1}) == [expected[1]]
    assert ids({"project_id": pid, "offset": 10}) == []
    assert ids({"project_id": pid2}) == [ep_other]
    assert ids({"limit": 2}) == [ep_other, ep_ids[3]]
    assert ids({"limit": 1}) == [ep_other]
    assert ids({"limit": 100, "offset": 0, "project_id": pid}) == expected

    for bad in (
        {"limit": 0},
        {"limit": 101},
        {"limit": -1},
        {"limit": "x"},
        {"offset": -1},
        {"offset": "x"},
    ):
        expect(client.get("/api/v1/trash", params=bad, headers=hdrs), 422, "VALIDATION_ERROR")

    params = {
        p["name"]: p
        for p in client.app.openapi()["paths"]["/api/v1/trash"]["get"]["parameters"]
    }
    assert {"project_id", "limit", "offset"} <= set(params)
    assert params["limit"]["schema"]["default"] == 50
    assert params["limit"]["schema"]["minimum"] == 1
    assert params["limit"]["schema"]["maximum"] == 100
    assert params["offset"]["schema"]["default"] == 0
    assert params["offset"]["schema"]["minimum"] == 0


def test_delete_restore_permission_symmetry(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    _owner, tokens, team_id = owner_team(client, "Sym")
    hdrs = headers(tokens, team_id)
    pid = project(client, hdrs, "Symmetry Drama")["id"]
    purl = f"/api/v1/projects/{pid}"

    ed, ed_tokens, _ = member(client, app_db, team_id, "editor")
    _rv, rv_tokens, _ = member(client, app_db, team_id, "reviewer")
    _vw, vw_tokens, _ = member(client, app_db, team_id, "viewer")
    proj_ed, proj_ed_tokens, _ = member(client, app_db, team_id, "viewer")
    proj_mgr, proj_mgr_tokens, _ = member(client, app_db, team_id, "viewer")
    for user, role in ((proj_ed, "editor"), (proj_mgr, "manager")):
        added = client.post(
            f"{purl}/members", json={"user_id": user["id"], "role": role}, headers=hdrs
        )
        expect(added, 201)

    insufficient = [
        headers(ed_tokens, team_id),
        headers(rv_tokens, team_id),
        headers(vw_tokens, team_id),
        headers(proj_ed_tokens, team_id),
    ]
    for bad_hdrs in insufficient:
        expect(client.delete(purl, headers=bad_hdrs), 403, "FORBIDDEN")
        expect(client.delete(purl, headers=hdrs), 204)
        expect(client.post(f"{purl}/restore", headers=bad_hdrs), 403, "FORBIDDEN")
        expect(client.post(f"{purl}/restore", headers=hdrs), 200)
    mgr_hdrs = headers(proj_mgr_tokens, team_id)
    expect(client.delete(purl, headers=mgr_hdrs), 204)
    expect(client.post(f"{purl}/restore", headers=mgr_hdrs), 200)

    ep = make_episode(client, hdrs, pid, title="Sym Episode")
    eurl = f"/api/v1/episodes/{ep['id']}"
    for bad_hdrs in (
        headers(rv_tokens, team_id),
        headers(vw_tokens, team_id),
    ):
        expect(client.delete(eurl, headers=bad_hdrs), 403, "FORBIDDEN")
        expect(client.delete(eurl, headers=hdrs), 204)
        expect(client.post(f"{eurl}/restore", headers=bad_hdrs), 403, "FORBIDDEN")
        expect(client.post(f"{eurl}/restore", headers=hdrs), 200)
    for ok_hdrs in (
        headers(ed_tokens, team_id),
        headers(proj_ed_tokens, team_id),
        headers(proj_mgr_tokens, team_id),
    ):
        expect(client.delete(eurl, headers=ok_hdrs), 204)
        expect(client.post(f"{eurl}/restore", headers=ok_hdrs), 200)
    expect(client.patch(eurl, json={"title": "No"}, headers=headers(rv_tokens, team_id)),
           403, "FORBIDDEN")
    expect(client.post(f"{eurl}/script", json={"text": "No"},
                       headers=headers(vw_tokens, team_id)), 403, "FORBIDDEN")


def test_project_delete_cascades_and_restore_only_cascaded(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    _owner, tokens, team_id = owner_team(client, "Cascade")
    hdrs = headers(tokens, team_id)
    pid = project(client, hdrs, "Cascade Drama")["id"]
    pid2 = project(client, hdrs, "Other Project")["id"]
    ep_other = make_episode(client, hdrs, pid2, title="Other Ep")
    ep1 = make_episode(client, hdrs, pid, title="E1")
    ep2 = make_episode(client, hdrs, pid, title="E2")
    ep_ind = make_episode(client, hdrs, pid, order_no=3, title="E-deleted")

    s1 = make_scene(team_id, ep1["id"], order_no=1, title="S1")
    sh1 = create_shot(client, hdrs, s1["id"], action_desc="SH1")
    s_del = make_scene(team_id, ep1["id"], order_no=2, title="S-deleted")
    sh_del = create_shot(client, hdrs, s1["id"], action_desc="SH-deleted")
    expect(client.delete(f"/api/v1/shots/{sh_del['id']}", headers=hdrs), 204)
    expect(client.delete(f"/api/v1/scenes/{s_del['id']}", headers=hdrs), 204)

    s2 = make_scene(team_id, ep2["id"], order_no=1, title="S2")
    sh2 = create_shot(client, hdrs, s2["id"], action_desc="SH2")
    s_ind = make_scene(team_id, ep_ind["id"], order_no=1, title="S-ind")
    sh_ind = create_shot(client, hdrs, s_ind["id"], action_desc="SH-ind")
    expect(client.delete(f"/api/v1/episodes/{ep_ind['id']}", headers=hdrs), 204)

    early = {
        "episode": _deleted_at(app_db, "episode", ep_ind["id"]),
        "scene": _deleted_at(app_db, "scene", s_del["id"]),
        "shot": _deleted_at(app_db, "shot", sh_del["id"]),
    }
    assert all(early.values())

    expect(client.delete(f"/api/v1/projects/{pid}", headers=hdrs), 204)
    ts = _deleted_at(app_db, "project", pid)
    assert ts is not None
    for table, row_id in (
        ("episode", ep1["id"]),
        ("episode", ep2["id"]),
        ("scene", s1["id"]),
        ("scene", s2["id"]),
        ("shot", sh1["id"]),
        ("shot", sh2["id"]),
    ):
        assert _deleted_at(app_db, table, row_id) == ts, (table, row_id)
    assert _deleted_at(app_db, "episode", ep_ind["id"]) == early["episode"]
    assert _deleted_at(app_db, "scene", s_del["id"]) == early["scene"]
    assert _deleted_at(app_db, "shot", sh_del["id"]) == early["shot"]
    assert _deleted_at(app_db, "scene", s_ind["id"]) == ts
    assert _deleted_at(app_db, "shot", sh_ind["id"]) == ts
    assert _deleted_at(app_db, "episode", ep_other["id"]) is None

    expect(client.get(f"/api/v1/projects/{pid}", headers=hdrs), 404, "NOT_FOUND")
    expect(client.get(f"/api/v1/projects/{pid}/episodes", headers=hdrs), 404, "NOT_FOUND")
    expect(client.get(f"/api/v1/episodes/{ep1['id']}", headers=hdrs), 404, "NOT_FOUND")
    expect(client.get(f"/api/v1/episodes/{ep1['id']}/script", headers=hdrs), 404)
    expect(client.get(f"/api/v1/episodes/{ep1['id']}/scenes", headers=hdrs), 404)
    expect(client.get(f"/api/v1/scenes/{s1['id']}/shots", headers=hdrs), 404)
    expect(client.get(f"/api/v1/shots/{sh1['id']}", headers=hdrs), 404)
    expect(client.get(f"/api/v1/episodes/{ep_other['id']}", headers=hdrs), 200)

    trash = client.get("/api/v1/trash", params={"project_id": pid}, headers=hdrs)
    expect(trash, 200)
    trash_ids = {item["id"] for item in trash.json()}
    assert {pid, ep1["id"], ep2["id"], ep_ind["id"], s1["id"], s2["id"],
            s_del["id"], s_ind["id"], sh1["id"], sh2["id"], sh_del["id"],
            sh_ind["id"]} <= trash_ids
    assert {item["type"] for item in trash.json()} == {"project", "episode", "scene", "shot"}

    restored = client.post(f"/api/v1/projects/{pid}/restore", headers=hdrs)
    expect(restored, 200)
    for table, row_id in (
        ("project", pid),
        ("episode", ep1["id"]),
        ("episode", ep2["id"]),
        ("scene", s1["id"]),
        ("scene", s2["id"]),
        ("shot", sh1["id"]),
        ("shot", sh2["id"]),
    ):
        assert _deleted_at(app_db, table, row_id) is None, (table, row_id)
    assert _deleted_at(app_db, "episode", ep_ind["id"]) == early["episode"]
    assert _deleted_at(app_db, "scene", s_del["id"]) == early["scene"]
    assert _deleted_at(app_db, "shot", sh_del["id"]) == early["shot"]
    assert _deleted_at(app_db, "scene", s_ind["id"]) is None
    assert _deleted_at(app_db, "shot", sh_ind["id"]) is None

    eps = client.get(f"/api/v1/projects/{pid}/episodes", headers=hdrs)
    expect(eps, 200)
    assert [e["id"] for e in eps.json()] == [ep1["id"], ep2["id"]]
    expect(client.get(f"/api/v1/episodes/{ep_ind['id']}", headers=hdrs), 404, "NOT_FOUND")
    expect(client.get(f"/api/v1/episodes/{ep_ind['id']}/scenes", headers=hdrs), 404)
    scenes1 = client.get(f"/api/v1/episodes/{ep1['id']}/scenes", headers=hdrs)
    expect(scenes1, 200)
    assert [s["id"] for s in scenes1.json()] == [s1["id"]]
    scenes2 = client.get(f"/api/v1/episodes/{ep2['id']}/scenes", headers=hdrs)
    expect(scenes2, 200)
    assert [s["id"] for s in scenes2.json()] == [s2["id"]]
    shots1 = client.get(f"/api/v1/scenes/{s1['id']}/shots", headers=hdrs)
    expect(shots1, 200)
    assert [s["id"] for s in shots1.json()] == [sh1["id"]]
    shots2 = client.get(f"/api/v1/scenes/{s2['id']}/shots", headers=hdrs)
    expect(shots2, 200)
    assert [s["id"] for s in shots2.json()] == [sh2["id"]]
    expect(client.get(f"/api/v1/shots/{sh1['id']}", headers=hdrs), 200)
    expect(client.get(f"/api/v1/shots/{sh2['id']}", headers=hdrs), 200)
    expect(client.get(f"/api/v1/shots/{sh_del['id']}", headers=hdrs), 404)

    left = client.get("/api/v1/trash", params={"project_id": pid}, headers=hdrs)
    expect(left, 200)
    assert {item["id"] for item in left.json()} == {
        ep_ind["id"], s_del["id"], sh_del["id"]
    }


def test_preflight_response_schema_and_strict_action(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    _owner, tokens, team_id = owner_team(client, "Schema")
    hdrs = headers(tokens, team_id)
    pid = project(client, hdrs, "Schema Drama")["id"]
    ep = make_episode(client, hdrs, pid)
    url = f"/api/v1/episodes/{ep['id']}/preflight"

    spec = client.app.openapi()
    op = spec["paths"]["/api/v1/episodes/{id}/preflight"]["post"]
    ok_schema = op["responses"]["200"]["content"]["application/json"]["schema"]
    assert ok_schema == {"$ref": "#/components/schemas/PreflightResult"}
    result_schema = spec["components"]["schemas"]["PreflightResult"]
    assert set(result_schema["properties"]) == {
        "blockers", "warnings", "estimated_credits", "available_credits"
    }
    blocker_ref = result_schema["properties"]["blockers"]["items"]["$ref"]
    assert blocker_ref == "#/components/schemas/Blocker"
    req_schema = op["requestBody"]["content"]["application/json"]["schema"]
    assert req_schema == {"$ref": "#/components/schemas/PreflightRequest"}
    request_model = spec["components"]["schemas"]["PreflightRequest"]
    assert request_model["properties"]["action"]["enum"] == ["generate", "render"]
    assert request_model.get("additionalProperties") is False

    for bad in (
        {"action": "delete"},
        {"action": "generate "},
        {"action": ""},
        {"action": None},
        {"action": 1},
        {},
        {"action": "generate", "extra": True},
    ):
        expect(client.post(url, json=bad, headers=hdrs), 422, "VALIDATION_ERROR")

    ok = client.post(url, json={"action": "generate"}, headers=hdrs)
    expect(ok, 200)
    body = ok.json()
    assert set(body) == {
        "blockers", "warnings", "estimated_credits", "available_credits"
    }
    assert all(set(b) == {"code", "shot_id", "message"} for b in body["blockers"])
    assert [b["code"] for b in body["blockers"]] == [
        "SCRIPT_NOT_CONFIRMED", "NO_SCENES", "NO_SHOTS"
    ]
    expect(client.post(url, json={"action": "render"}, headers=hdrs), 200)
