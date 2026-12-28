# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Integration tests for episode CRUD, script import, trash/restore (P2)."""

import json
import uuid
from decimal import Decimal
from types import ModuleType
from typing import Any

from fastapi.testclient import TestClient
from project_test_support import (
    assert_clean,
    audits,
    create_team,
    dt,
    expect,
    headers,
    member,
    owner_team,
    project,
    rows,
)
from sqlalchemy import text

EPISODE_KEYS = {
    "id",
    "project_id",
    "order_no",
    "title",
    "summary",
    "script_status",
    "status",
    "budget_credits",
    "created_at",
    "updated_at",
}


def make_episode(
    client: TestClient, hdrs: dict[str, str], pid: str, **body: Any
) -> dict[str, Any]:
    resp = client.post(f"/api/v1/projects/{pid}/episodes", json=body, headers=hdrs)
    assert resp.status_code == 201, resp.text
    episode: dict[str, Any] = resp.json()
    return episode


def test_create_list_get_patch_episode_and_audit(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    owner, tokens, team_id = owner_team(client)
    hdrs = headers(tokens, team_id)
    pid = project(client, hdrs, "Drama")["id"]
    base = f"/api/v1/projects/{pid}/episodes"

    empty = client.get(base, headers=hdrs)
    expect(empty, 200)
    assert empty.json() == []

    ep1 = make_episode(
        client, hdrs, pid, title="Pilot", summary="Opening", budget_credits="12.50"
    )
    assert set(ep1) == EPISODE_KEYS
    assert ep1["project_id"] == pid and ep1["order_no"] == 1
    assert ep1["title"] == "Pilot" and ep1["summary"] == "Opening"
    assert Decimal(str(ep1["budget_credits"])) == Decimal("12.50")
    assert ep1["script_status"] == "empty" and ep1["status"] == "draft"
    assert ep1["created_at"] and ep1["updated_at"]

    ep2 = make_episode(client, hdrs, pid)
    assert ep2["order_no"] == 2 and ep2["title"] is None
    assert ep2["summary"] is None and ep2["budget_credits"] is None

    listed = client.get(base, headers=hdrs)
    expect(listed, 200)
    items = listed.json()
    assert [e["order_no"] for e in items] == [1, 2]
    assert [e["id"] for e in items] == [ep1["id"], ep2["id"]]

    fetched = client.get(f"/api/v1/episodes/{ep1['id']}", headers=hdrs)
    expect(fetched, 200)
    assert fetched.json() == ep1

    # explicit order_no, then auto continues from max alive
    ep5 = make_episode(client, hdrs, pid, order_no=5)
    assert ep5["order_no"] == 5
    ep6 = make_episode(client, hdrs, pid)
    assert ep6["order_no"] == 6

    for bad in (
        {"budget_credits": "-0.01"},
        {"order_no": 0},
        {"order_no": -3},
        {"order_no": "two"},
        {"unknown": 1},
        {"status": "draft"},
        {"script_status": "imported"},
        {"tenant_id": team_id},
        {"project_id": pid},
        {"id": str(uuid.uuid4())},
        {"structured_script": {"scenes": []}},
    ):
        expect(client.post(base, json=bad, headers=hdrs), 422, "VALIDATION_ERROR")
    expect(client.post(base, json={"title": "x" * 201}, headers=hdrs), 422)
    expect(client.post(f"/api/v1/projects/{uuid.uuid4()}/episodes", json={}, headers=hdrs), 404)
    expect(client.post("/api/v1/projects/not-a-uuid/episodes", json={}, headers=hdrs), 422)

    url = f"/api/v1/episodes/{ep1['id']}"
    patched = client.patch(
        url,
        json={"title": "Renamed", "summary": "New summary", "budget_credits": "3.25"},
        headers=hdrs,
    )
    expect(patched, 200)
    body = patched.json()
    assert body["title"] == "Renamed" and body["summary"] == "New summary"
    assert Decimal(str(body["budget_credits"])) == Decimal("3.25")
    assert dt(body["updated_at"]) >= dt(body["created_at"])
    assert body["status"] == "draft" and body["script_status"] == "empty"
    assert body["order_no"] == 1 and body["project_id"] == pid

    cleared = client.patch(url, json={"summary": None, "budget_credits": None}, headers=hdrs)
    expect(cleared, 200)
    assert cleared.json()["summary"] is None and cleared.json()["budget_credits"] is None
    zero = client.patch(url, json={"budget_credits": 0}, headers=hdrs)
    expect(zero, 200)
    assert Decimal(str(zero.json()["budget_credits"])) == Decimal("0")

    for bad in (
        {"script_status": "imported"},
        {"status": "draft"},
        {"tenant_id": str(uuid.uuid4())},
        {"id": str(uuid.uuid4())},
        {"project_id": pid},
        {"structured_script": {}},
        {"script_raw": "x"},
        {"deleted_at": "2026-01-01T00:00:00Z"},
        {"created_at": "2026-01-01T00:00:00Z"},
        {"updated_at": "2026-01-01T00:00:00Z"},
        {"order_no": 2},
        {"unknown": 1},
        {"budget_credits": "-1"},
        {},
    ):
        expect(client.patch(url, json=bad, headers=hdrs), 422, "VALIDATION_ERROR")
    expect(client.patch(f"/api/v1/episodes/{uuid.uuid4()}", json={"title": "X"}, headers=hdrs), 404)

    creates = audits(app_db, team_id, "episode.create")
    assert len(creates) == 4
    assert str(creates[0].actor_id) == owner["id"]
    assert creates[0].target_type == "episode" and str(creates[0].target_id) == ep1["id"]
    assert creates[0].meta == {"project_id": pid, "order_no": 1, "status": "draft"}
    for row in creates:
        assert_clean(row.meta)
        meta_text = json.dumps(row.meta)
        assert "Pilot" not in meta_text and "Opening" not in meta_text
    updates = audits(app_db, team_id, "episode.update")
    assert [r.meta for r in updates] == [
        {"fields": ["budget_credits", "summary", "title"]},
        {"fields": ["budget_credits", "summary"]},
        {"fields": ["budget_credits"]},
    ]
    for row in updates:
        assert row.target_type == "episode" and str(row.target_id) == ep1["id"]
        assert_clean(row.meta)
        assert "Renamed" not in json.dumps(row.meta)
        assert "New summary" not in json.dumps(row.meta)


def test_delete_trash_restore_and_order_conflicts(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    owner, tokens, team_id = owner_team(client)
    hdrs = headers(tokens, team_id)
    pid = project(client, hdrs, "Trash Drama")["id"]
    pid2 = project(client, hdrs, "Other Drama")["id"]
    ep1 = make_episode(client, hdrs, pid, title="Episode One")
    ep2 = make_episode(client, hdrs, pid, title="Episode Two")
    make_episode(client, hdrs, pid2, title="P2 Episode")

    base = f"/api/v1/projects/{pid}/episodes"
    expect(client.post(base, json={"order_no": 1}, headers=hdrs), 409, "CONFLICT")
    expect(client.post(base, json={"order_no": 2}, headers=hdrs), 409, "CONFLICT")

    url1 = f"/api/v1/episodes/{ep1['id']}"
    deleted = client.delete(url1, headers=hdrs)
    expect(deleted, 204)
    assert deleted.content == b""
    expect(client.get(url1, headers=hdrs), 404, "NOT_FOUND")
    expect(client.patch(url1, json={"title": "Ghost"}, headers=hdrs), 404)
    expect(client.delete(url1, headers=hdrs), 404)
    assert [e["id"] for e in client.get(base, headers=hdrs).json()] == [ep2["id"]]

    trash = client.get("/api/v1/trash", headers=hdrs)
    expect(trash, 200)
    assert len(trash.json()) == 1
    item = trash.json()[0]
    assert item["type"] == "episode" and item["id"] == ep1["id"]
    assert item["project_id"] == pid and item["order_no"] == 1
    assert item["title"] == "Episode One" and item["deleted_at"]
    by_project = client.get("/api/v1/trash", params={"project_id": pid}, headers=hdrs)
    expect(by_project, 200)
    assert [i["id"] for i in by_project.json()] == [ep1["id"]]
    assert client.get("/api/v1/trash", params={"project_id": pid2}, headers=hdrs).json() == []

    # Partial unique index freed order 1: explicit reuse and restore conflict.
    ep1b = make_episode(client, hdrs, pid, order_no=1, title="Replacement")
    assert ep1b["order_no"] == 1
    ep3 = make_episode(client, hdrs, pid)
    assert ep3["order_no"] == 3
    expect(client.post(f"{url1}/restore", headers=hdrs), 409, "CONFLICT")

    expect(client.delete(f"/api/v1/episodes/{ep1b['id']}", headers=hdrs), 204)
    restored = client.post(f"{url1}/restore", headers=hdrs)
    expect(restored, 200)
    body = restored.json()
    assert body["id"] == ep1["id"] and body["order_no"] == 1
    assert "deleted_at" not in body and body["title"] == "Episode One"
    listed = client.get(base, headers=hdrs).json()
    assert [(e["order_no"], e["id"]) for e in listed] == [
        (1, ep1["id"]),
        (2, ep2["id"]),
        (3, ep3["id"]),
    ]
    expect(client.post(f"{url1}/restore", headers=hdrs), 404, "NOT_FOUND")
    expect(client.post(f"/api/v1/episodes/{uuid.uuid4()}/restore", headers=hdrs), 404)
    ep4 = make_episode(client, hdrs, pid)
    assert ep4["order_no"] == 4
    trash_left = client.get("/api/v1/trash", headers=hdrs).json()
    assert [(i["type"], i["id"]) for i in trash_left] == [("episode", ep1b["id"])]

    # Parent project must be alive for restore.
    expect(client.delete(f"/api/v1/episodes/{ep2['id']}", headers=hdrs), 204)
    expect(client.delete(f"/api/v1/projects/{pid}", headers=hdrs), 204)
    expect(client.get(base, headers=hdrs), 404, "NOT_FOUND")
    expect(client.get(f"/api/v1/episodes/{ep1['id']}", headers=hdrs), 404)
    expect(client.post(base, json={}, headers=hdrs), 404)
    expect(client.post(f"/api/v1/episodes/{ep2['id']}/restore", headers=hdrs), 404)
    trash_both = client.get("/api/v1/trash", params={"project_id": pid}, headers=hdrs)
    expect(trash_both, 200)
    assert {i["id"] for i in trash_both.json()} == {
        pid, ep1["id"], ep2["id"], ep3["id"], ep4["id"], ep1b["id"]
    }
    assert {i["type"] for i in trash_both.json()} == {"project", "episode"}
    expect(client.post(f"/api/v1/projects/{pid}/restore", headers=hdrs), 200)
    after_restore = client.get(base, headers=hdrs)
    expect(after_restore, 200)
    assert [(e["order_no"], e["id"]) for e in after_restore.json()] == [
        (1, ep1["id"]),
        (3, ep3["id"]),
        (4, ep4["id"]),
    ]
    back = client.post(f"/api/v1/episodes/{ep2['id']}/restore", headers=hdrs)
    expect(back, 200)
    assert back.json()["order_no"] == 2

    deletes = audits(app_db, team_id, "episode.delete")
    assert [str(r.target_id) for r in deletes] == [
        ep1["id"],
        ep1b["id"],
        ep2["id"],
    ]
    assert str(deletes[0].actor_id) == owner["id"]
    for row in deletes:
        assert row.target_type == "episode" and row.meta["project_id"] == pid
        assert_clean(row.meta)
        assert "Episode One" not in json.dumps(row.meta)
    restores = audits(app_db, team_id, "episode.restore")
    assert [str(r.target_id) for r in restores] == [ep1["id"], ep2["id"]]
    assert all(r.target_type == "episode" and r.meta["project_id"] == pid for r in restores)
    for row in restores:
        assert_clean(row.meta)


def test_import_script_quota_and_script_endpoints(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    _owner, tokens, team_id = owner_team(client)
    hdrs = headers(tokens, team_id)
    pid = project(client, hdrs, "Script Drama")["id"]
    ep = make_episode(client, hdrs, pid, title="Script Ep")
    url = f"/api/v1/episodes/{ep['id']}/script"

    initial = client.get(url, headers=hdrs)
    expect(initial, 200)
    assert initial.json() == {
        "script_raw": None,
        "structured_script": None,
        "script_status": "empty",
    }

    override = client.patch(
        "/api/v1/tenants/current",
        json={"settings": {"limits": {"max_script_chars": 100}}},
        headers=hdrs,
    )
    expect(override, 200)
    assert override.json()["limits"]["max_script_chars"] == 100

    too_long = client.post(url, json={"text": "x" * 101}, headers=hdrs)
    expect(too_long, 409, "QUOTA_EXCEEDED")
    expect(client.post(url, json={"text": ""}, headers=hdrs), 422, "VALIDATION_ERROR")
    expect(client.post(url, json={"text": "   "}, headers=hdrs), 422, "VALIDATION_ERROR")
    expect(client.post(url, json={}, headers=hdrs), 422)
    expect(client.post(url, json={"text": 5}, headers=hdrs), 422)
    expect(client.post(url, json={"text": "ok", "extra": 1}, headers=hdrs), 422)
    still_empty = client.get(url, headers=hdrs).json()
    assert still_empty["script_status"] == "empty" and still_empty["script_raw"] is None

    exact = "a" * 100
    imported = client.post(url, json={"text": exact}, headers=hdrs)
    expect(imported, 200)
    body = imported.json()
    assert set(body) == {"script_raw", "structured_script", "script_status"}
    assert body == {
        "script_raw": exact,
        "structured_script": None,
        "script_status": "imported",
    }
    fetched = client.get(url, headers=hdrs)
    expect(fetched, 200)
    assert fetched.json() == body
    assert client.get(f"/api/v1/episodes/{ep['id']}", headers=hdrs).json()["script_status"] == (
        "imported"
    )

    with app_db.engine.begin() as conn:
        conn.execute(
            text("UPDATE erik_episode SET structured_script = :s WHERE id = :id"),
            {"s": json.dumps({"scenes": [{"order_no": 1}]}), "id": ep["id"]},
        )
    raw = "Scene 1\nAction: hello"
    reimported = client.post(url, json={"text": raw}, headers=hdrs)
    expect(reimported, 200)
    assert reimported.json() == {
        "script_raw": raw,
        "structured_script": None,
        "script_status": "imported",
    }

    imports = audits(app_db, team_id, "episode.script_import")
    assert len(imports) == 2
    assert [r.meta for r in imports] == [
        {"project_id": pid, "status": "imported"},
        {"project_id": pid, "status": "imported"},
    ]
    for row in imports:
        assert row.target_type == "episode" and str(row.target_id) == ep["id"]
        assert_clean(row.meta)
        assert "Scene" not in json.dumps(row.meta) and "aaaa" not in json.dumps(row.meta)

    preserved = client.patch("/api/v1/tenants/current", json={"settings": {}}, headers=hdrs)
    expect(preserved, 200)
    assert preserved.json()["limits"]["max_script_chars"] == 100
    expect(client.post(url, json={"text": "x" * 101}, headers=hdrs), 409, "QUOTA_EXCEEDED")
    restored = client.patch(
        "/api/v1/tenants/current",
        json={"settings": {"limits": {"max_script_chars": 30000}}},
        headers=hdrs,
    )
    expect(restored, 200)
    assert restored.json()["limits"]["max_script_chars"] == 30000
    expect(client.post(url, json={"text": "x" * 30001}, headers=hdrs), 409, "QUOTA_EXCEEDED")
    assert client.get(url, headers=hdrs).json()["script_raw"] == raw

    missing = f"/api/v1/episodes/{uuid.uuid4()}/script"
    expect(client.get(missing, headers=hdrs), 404, "NOT_FOUND")
    expect(client.post(missing, json={"text": "x"}, headers=hdrs), 404, "NOT_FOUND")
    expect(client.get("/api/v1/episodes/not-a-uuid/script", headers=hdrs), 422)


def test_episode_permissions_project_roles_and_cross_tenant(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    _owner, tokens, team_id = owner_team(client)
    hdrs = headers(tokens, team_id)
    pid = project(client, hdrs, "Perm Drama")["id"]
    ep = make_episode(client, hdrs, pid, title="Base")
    base = f"/api/v1/projects/{pid}/episodes"
    eurl = f"/api/v1/episodes/{ep['id']}"

    ed_user, ed_tokens, _ = member(client, app_db, team_id, "editor")
    _rv, rv_tokens, _ = member(client, app_db, team_id, "reviewer")
    _vw, vw_tokens, _ = member(client, app_db, team_id, "viewer")
    eh = headers(ed_tokens, team_id)
    rh = headers(rv_tokens, team_id)
    vh = headers(vw_tokens, team_id)

    created = make_episode(client, eh, pid, title="By Editor")
    assert created["order_no"] == 2
    expect(client.patch(eurl, json={"title": "Editor Edit"}, headers=eh), 200)
    expect(client.post(f"{eurl}/script", json={"text": "editor script"}, headers=eh), 200)
    expect(client.get(f"{eurl}/script", headers=vh), 200)
    expect(client.delete(eurl, headers=eh), 204)
    expect(client.post(f"{eurl}/restore", headers=eh), 200)
    assert len(client.get(base, headers=vh).json()) == 2

    for toks_h in (rh, vh):
        expect(client.post(base, json={"title": "No"}, headers=toks_h), 403, "FORBIDDEN")
        expect(client.patch(eurl, json={"title": "No"}, headers=toks_h), 403, "FORBIDDEN")
        expect(client.delete(eurl, headers=toks_h), 403, "FORBIDDEN")
        expect(client.post(f"{eurl}/script", json={"text": "No"}, headers=toks_h), 403)
        expect(client.get(eurl, headers=toks_h), 200)
        expect(client.get(f"{eurl}/script", headers=toks_h), 200)
        expect(client.get(base, headers=toks_h), 200)

    expect(client.delete(f"/api/v1/episodes/{created['id']}", headers=hdrs), 204)
    for toks_h in (rh, vh):
        expect(
            client.post(f"/api/v1/episodes/{created['id']}/restore", headers=toks_h),
            403,
            "FORBIDDEN",
        )
    expect(client.post(f"/api/v1/episodes/{created['id']}/restore", headers=hdrs), 200)

    # Project-role union: tenant viewer holding a project role.
    proj_ed, proj_ed_tokens, _ = member(client, app_db, team_id, "viewer")
    proj_rv, proj_rv_tokens, _ = member(client, app_db, team_id, "viewer")
    proj_vw, proj_vw_tokens, _ = member(client, app_db, team_id, "viewer")
    for user, role in ((proj_ed, "editor"), (proj_rv, "reviewer"), (proj_vw, "viewer")):
        resp = client.post(
            f"/api/v1/projects/{pid}/members",
            json={"user_id": user["id"], "role": role},
            headers=hdrs,
        )
        expect(resp, 201)
    peh = headers(proj_ed_tokens, team_id)
    prh = headers(proj_rv_tokens, team_id)
    pvh = headers(proj_vw_tokens, team_id)
    made = make_episode(client, peh, pid, title="Project Editor")
    expect(client.patch(f"/api/v1/episodes/{made['id']}", json={"title": "PE"}, headers=peh), 200)
    expect(
        client.post(f"/api/v1/episodes/{made['id']}/script", json={"text": "pe"}, headers=peh), 200
    )
    expect(client.delete(f"/api/v1/episodes/{made['id']}", headers=peh), 204)
    expect(client.post(f"/api/v1/episodes/{made['id']}/restore", headers=peh), 200)
    for toks_h in (prh, pvh):
        expect(client.post(base, json={}, headers=toks_h), 403, "FORBIDDEN")
        expect(client.patch(eurl, json={"title": "No"}, headers=toks_h), 403, "FORBIDDEN")
        expect(client.delete(eurl, headers=toks_h), 403, "FORBIDDEN")
        expect(client.post(f"{eurl}/script", json={"text": "No"}, headers=toks_h), 403)

    # Cross-tenant (owner and viewer in tenant B): everything is 404.
    _owner_b, tokens_b, team_b = owner_team(client, "B")
    _vb, vb_tokens, _ = member(client, app_db, team_b, "viewer")
    for other_h in (headers(tokens_b, team_b), headers(vb_tokens, team_b)):
        expect(client.get(base, headers=other_h), 404, "NOT_FOUND")
        expect(client.post(base, json={}, headers=other_h), 404, "NOT_FOUND")
        expect(client.get(eurl, headers=other_h), 404, "NOT_FOUND")
        expect(client.patch(eurl, json={"title": "Hijack"}, headers=other_h), 404)
        expect(client.delete(eurl, headers=other_h), 404)
        expect(client.post(f"{eurl}/script", json={"text": "x"}, headers=other_h), 404)
        expect(client.get(f"{eurl}/script", headers=other_h), 404)
        assert client.get("/api/v1/trash", headers=other_h).json() == []
    expect(client.delete(eurl, headers=hdrs), 204)
    expect(client.post(f"{eurl}/restore", headers=headers(tokens_b, team_b)), 404)

    second_team = create_team(client, tokens, "Owner A Second")
    hs = headers(tokens, second_team)
    assert client.get(base, headers=hs).status_code == 404
    expect(client.get(eurl, headers=hs), 404)
    expect(client.post(f"{eurl}/restore", headers=hs), 404)
    expect(client.post(f"{eurl}/restore", headers=hdrs), 200)

    assert client.get(eurl).status_code == 401
    assert client.post(f"{eurl}/script", json={"text": "x"}).status_code == 401

    # Sanity: audit still carries actor ids for project-role writes.
    updates = rows(
        app_db,
        "SELECT actor_id FROM erik_audit_log WHERE tenant_id = :t AND action = 'episode.update' "
        "ORDER BY id",
        t=team_id,
    )
    assert [str(r.actor_id) for r in updates] == [
        ed_user["id"],
        proj_ed["id"],
    ]
