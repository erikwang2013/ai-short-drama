# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Shared helpers and longer scenarios for storyboard integration tests (P3)."""

import uuid
from types import ModuleType
from typing import Any

from fastapi.testclient import TestClient
from project_test_support import (
    assert_clean,
    audits,
    expect,
    headers,
    member,
    owner_team,
    project,
)
from sqlalchemy import text

SHOT_KEYS = {
    "id",
    "scene_id",
    "episode_id",
    "project_id",
    "order_no",
    "duration_sec",
    "shot_size",
    "camera_angle",
    "camera_move",
    "action_desc",
    "dialogue",
    "emotion",
    "character_ids",
    "scene_asset_id",
    "prop_ids",
    "costume_ids",
    "ref_image_ids",
    "prompt",
    "negative_prompt",
    "prev_shot_id",
    "next_shot_id",
    "continuity_anchor",
    "budget_credits",
    "status",
    "last_error",
    "failed_stage",
    "current_version_id",
    "rev",
    "locked",
    "created_at",
    "updated_at",
}

SCENE_KEYS = {
    "id",
    "episode_id",
    "order_no",
    "title",
    "location_desc",
    "time_of_day",
    "summary",
    "scene_asset_id",
    "status",
    "created_at",
    "updated_at",
}


def make_episode(
    client: TestClient, hdrs: dict[str, str], pid: str, **body: Any
) -> dict[str, Any]:
    resp = client.post(f"/api/v1/projects/{pid}/episodes", json=body, headers=hdrs)
    assert resp.status_code == 201, resp.text
    out: dict[str, Any] = resp.json()
    return out


def make_scene(tenant_id: str, episode_id: str, **kwargs: Any) -> dict[str, Any]:
    from app.core.db import with_tenant
    from app.modules.v1.storyboard import service

    with with_tenant(tenant_id) as session:
        scene = service.create_scene(
            session, uuid.UUID(tenant_id), uuid.UUID(episode_id), **kwargs
        )
        return {
            "id": str(scene.id),
            "episode_id": str(scene.episode_id),
            "order_no": scene.order_no,
            "status": scene.status,
            "title": scene.title,
        }


def base_flow(
    client: TestClient, app_db: ModuleType, suffix: str = "P3"
) -> dict[str, Any]:
    owner, tokens, team_id = owner_team(client, suffix)
    hdrs = headers(tokens, team_id)
    pid = project(client, hdrs, f"{suffix} Drama")["id"]
    ep = make_episode(client, hdrs, pid)
    scene = make_scene(team_id, ep["id"])
    return {
        "owner": owner,
        "tokens": tokens,
        "team_id": team_id,
        "hdrs": hdrs,
        "project_id": pid,
        "episode_id": ep["id"],
        "scene_id": scene["id"],
    }


def create_shot(
    client: TestClient, hdrs: dict[str, str], scene_id: str, **body: Any
) -> dict[str, Any]:
    resp = client.post(f"/api/v1/scenes/{scene_id}/shots", json=body, headers=hdrs)
    assert resp.status_code == 201, resp.text
    out: dict[str, Any] = resp.json()
    return out


def patch_shot(
    client: TestClient,
    hdrs: dict[str, str],
    shot_id: str,
    rev: int | str,
    body: dict[str, Any],
) -> Any:
    return client.patch(
        f"/api/v1/shots/{shot_id}", json=body, headers={**hdrs, "If-Match": str(rev)}
    )


def list_shots(
    client: TestClient, hdrs: dict[str, str], scene_id: str
) -> list[dict[str, Any]]:
    resp = client.get(f"/api/v1/scenes/{scene_id}/shots", headers=hdrs)
    assert resp.status_code == 200, resp.text
    out: list[dict[str, Any]] = resp.json()
    return out


