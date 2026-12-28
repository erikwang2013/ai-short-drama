# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Integration tests for project CRUD, project members, trash and restore (P1)."""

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
    email,
    expect,
    headers,
    login,
    member,
    owner_team,
    project,
    register,
)
from sqlalchemy import text


def test_create_and_get_project_with_audit(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    owner, owner_tokens, team_id = owner_team(client)
    hdrs = headers(owner_tokens, team_id)
    created = project(client, hdrs, "  My Drama  ", description="Pilot", budget_credits="100.50")
    pid = created["id"]
    assert created["name"] == "My Drama" and created["tenant_id"] == team_id
    assert created["status"] == "active" and created["description"] == "Pilot"
    assert created["cover_url"] is None and created["default_style_id"] is None
    assert Decimal(str(created["budget_credits"])) == Decimal("100.50")
    assert created["created_by"] == owner["id"]
    assert created["created_at"] and created["updated_at"]

    fetched = client.get(f"/api/v1/projects/{pid}", headers=hdrs)
    expect(fetched, 200)
    assert fetched.json()["id"] == pid
    minimal = project(client, hdrs, "Minimal")
    assert minimal["status"] == "active" and minimal["budget_credits"] is None

    expect(client.post("/api/v1/projects", json={"name": "   "}, headers=hdrs), 422)
    expect(client.post("/api/v1/projects", json={}, headers=hdrs), 422)
    negative = {"name": "X", "budget_credits": "-0.01"}
    expect(client.post("/api/v1/projects", json=negative, headers=hdrs), 422)
    bad_style = {"name": "X", "default_style_id": str(uuid.uuid4())}
    expect(client.post("/api/v1/projects", json=bad_style, headers=hdrs), 422)
    for bad in (
        {"name": "X", "status": "archived"},
        {"name": "X", "tenant_id": team_id},
        {"name": "X", "created_by": owner["id"]},
        {"name": "X", "id": str(uuid.uuid4())},
    ):
        expect(client.post("/api/v1/projects", json=bad, headers=hdrs), 422)
    expect(client.post("/api/v1/projects", json={"name": "X"}), 401)
    expect(client.get(f"/api/v1/projects/{pid}"), 401)
    expect(client.get(f"/api/v1/projects/{uuid.uuid4()}", headers=hdrs), 404, "NOT_FOUND")
    expect(client.get("/api/v1/projects/not-a-uuid", headers=hdrs), 422)

    _ed, ed_tokens, _ = member(client, app_db, team_id, "editor")
    _vw, vw_tokens, _ = member(client, app_db, team_id, "viewer")
    for toks in (ed_tokens, vw_tokens):
        resp = client.post("/api/v1/projects", json={"name": "No"}, headers=headers(toks, team_id))
        expect(resp, 403, "FORBIDDEN")

    created_audits = audits(app_db, team_id, "project.create")
    assert len(created_audits) == 2
    row = created_audits[0]
    assert str(row.actor_id) == owner["id"] and row.target_type == "project"
    assert str(row.target_id) == pid
    assert_clean(row.meta)
    meta_text = json.dumps(row.meta)
    assert "My Drama" not in meta_text and "Pilot" not in meta_text


def test_list_projects_filters_and_cursor_pagination(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    _owner, owner_tokens, team_id = owner_team(client)
    hdrs = headers(owner_tokens, team_id)
    names = ["Alpha One", "Beta Two", "Gamma Three", "Hundred% Percent", "Delta Four"]
    created = [
        project(
            client,
            hdrs,
            name,
            description="hidden keyword" if name == "Delta Four" else f"desc {i}",
        )
        for i, name in enumerate(names)
    ]
    _other, other_tokens, other_team = owner_team(client, "Other")
    project(client, headers(other_tokens, other_team), "Alpha Other")
    with app_db.engine.begin() as conn:
        conn.execute(
            text("UPDATE erik_project SET status = 'archived' WHERE id = :id"),
            {"id": created[1]["id"]},
        )

    seen: list[dict[str, Any]] = []
    cursor: str | None = None
    pages = 0
    while True:
        params: dict[str, Any] = {"limit": 2}
        if cursor is not None:
            params["cursor"] = cursor
        resp = client.get("/api/v1/projects", params=params, headers=hdrs)
        expect(resp, 200)
        body = resp.json()
        assert set(body) == {"items", "next_cursor"} and len(body["items"]) <= 2
        seen.extend(body["items"])
        pages += 1
        cursor = body["next_cursor"]
        if cursor is None:
            break
    assert pages == 3 and len(seen) == 5 and len({p["id"] for p in seen}) == 5
    assert {p["name"] for p in seen} == set(names)
    ordered = sorted(seen, key=lambda p: (dt(p["created_at"]), p["id"]), reverse=True)
    assert [p["id"] for p in seen] == [p["id"] for p in ordered]

    page = client.get("/api/v1/projects", params={"limit": 1}, headers=hdrs).json()
    assert len(page["items"]) == 1 and page["next_cursor"]
    nxt = client.get(
        "/api/v1/projects", params={"limit": 1, "cursor": page["next_cursor"]}, headers=hdrs
    ).json()
    assert len(nxt["items"]) == 1 and nxt["items"][0]["id"] != page["items"][0]["id"]

    def names_for(**params: Any) -> set[str]:
        resp = client.get("/api/v1/projects", params=params, headers=hdrs)
        expect(resp, 200)
        return {p["name"] for p in resp.json()["items"]}

    assert names_for(q="alpha") == {"Alpha One"}
    assert names_for(q="ALPHA") == {"Alpha One"}
    assert names_for(q="keyword") == {"Delta Four"}
    assert names_for(q="%") == {"Hundred% Percent"}
    assert names_for(q="_") == set()
    active = {"Alpha One", "Gamma Three", "Hundred% Percent", "Delta Four"}
    assert names_for(status="active") == active
    assert names_for(status="archived") == {"Beta Two"}
    assert names_for(q="beta", status="active") == set()
    assert names_for(q="beta", status="archived") == {"Beta Two"}

    bad_cursor = client.get("/api/v1/projects", params={"cursor": "nope"}, headers=hdrs)
    expect(bad_cursor, 400, "INVALID_CURSOR")
    expect(client.get("/api/v1/projects", params={"status": "paused"}, headers=hdrs), 422)
    expect(client.get("/api/v1/projects", params={"limit": 0}, headers=hdrs), 422)
    expect(client.get("/api/v1/projects", params={"limit": 101}, headers=hdrs), 422)
    expect(client.delete(f"/api/v1/projects/{created[0]['id']}", headers=hdrs), 204)
    assert "Alpha One" not in names_for(q="alpha")
    _vw, vw_tokens, _ = member(client, app_db, team_id, "viewer")
    resp = client.get("/api/v1/projects", headers=headers(vw_tokens, team_id))
    expect(resp, 200)
    assert len(resp.json()["items"]) == 4


def test_patch_project_whitelist_and_permissions(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    owner, owner_tokens, team_id = owner_team(client)
    hdrs = headers(owner_tokens, team_id)
    pid = project(client, hdrs, "Before", description="old", budget_credits="10")["id"]
    url = f"/api/v1/projects/{pid}"

    editor, editor_tokens, _ = member(client, app_db, team_id, "editor")
    _vw, vw_tokens, _ = member(client, app_db, team_id, "viewer")
    _rv, rv_tokens, _ = member(client, app_db, team_id, "reviewer")
    ehdrs = headers(editor_tokens, team_id)

    patched = client.patch(
        url,
        json={"name": "  After  ", "description": "new", "budget_credits": "20.25"},
        headers=ehdrs,
    )
    expect(patched, 200)
    body = patched.json()
    assert body["name"] == "After" and body["description"] == "new"
    assert Decimal(str(body["budget_credits"])) == Decimal("20.25")
    assert dt(body["updated_at"]) >= dt(body["created_at"])
    assert body["status"] == "active" and body["tenant_id"] == team_id
    assert body["created_by"] == owner["id"]

    cleared = client.patch(
        url,
        json={
            "description": None,
            "budget_credits": None,
            "cover_url": "https://cdn.example.test/cover.png",
        },
        headers=hdrs,
    )
    expect(cleared, 200)
    assert cleared.json()["description"] is None
    assert cleared.json()["budget_credits"] is None
    assert cleared.json()["cover_url"] == "https://cdn.example.test/cover.png"
    zero = client.patch(url, json={"budget_credits": 0}, headers=hdrs)
    expect(zero, 200)
    assert Decimal(str(zero.json()["budget_credits"])) == Decimal("0")

    # tenant viewer holding project role editor gets project:write via membership
    p_editor, p_editor_tokens, _ = member(client, app_db, team_id, "viewer")
    added = client.post(
        f"{url}/members", json={"user_id": p_editor["id"], "role": "editor"}, headers=hdrs
    )
    expect(added, 201)
    pehdrs = headers(p_editor_tokens, team_id)
    expect(client.patch(url, json={"cover_url": None}, headers=pehdrs), 200)
    expect(client.delete(url, headers=pehdrs), 403, "FORBIDDEN")

    for bad in (
        {"status": "archived"},
        {"tenant_id": str(uuid.uuid4())},
        {"created_by": str(uuid.uuid4())},
        {"id": str(uuid.uuid4())},
        {"deleted_at": "2026-01-01T00:00:00Z"},
        {"created_at": "2026-01-01T00:00:00Z"},
        {"updated_at": "2026-01-01T00:00:00Z"},
        {"unknown": 1},
        {"name": "   "},
        {"name": None},
        {"budget_credits": "-1"},
        {"default_style_id": str(uuid.uuid4())},
        {},
    ):
        expect(client.patch(url, json=bad, headers=hdrs), 422, "VALIDATION_ERROR")
    for toks in (vw_tokens, rv_tokens):
        expect(
            client.patch(url, json={"name": "No"}, headers=headers(toks, team_id)),
            403,
            "FORBIDDEN",
        )

    expect(client.delete(url, headers=hdrs), 204)
    expect(client.patch(url, json={"name": "Ghost"}, headers=hdrs), 404, "NOT_FOUND")

    updates = audits(app_db, team_id, "project.update")
    assert len(updates) == 4
    assert updates[0].meta == {"fields": ["budget_credits", "description", "name"]}
    assert updates[1].meta == {"fields": ["budget_credits", "cover_url", "description"]}
    assert updates[2].meta == {"fields": ["budget_credits"]}
    assert updates[3].meta == {"fields": ["cover_url"]}
    assert str(updates[0].actor_id) == editor["id"]
    assert str(updates[1].actor_id) == owner["id"]
    assert str(updates[3].actor_id) == p_editor["id"]
    for row in updates:
        assert row.target_type == "project" and str(row.target_id) == pid
        assert_clean(row.meta)
        assert "After" not in json.dumps(row.meta)
    assert len(audits(app_db, team_id, "project.delete")) == 1


def test_soft_delete_trash_restore_and_project_role_permissions(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    owner, owner_tokens, team_id = owner_team(client)
    hdrs = headers(owner_tokens, team_id)
    pid = project(client, hdrs, "Trash Test")["id"]
    other = project(client, hdrs, "Keep Me")
    url = f"/api/v1/projects/{pid}"

    _ed, editor_tokens, _ = member(client, app_db, team_id, "editor")
    _vw, vw_tokens, _ = member(client, app_db, team_id, "viewer")
    manager, manager_tokens, _ = member(client, app_db, team_id, "viewer")
    ehdrs = headers(editor_tokens, team_id)
    vhdrs = headers(vw_tokens, team_id)
    mhdrs = headers(manager_tokens, team_id)

    added = client.post(
        f"{url}/members", json={"user_id": manager["id"], "role": "manager"}, headers=hdrs
    )
    expect(added, 201)
    for toks_h in (ehdrs, vhdrs):
        expect(client.delete(url, headers=toks_h), 403, "FORBIDDEN")
    expect(client.delete(f"/api/v1/projects/{uuid.uuid4()}", headers=vhdrs), 404)

    deleted = client.delete(url, headers=mhdrs)
    expect(deleted, 204)
    assert deleted.content == b""
    expect(client.get(url, headers=hdrs), 404)
    listed = client.get("/api/v1/projects", headers=hdrs).json()["items"]
    assert {p["id"] for p in listed} == {other["id"]}
    expect(client.delete(url, headers=hdrs), 404)
    expect(client.patch(url, json={"name": "X"}, headers=hdrs), 404)

    trash = client.get("/api/v1/trash", headers=hdrs)
    expect(trash, 200)
    items = trash.json()
    assert len(items) == 1
    item = items[0]
    assert item["type"] == "project" and item["id"] == pid
    assert item["name"] == "Trash Test" and item["deleted_at"]
    empty = client.get("/api/v1/trash", params={"project_id": str(uuid.uuid4())}, headers=hdrs)
    assert empty.json() == []
    by_project = client.get("/api/v1/trash", params={"project_id": pid}, headers=hdrs).json()
    assert [i["id"] for i in by_project] == [pid]

    for toks_h in (ehdrs, vhdrs):
        expect(client.post(f"{url}/restore", headers=toks_h), 403, "FORBIDDEN")
    expect(client.post(f"/api/v1/projects/{uuid.uuid4()}/restore", headers=hdrs), 404)
    restored = client.post(f"{url}/restore", headers=mhdrs)
    expect(restored, 200)
    assert restored.json()["id"] == pid and restored.json()["status"] == "active"
    expect(client.get(url, headers=hdrs), 200)
    alive = {p["id"] for p in client.get("/api/v1/projects", headers=hdrs).json()["items"]}
    assert pid in alive and client.get("/api/v1/trash", headers=hdrs).json() == []
    expect(client.post(f"{url}/restore", headers=hdrs), 404, "NOT_FOUND")

    expect(client.delete(f"/api/v1/projects/{other['id']}", headers=hdrs), 204)
    trash_items = client.get("/api/v1/trash", headers=hdrs).json()
    assert [i["id"] for i in trash_items] == [other["id"]]
    expect(client.post(f"/api/v1/projects/{other['id']}/restore", headers=hdrs), 200)

    deletes = audits(app_db, team_id, "project.delete")
    assert [str(r.target_id) for r in deletes] == [pid, other["id"]]
    assert str(deletes[0].actor_id) == manager["id"]
    assert str(deletes[1].actor_id) == owner["id"]
    restores = audits(app_db, team_id, "project.restore")
    assert [str(r.target_id) for r in restores] == [pid, other["id"]]
    assert str(restores[0].actor_id) == manager["id"]
    assert str(restores[1].actor_id) == owner["id"]
    for row in [*deletes, *restores]:
        assert row.target_type == "project" and "Trash Test" not in json.dumps(row.meta)
        assert_clean(row.meta)


def test_project_members_crud_and_permissions(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    _owner, owner_tokens, team_id = owner_team(client)
    hdrs = headers(owner_tokens, team_id)
    pid = project(client, hdrs, "Cast")["id"]
    url = f"/api/v1/projects/{pid}"

    mgr, mgr_tokens, mgr_email = member(client, app_db, team_id, "viewer")
    ed, ed_tokens, ed_email = member(client, app_db, team_id, "editor")
    rv, rv_tokens, _ = member(client, app_db, team_id, "viewer")
    _staff, staff_tokens, _ = member(client, app_db, team_id, "editor")
    shdrs = headers(staff_tokens, team_id)
    outsider_email = email()
    outsider = register(client, outsider_email)
    login(client, outsider_email)

    listing = client.get(f"{url}/members", headers=shdrs)
    expect(listing, 200)
    assert listing.json() == []
    for actor in (shdrs, headers(rv_tokens, team_id)):
        payload = {"user_id": mgr["id"], "role": "manager"}
        resp = client.post(f"{url}/members", json=payload, headers=actor)
        expect(resp, 403)

    added = client.post(
        f"{url}/members", json={"user_id": mgr["id"], "role": "manager"}, headers=hdrs
    )
    expect(added, 201)
    body = added.json()
    assert body["user_id"] == mgr["id"] and body["email"] == mgr_email
    assert body["display_name"] == "Test User" and body["role"] == "manager"
    assert body["created_at"]
    dup = client.post(f"{url}/members", json={"user_id": mgr["id"], "role": "viewer"}, headers=hdrs)
    expect(dup, 409, "CONFLICT")
    bad_role = {"user_id": ed["id"], "role": "owner"}
    expect(client.post(f"{url}/members", json=bad_role, headers=hdrs), 422)
    for target in (str(uuid.uuid4()), outsider["id"]):
        payload = {"user_id": target, "role": "viewer"}
        expect(client.post(f"{url}/members", json=payload, headers=hdrs), 404)
    missing = f"/api/v1/projects/{uuid.uuid4()}/members"
    expect(client.post(missing, json={"user_id": ed["id"], "role": "editor"}, headers=hdrs), 404)
    no_auth = client.post(f"{url}/members", json={"user_id": ed["id"], "role": "editor"})
    assert no_auth.status_code == 401

    mhdrs = headers(mgr_tokens, team_id)
    ed_add = {"user_id": ed["id"], "role": "editor"}
    added_ed = client.post(f"{url}/members", json=ed_add, headers=mhdrs)
    expect(added_ed, 201)
    rv_add = {"user_id": rv["id"], "role": "reviewer"}
    added_rv = client.post(f"{url}/members", json=rv_add, headers=mhdrs)
    expect(added_rv, 201)
    assert added_rv.json()["role"] == "reviewer"

    for role in ("viewer", "reviewer", "editor", "manager"):
        member_url = f"{url}/members/{ed['id']}"
        changed = client.patch(member_url, json={"role": role}, headers=mhdrs)
        expect(changed, 200)
        assert changed.json()["role"] == role and changed.json()["user_id"] == ed["id"]
        assert changed.json()["email"] == ed_email
    member_url = f"{url}/members/{ed['id']}"
    expect(client.patch(member_url, json={"role": "manager"}, headers=mhdrs), 200)
    expect(client.patch(member_url, json={"role": "owner"}, headers=mhdrs), 422)
    missing_member = f"{url}/members/{uuid.uuid4()}"
    expect(client.patch(missing_member, json={"role": "viewer"}, headers=mhdrs), 404)
    expect(client.patch(member_url, json={"role": "viewer"}, headers=shdrs), 403)

    roster = client.get(f"{url}/members", headers=headers(rv_tokens, team_id))
    expect(roster, 200)
    by_user = {m["user_id"]: m for m in roster.json()}
    assert set(by_user) == {mgr["id"], ed["id"], rv["id"]}
    assert by_user[mgr["id"]]["role"] == "manager"
    assert by_user[ed["id"]]["role"] == "manager" and by_user[ed["id"]]["email"] == ed_email
    assert by_user[ed["id"]]["display_name"] == "Test User"
    assert all(m["created_at"] for m in roster.json())

    rv_url = f"{url}/members/{rv['id']}"
    expect(client.delete(rv_url, headers=shdrs), 403)
    removed = client.delete(rv_url, headers=mhdrs)
    expect(removed, 204)
    assert removed.content == b""
    expect(client.delete(rv_url, headers=mhdrs), 404)
    remaining = {m["user_id"] for m in client.get(f"{url}/members", headers=hdrs).json()}
    assert remaining == {mgr["id"], ed["id"]}

    expect(client.delete(url, headers=hdrs), 204)
    expect(client.get(f"{url}/members", headers=hdrs), 404)
    re_add = {"user_id": rv["id"], "role": "viewer"}
    expect(client.post(f"{url}/members", json=re_add, headers=hdrs), 404)

    adds = audits(app_db, team_id, "project.member.add")
    assert len(adds) == 3 and adds[0].target_type == "project_member"
    assert str(adds[0].target_id) == mgr["id"]
    assert adds[0].meta == {"project_id": pid, "role": "manager", "user_id": mgr["id"]}
    for row in adds:
        assert_clean(row.meta)
        for addr in (mgr_email, ed_email, outsider_email):
            assert addr not in json.dumps(row.meta)
    updates = audits(app_db, team_id, "project.member.update")
    assert len(updates) == 4
    assert [r.meta["new_role"] for r in updates] == ["viewer", "reviewer", "editor", "manager"]
    assert updates[0].meta["old_role"] == "editor"
    assert all(r.meta["project_id"] == pid for r in updates)
    removes = audits(app_db, team_id, "project.member.remove")
    assert len(removes) == 1 and str(removes[0].target_id) == rv["id"]
    assert removes[0].meta == {"project_id": pid, "user_id": rv["id"]}


def test_cross_tenant_project_access_returns_404(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    _owner_a, tokens_a, team_a = owner_team(client, "A")
    other_owner, tokens_other, team_other = owner_team(client, "B")
    ha = headers(tokens_a, team_a)
    ho = headers(tokens_other, team_other)
    pid = project(client, ha, "Tenant A Secret")["id"]
    url = f"/api/v1/projects/{pid}"

    expect(client.get(url, headers=ho), 404)
    expect(client.patch(url, json={"name": "Hijack"}, headers=ho), 404)
    expect(client.delete(url, headers=ho), 404)
    expect(client.post(f"{url}/restore", headers=ho), 404)
    expect(client.get(f"{url}/members", headers=ho), 404)
    other_member = {"user_id": other_owner["id"], "role": "viewer"}
    expect(client.post(f"{url}/members", json=other_member, headers=ho), 404)
    other_url = f"{url}/members/{other_owner['id']}"
    expect(client.patch(other_url, json={"role": "viewer"}, headers=ho), 404)
    expect(client.delete(other_url, headers=ho), 404)
    assert client.get("/api/v1/projects", headers=ho).json()["items"] == []
    assert client.get("/api/v1/trash", headers=ho).json() == []

    viewer_b, viewer_b_tokens, _ = member(client, app_db, team_other, "viewer")
    hb = headers(viewer_b_tokens, team_other)
    expect(client.delete(url, headers=hb), 404)
    vb_member = {"user_id": viewer_b["id"], "role": "viewer"}
    expect(client.post(f"{url}/members", json=vb_member, headers=hb), 404)

    second_team = create_team(client, tokens_a, "Owner A Second")
    hs = headers(tokens_a, second_team)
    assert client.get("/api/v1/projects", headers=hs).json()["items"] == []
    expect(client.get(url, headers=hs), 404)
    expect(client.patch(url, json={"name": "Hijack"}, headers=hs), 404)
    expect(client.delete(url, headers=hs), 404)

    expect(client.delete(url, headers=ha), 204)
    assert [i["id"] for i in client.get("/api/v1/trash", headers=ha).json()] == [pid]
    assert client.get("/api/v1/trash", headers=hs).json() == []
    assert client.get("/api/v1/trash", headers=ho).json() == []
    expect(client.post(f"{url}/restore", headers=hs), 404)
    restored = client.post(f"{url}/restore", headers=ha)
    expect(restored, 200)
    assert restored.json()["name"] == "Tenant A Secret"
    expect(client.get("/api/v1/projects", headers=headers(tokens_other, team_a)), 404)