def seed_asset(
    app_db: ModuleType, tenant_id: str, *, asset_type: str = "character", name: str = "A"
) -> tuple[str, str]:
    asset_id, version_id = uuid.uuid4(), uuid.uuid4()
    with app_db.engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO erik_asset (id, tenant_id, asset_type, name) "
                "VALUES (:id, :t, :type, :name)"
            ),
            {"id": asset_id, "t": tenant_id, "type": asset_type, "name": name},
        )
        conn.execute(
            text(
                "INSERT INTO erik_asset_version (id, tenant_id, asset_id, version_no) "
                "VALUES (:vid, :t, :aid, 1)"
            ),
            {"vid": version_id, "t": tenant_id, "aid": asset_id},
        )
        conn.execute(
            text("UPDATE erik_asset SET current_version_id = :vid WHERE id = :id"),
            {"vid": version_id, "id": asset_id},
        )
    return str(asset_id), str(version_id)


def prev_next(shots: list[dict[str, Any]]) -> list[tuple[str | None, str | None]]:
    return [(s["prev_shot_id"], s["next_shot_id"]) for s in shots]


def assert_if_match_hardening() -> None:
    # httpx rejects non-ASCII header values, so exercise the parser directly.
    from app.core.errors import AppError
    from app.modules.v1.storyboard.router import _parse_if_match

    for raw in ("²", "①", "١", "0", "abc", "-1"):
        try:
            _parse_if_match(raw)
        except AppError as exc:
            assert exc.code == "VALIDATION_ERROR" and exc.status_code == 400, raw
        else:
            raise AssertionError(f"If-Match {raw!r} should be rejected")


def run_batch_update_scenario(client: TestClient, app_db: ModuleType) -> None:
    fx = base_flow(client, app_db)
    hdrs, sid, tid = fx["hdrs"], fx["scene_id"], fx["team_id"]
    a = create_shot(client, hdrs, sid, action_desc="A")
    b = create_shot(client, hdrs, sid, action_desc="B")
    c = create_shot(client, hdrs, sid, action_desc="C")
    base = f"/api/v1/episodes/{fx['episode_id']}/shots/batch-update"

    def item(shot: dict[str, Any], rev: int, fields: dict[str, Any]) -> dict[str, Any]:
        return {"shot_id": shot["id"], "rev": rev, "fields": fields}

    conflict = client.post(
        base,
        json={"items": [item(a, 1, {"shot_size": "close"}), item(b, 7, {"emotion": "happy"})]},
        headers=hdrs,
    )
    expect(conflict, 409, "STALE_WRITE")
    assert conflict.json()["details"] == {"shot_id": b["id"], "code": "STALE_WRITE"}
    assert client.get(f"/api/v1/shots/{a['id']}", headers=hdrs).json()["shot_size"] is None
    assert client.get(f"/api/v1/shots/{a['id']}", headers=hdrs).json()["rev"] == 1
    assert audits(app_db, tid, "shot.update") == []

    expect(client.post(f"/api/v1/shots/{c['id']}/lock", headers=hdrs), 200)
    locked = client.post(
        base,
        json={"items": [item(a, 1, {"shot_size": "medium"}), item(c, 1, {"emotion": "sad"})]},
        headers=hdrs,
    )
    expect(locked, 409, "SHOT_LOCKED")
    assert locked.json()["details"]["shot_id"] == c["id"]
    assert locked.json()["details"]["code"] == "SHOT_LOCKED"
    a_now = client.get(f"/api/v1/shots/{a['id']}", headers=hdrs).json()
    assert a_now["shot_size"] is None and a_now["rev"] == 1
    assert audits(app_db, tid, "shot.update") == []

    for bad in (
        {"items": []},
        {"items": [item(a, 1, {})]},
        {"items": [item(a, 1, {"status": "approved"})]},
        {"items": [item(a, 0, {"shot_size": "close"})]},
        {"items": [item(a, 1, {"unknown": 1})]},
        {"items": [{"shot_id": a["id"], "rev": 1, "fields": {"shot_size": "x"}, "x": 1}]},
        {"items": [item(a, 1, {"budget_credits": "-1"})]},
    ):
        expect(client.post(base, json=bad, headers=hdrs), 422, "VALIDATION_ERROR")

    bad_ref = client.post(
        base,
        json={
            "items": [
                item(a, 1, {"shot_size": "close"}),
                item(b, 1, {"scene_asset_id": str(uuid.uuid4())}),
            ]
        },
        headers=hdrs,
    )
    expect(bad_ref, 422, "VALIDATION_ERROR")
    assert client.get(f"/api/v1/shots/{a['id']}", headers=hdrs).json()["shot_size"] is None

    unknown_item = item({"id": str(uuid.uuid4())}, 1, {"shot_size": "x"})
    expect(client.post(base, json={"items": [unknown_item]}, headers=hdrs), 404, "NOT_FOUND")
    other_ep = make_episode(client, hdrs, fx["project_id"])
    other_scene = make_scene(tid, other_ep["id"])
    other_shot = create_shot(client, hdrs, other_scene["id"])
    expect(
        client.post(base, json={"items": [item(other_shot, 1, {"shot_size": "x"})]}, headers=hdrs),
        404,
        "NOT_FOUND",
    )
    expect(
        client.post(
            f"/api/v1/episodes/{uuid.uuid4()}/shots/batch-update",
            json={"items": [item(a, 1, {"shot_size": "x"})]},
            headers=hdrs,
        ),
        404,
        "NOT_FOUND",
    )

    ok = client.post(
        base,
        json={
            "items": [
                item(a, 1, {"shot_size": "close", "camera_move": "push"}),
                item(b, 1, {"emotion": "happy"}),
            ]
        },
        headers=hdrs,
    )
    expect(ok, 200)
    updated = ok.json()
    assert [s["id"] for s in updated] == [a["id"], b["id"]]
    assert updated[0]["rev"] == 2 and updated[0]["shot_size"] == "close"
    assert updated[1]["rev"] == 2 and updated[1]["emotion"] == "happy"
    assert client.get(f"/api/v1/shots/{a['id']}", headers=hdrs).json()["camera_move"] == "push"
    assert client.get(f"/api/v1/shots/{b['id']}", headers=hdrs).json()["rev"] == 2
    updates = audits(app_db, tid, "shot.update")
    assert [r.meta for r in updates] == [
        {"fields": ["camera_move", "shot_size"]},
        {"fields": ["emotion"]},
    ]
    for row in updates:
        assert_clean(row.meta)


def run_apply_patch_audit_scenario(client: TestClient, app_db: ModuleType) -> None:
    from app.core.db import with_tenant
    from app.modules.v1.storyboard import service
    from app.modules.v1.storyboard.models import Shot

    fx = base_flow(client, app_db)
    hdrs, tid = fx["hdrs"], fx["team_id"]
    shot = create_shot(client, hdrs, fx["scene_id"], action_desc="Base")
    tenant_uuid, shot_uuid = uuid.UUID(tid), uuid.UUID(shot["id"])

    with with_tenant(tenant_uuid) as session:
        row = session.get(Shot, shot_uuid)
        assert row is not None
        updated = service.apply_shot_patch(session, row, {"action_desc": "Patched"}, 1)
        assert updated.rev == 2 and updated.action_desc == "Patched"
    updates = audits(app_db, tid, "shot.update")
    assert len(updates) == 1
    assert updates[0].actor_id is None
    assert updates[0].meta == {"fields": ["action_desc"]}
    assert str(updates[0].target_id) == shot["id"]
    assert_clean(updates[0].meta)
    url = f"/api/v1/shots/{shot['id']}"
    assert client.get(url, headers=hdrs).json()["rev"] == 2

    # Business update and audit roll back together when the transaction fails.
    try:
        with with_tenant(tenant_uuid) as session:
            row = session.get(Shot, shot_uuid)
            assert row is not None
            service.apply_shot_patch(session, row, {"action_desc": "Rolled back"}, 2)
            raise RuntimeError("boom")
    except RuntimeError:
        pass
    assert len(audits(app_db, tid, "shot.update")) == 1
    current = client.get(url, headers=hdrs).json()
    assert current["rev"] == 2 and current["action_desc"] == "Patched"


def run_isolation_scenario(client: TestClient, app_db: ModuleType) -> None:
    fx = base_flow(client, app_db, "A")
    other = base_flow(client, app_db, "B")
    hdrs, sid, tid, ep_id = fx["hdrs"], fx["scene_id"], fx["team_id"], fx["episode_id"]
    bh = other["hdrs"]
    a_asset, a_ver = seed_asset(app_db, tid)
    a_scene_asset, _ = seed_asset(app_db, tid, asset_type="scene", name="S")
    b_asset, b_ver = seed_asset(app_db, other["team_id"])

    shots_url = f"/api/v1/scenes/{sid}/shots"
    scene_url = f"/api/v1/scenes/{sid}"
    ok_shot = client.post(
        shots_url,
        json={
            "action_desc": "Base",
            "scene_asset_id": a_scene_asset,
            "character_ids": [a_asset],
            "prop_ids": [a_asset],
            "costume_ids": [a_asset],
            "ref_image_ids": [a_ver],
        },
        headers=hdrs,
    )
    expect(ok_shot, 201)
    shot = ok_shot.json()
    assert shot["character_ids"] == [a_asset] and shot["ref_image_ids"] == [a_ver]
    for bad in (
        {"scene_asset_id": b_asset},
        {"character_ids": [b_asset]},
        {"prop_ids": [b_asset]},
        {"costume_ids": [b_asset]},
        {"ref_image_ids": [b_ver]},
        {"character_ids": [a_asset, b_asset]},
        {"scene_asset_id": str(uuid.uuid4())},
        {"ref_image_ids": [str(uuid.uuid4())]},
    ):
        expect(client.post(shots_url, json=bad, headers=hdrs), 422, "VALIDATION_ERROR")
        expect(patch_shot(client, hdrs, shot["id"], 1, bad), 422, "VALIDATION_ERROR")
    assert len(list_shots(client, hdrs, sid)) == 1
    expect(client.patch(scene_url, json={"scene_asset_id": b_asset}, headers=hdrs), 422)
    scene_ok = client.patch(scene_url, json={"scene_asset_id": a_asset}, headers=hdrs)
    expect(scene_ok, 200)
    assert scene_ok.json()["scene_asset_id"] == a_asset

    batch = f"/api/v1/episodes/{ep_id}/shots/batch-update"
    batch_body = {"items": [{"shot_id": shot["id"], "rev": 1, "fields": {"shot_size": "close"}}]}
    expect(client.get(f"/api/v1/episodes/{ep_id}/scenes", headers=bh), 404, "NOT_FOUND")
    expect(client.patch(scene_url, json={"title": "x"}, headers=bh), 404, "NOT_FOUND")
    expect(client.delete(scene_url, headers=bh), 404, "NOT_FOUND")
    expect(client.get(f"{scene_url}/shots", headers=bh), 404, "NOT_FOUND")
    expect(client.post(shots_url, json={}, headers=bh), 404, "NOT_FOUND")
    expect(client.post(f"{scene_url}/shots/reorder", json={"shot_ids": []}, headers=bh), 404)
    expect(client.get(f"/api/v1/shots/{shot['id']}", headers=bh), 404, "NOT_FOUND")
    expect(patch_shot(client, bh, shot["id"], 1, {"action_desc": "x"}), 404)
    expect(client.delete(f"/api/v1/shots/{shot['id']}", headers=bh), 404)
    expect(client.post(f"/api/v1/shots/{shot['id']}/lock", headers=bh), 404)
    expect(client.post(f"/api/v1/shots/{shot['id']}/unlock", headers=bh), 404)
    expect(client.post(f"/api/v1/shots/{shot['id']}/duplicate", headers=bh), 404)
    expect(client.post(batch, json=batch_body, headers=bh), 404, "NOT_FOUND")
    expect(client.delete(scene_url, headers=hdrs), 204)
    assert client.get("/api/v1/trash", headers=bh).json() == []
    expect(client.post(f"{scene_url}/restore", headers=bh), 404)
    expect(client.post(f"/api/v1/shots/{shot['id']}/restore", headers=bh), 404)
    expect(client.post(f"{scene_url}/restore", headers=hdrs), 200)
    expect(client.post(f"{scene_url}/restore", headers=bh), 404)

    _rv, rv_tokens, _ = member(client, app_db, tid, "reviewer")
    _vw, vw_tokens, _ = member(client, app_db, tid, "viewer")
    _ed, ed_tokens, _ = member(client, app_db, tid, "editor")
    rh, vh, eh = headers(rv_tokens, tid), headers(vw_tokens, tid), headers(ed_tokens, tid)
    for h in (rh, vh):
        expect(client.get(f"/api/v1/episodes/{ep_id}/scenes", headers=h), 200)
        expect(client.get(f"{scene_url}/shots", headers=h), 200)
        expect(client.get(f"/api/v1/shots/{shot['id']}", headers=h), 200)
        expect(client.post(shots_url, json={}, headers=h), 403, "FORBIDDEN")
        expect(client.patch(scene_url, json={"title": "x"}, headers=h), 403, "FORBIDDEN")
        expect(client.delete(scene_url, headers=h), 403, "FORBIDDEN")
        expect(patch_shot(client, h, shot["id"], 1, {"action_desc": "x"}), 403, "FORBIDDEN")
        expect(client.delete(f"/api/v1/shots/{shot['id']}", headers=h), 403)
        expect(client.post(f"/api/v1/shots/{shot['id']}/lock", headers=h), 403)
        expect(client.post(f"/api/v1/shots/{shot['id']}/unlock", headers=h), 403)
        expect(client.post(f"/api/v1/shots/{shot['id']}/duplicate", headers=h), 403)
        reorder_body = {"shot_ids": [shot["id"]]}
        expect(client.post(f"{scene_url}/shots/reorder", json=reorder_body, headers=h), 403)
        expect(client.post(batch, json=batch_body, headers=h), 403)
    ed_shot = create_shot(client, eh, sid)
    expect(patch_shot(client, eh, ed_shot["id"], 1, {"action_desc": "Ed"}), 200)
    expect(client.post(f"/api/v1/shots/{ed_shot['id']}/lock", headers=eh), 200)
    expect(client.post(f"/api/v1/shots/{ed_shot['id']}/unlock", headers=eh), 200)
    dup = client.post(f"/api/v1/shots/{ed_shot['id']}/duplicate", headers=eh)
    expect(dup, 201)
    rid = dup.json()["id"]
    order = {"shot_ids": [rid, ed_shot["id"], shot["id"]]}
    expect(client.post(f"{scene_url}/shots/reorder", json=order, headers=eh), 200)
    expect(client.delete(f"/api/v1/shots/{ed_shot['id']}", headers=eh), 204)
    expect(client.post(f"/api/v1/shots/{ed_shot['id']}/restore", headers=vh), 403, "FORBIDDEN")
    expect(client.post(f"/api/v1/shots/{ed_shot['id']}/restore", headers=eh), 200)

    ped, ped_tokens, _ = member(client, app_db, tid, "viewer")
    prv, prv_tokens, _ = member(client, app_db, tid, "viewer")
    for user, role in ((ped, "editor"), (prv, "reviewer")):
        resp = client.post(
            f"/api/v1/projects/{fx['project_id']}/members",
            json={"user_id": user["id"], "role": role},
            headers=hdrs,
        )
        expect(resp, 201)
    ph, prh = headers(ped_tokens, tid), headers(prv_tokens, tid)
    expect(client.patch(scene_url, json={"summary": "PE"}, headers=ph), 200)
    assert create_shot(client, ph, sid)["status"] == "draft"
    expect(client.patch(scene_url, json={"summary": "PR"}, headers=prh), 403, "FORBIDDEN")
    expect(client.post(shots_url, json={}, headers=prh), 403, "FORBIDDEN")
