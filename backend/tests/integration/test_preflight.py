# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Integration tests for episode preflight validation framework (P7)."""

import uuid
from decimal import Decimal
from types import ModuleType
from typing import Any

from fastapi.testclient import TestClient
from project_test_support import (
    expect,
    headers,
    member,
    owner_team,
    project,
    rows,
    scalar,
)
from sqlalchemy import text
from storyboard_test_support import create_shot, make_episode, make_scene


def confirmed_flow(
    client: TestClient, app_db: ModuleType, suffix: str = "P7"
) -> dict[str, Any]:
    _owner, tokens, team_id = owner_team(client, suffix)
    hdrs = headers(tokens, team_id)
    pid = project(client, hdrs, f"{suffix} Drama")["id"]
    ep = make_episode(client, hdrs, pid)
    with app_db.engine.begin() as conn:
        conn.execute(
            text("UPDATE erik_episode SET script_status = 'confirmed' WHERE id = :id"),
            {"id": ep["id"]},
        )
    return {
        "team_id": team_id,
        "hdrs": hdrs,
        "project_id": pid,
        "episode_id": ep["id"],
    }


def set_balance(app_db: ModuleType, tenant_id: str, value: str) -> None:
    with app_db.engine.begin() as conn:
        conn.execute(
            text("UPDATE erik_billing_account SET credit_balance = :v WHERE tenant_id = :t"),
            {"v": value, "t": tenant_id},
        )


def preflight(
    client: TestClient, hdrs: dict[str, str], episode_id: str, action: str = "generate"
) -> Any:
    return client.post(
        f"/api/v1/episodes/{episode_id}/preflight",
        json={"action": action},
        headers=hdrs,
    )


def codes(resp: Any) -> list[str]:
    assert resp.status_code == 200, resp.text
    return [b["code"] for b in resp.json()["blockers"]]


def test_unconfirmed_episode_and_invalid_action(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    _owner, tokens, team_id = owner_team(client, "Unconf")
    hdrs = headers(tokens, team_id)
    pid = project(client, hdrs, "Unconf Drama")["id"]
    ep = make_episode(client, hdrs, pid)
    url = f"/api/v1/episodes/{ep['id']}/preflight"

    resp = client.post(url, json={"action": "generate"}, headers=hdrs)
    expect(resp, 200)
    body = resp.json()
    assert set(body) == {
        "blockers",
        "warnings",
        "estimated_credits",
        "available_credits",
    }
    assert codes(resp) == ["SCRIPT_NOT_CONFIRMED", "NO_SCENES", "NO_SHOTS"]
    assert all(b["shot_id"] is None and b["message"] for b in body["blockers"])
    assert body["warnings"] == []
    assert Decimal(str(body["estimated_credits"])) == Decimal("0")
    assert Decimal(str(body["available_credits"])) == Decimal("0")

    imported = client.post(
        f"/api/v1/episodes/{ep['id']}/script",
        json={"text": "第一场 夜 内"},
        headers=hdrs,
    )
    expect(imported, 200)
    assert codes(preflight(client, hdrs, ep["id"], "render")) == [
        "SCRIPT_NOT_CONFIRMED",
        "NO_SCENES",
        "NO_SHOTS",
    ]

    with app_db.engine.begin() as conn:
        conn.execute(
            text("UPDATE erik_episode SET script_status = 'structured' WHERE id = :id"),
            {"id": ep["id"]},
        )
    assert codes(preflight(client, hdrs, ep["id"])) == [
        "SCRIPT_NOT_CONFIRMED",
        "NO_SCENES",
        "NO_SHOTS",
    ]

    for bad in (
        {"action": "delete"},
        {"action": ""},
        {"action": None},
        {"action": 1},
        {"action": "generate", "x": 1},
        {},
    ):
        expect(client.post(url, json=bad, headers=hdrs), 422, "VALIDATION_ERROR")


def test_confirmed_episode_blockers_credits_and_validator(
    project_client: TestClient, app_db: ModuleType
) -> None:
    from app.core.db import with_tenant
    from app.core.errors import AppError
    from app.modules.v1.project import preflight as p7

    client = project_client
    fx = confirmed_flow(client, app_db, "Ready")
    hdrs, tid, ep_id = fx["hdrs"], fx["team_id"], fx["episode_id"]
    set_balance(app_db, tid, "60.25")

    resp = preflight(client, hdrs, ep_id)
    expect(resp, 200)
    body = resp.json()
    assert codes(resp) == ["NO_SCENES", "NO_SHOTS"]
    assert Decimal(str(body["available_credits"])) == Decimal("60.25")
    assert Decimal(str(body["estimated_credits"])) == Decimal("0")

    scene = make_scene(tid, ep_id)
    assert codes(preflight(client, hdrs, ep_id)) == ["NO_SHOTS"]

    create_shot(client, hdrs, scene["id"])
    ready = preflight(client, hdrs, ep_id)
    expect(ready, 200)
    assert ready.json()["blockers"] == []
    assert ready.json()["warnings"] == []
    assert Decimal(str(ready.json()["estimated_credits"])) == Decimal("0")
    assert Decimal(str(ready.json()["available_credits"])) == Decimal("60.25")
    assert codes(preflight(client, hdrs, ep_id, "render")) == []

    with with_tenant(tid) as session:
        try:
            p7.validate_episode(
                session, uuid.UUID(tid), uuid.UUID(ep_id), "bogus"
            )
        except AppError as exc:
            assert exc.code == "VALIDATION_ERROR" and exc.status_code == 422
        else:
            raise AssertionError("invalid action must be rejected")

    with app_db.engine.begin() as conn:
        conn.execute(
            text("DELETE FROM erik_billing_account WHERE tenant_id = :t"), {"t": tid}
        )
    missing = preflight(client, hdrs, ep_id)
    expect(missing, 200)
    assert Decimal(str(missing.json()["available_credits"])) == Decimal("0")


def test_registered_checks_and_estimates_are_action_scoped(
    project_client: TestClient, app_db: ModuleType
) -> None:
    from app.modules.v1.project import preflight as p7
    from app.modules.v1.project.preflight import Blocker

    client = project_client
    fx = confirmed_flow(client, app_db, "Reg")
    hdrs, tid, ep_id = fx["hdrs"], fx["team_id"], fx["episode_id"]
    set_balance(app_db, tid, "10.00")
    scene = make_scene(tid, ep_id)
    create_shot(client, hdrs, scene["id"])
    seen: list[tuple[str, str, str]] = []

    def generate_check(session: Any, tenant_id: uuid.UUID, episode: Any) -> list[Blocker]:
        seen.append((str(tenant_id), str(episode.id), episode.script_status))
        return [Blocker(code="FAKE_BLOCK", message="generate check blocker")]

    def second_check(session: Any, tenant_id: uuid.UUID, episode: Any) -> list[Blocker]:
        return [Blocker(code="SECOND_BLOCK", message="second generate blocker")]

    def render_check(session: Any, tenant_id: uuid.UUID, episode: Any) -> list[Blocker]:
        return [Blocker(code="RENDER_ONLY", message="render check blocker")]

    def estimate(session: Any, tenant_id: uuid.UUID, episode: Any) -> Decimal:
        return Decimal("2.50")

    p7.clear_checks()
    for bad in ("delete", ""):
        try:
            p7.register_check(bad, generate_check)  # type: ignore[arg-type]
        except ValueError:
            pass
        else:
            raise AssertionError(f"invalid action {bad!r} must be rejected")
    p7.register_check("generate", generate_check)
    p7.register_check("generate", second_check)
    p7.register_check("render", render_check)
    p7.register_estimate("generate", estimate)
    try:
        gen = preflight(client, hdrs, ep_id, "generate")
        expect(gen, 200)
        body = gen.json()
        assert codes(gen) == ["FAKE_BLOCK", "SECOND_BLOCK"]
        assert Decimal(str(body["estimated_credits"])) == Decimal("2.50")
        assert seen == [(tid, ep_id, "confirmed")]

        rnd = preflight(client, hdrs, ep_id, "render")
        expect(rnd, 200)
        assert codes(rnd) == ["RENDER_ONLY"]
        assert Decimal(str(rnd.json()["estimated_credits"])) == Decimal("0")

        unconf = make_episode(client, hdrs, fx["project_id"])
        mixed = preflight(client, hdrs, unconf["id"])
        assert codes(mixed) == [
            "SCRIPT_NOT_CONFIRMED",
            "NO_SCENES",
            "NO_SHOTS",
            "FAKE_BLOCK",
            "SECOND_BLOCK",
        ]
    finally:
        p7.clear_checks()

    after = preflight(client, hdrs, ep_id, "generate")
    expect(after, 200)
    assert after.json()["blockers"] == []
    assert Decimal(str(after.json()["estimated_credits"])) == Decimal("0")


def test_orphan_shot_referencing_soft_deleted_scene(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    fx = confirmed_flow(client, app_db, "Orphan")
    hdrs, tid, ep_id = fx["hdrs"], fx["team_id"], fx["episode_id"]
    scene1 = make_scene(tid, ep_id)
    create_shot(client, hdrs, scene1["id"])
    scene2 = make_scene(tid, ep_id)
    orphan = create_shot(client, hdrs, scene2["id"])

    ready = preflight(client, hdrs, ep_id)
    expect(ready, 200)
    assert ready.json()["blockers"] == []

    with app_db.engine.begin() as conn:
        conn.execute(
            text("UPDATE erik_scene SET deleted_at = now() WHERE id = :id"),
            {"id": scene2["id"]},
        )

    for action in ("generate", "render"):
        resp = preflight(client, hdrs, ep_id, action)
        expect(resp, 200)
        blockers = resp.json()["blockers"]
        assert [b["code"] for b in blockers] == ["DELETED_PARENT_REFERENCE"]
        assert blockers[0]["shot_id"] == orphan["id"]
        assert blockers[0]["message"]


def test_preflight_has_no_side_effects(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    fx = confirmed_flow(client, app_db, "ReadOnly")
    hdrs, tid, ep_id = fx["hdrs"], fx["team_id"], fx["episode_id"]
    set_balance(app_db, tid, "25.00")
    scene = make_scene(tid, ep_id)
    create_shot(client, hdrs, scene["id"])

    def snapshot() -> dict[str, Any]:
        return {
            "episode": rows(
                app_db,
                "SELECT id, script_status, updated_at, deleted_at FROM erik_episode "
                "WHERE tenant_id = :t ORDER BY id",
                t=tid,
            ),
            "scene": rows(
                app_db,
                "SELECT id, updated_at, deleted_at FROM erik_scene "
                "WHERE tenant_id = :t ORDER BY id",
                t=tid,
            ),
            "shot": rows(
                app_db,
                "SELECT id, rev, updated_at, deleted_at FROM erik_shot "
                "WHERE tenant_id = :t ORDER BY id",
                t=tid,
            ),
            "audit": scalar(
                app_db, "SELECT count(*) FROM erik_audit_log WHERE tenant_id = :t", t=tid
            ),
            "ledger": scalar(
                app_db, "SELECT count(*) FROM erik_credit_ledger WHERE tenant_id = :t", t=tid
            ),
            "hold": scalar(
                app_db, "SELECT count(*) FROM erik_credit_hold WHERE tenant_id = :t", t=tid
            ),
            "balance": scalar(
                app_db,
                "SELECT credit_balance FROM erik_billing_account WHERE tenant_id = :t",
                t=tid,
            ),
        }

    before = snapshot()
    for action in ("generate", "render"):
        expect(preflight(client, hdrs, ep_id, action), 200)
    assert snapshot() == before


def test_preflight_not_found_unauthorized_and_member_access(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    fx = confirmed_flow(client, app_db, "Auth")
    hdrs, tid, ep_id = fx["hdrs"], fx["team_id"], fx["episode_id"]
    url = f"/api/v1/episodes/{ep_id}/preflight"

    expect(client.post(url, json={"action": "generate"}), 401, "UNAUTHORIZED")
    expect(preflight(client, hdrs, ep_id), 200)

    _viewer, v_tokens, _addr = member(client, app_db, tid, "viewer")
    expect(preflight(client, headers(v_tokens, tid), ep_id), 200)

    _ou, otokens, oteam = owner_team(client, "Other")
    expect(preflight(client, headers(otokens, oteam), ep_id), 404, "NOT_FOUND")
    expect(preflight(client, headers(otokens, tid), ep_id), 404, "NOT_FOUND")
    expect(
        client.post(
            f"/api/v1/episodes/{uuid.uuid4()}/preflight",
            json={"action": "generate"},
            headers=hdrs,
        ),
        404,
        "NOT_FOUND",
    )

    deleted = make_episode(client, hdrs, fx["project_id"])
    expect(client.delete(f"/api/v1/episodes/{deleted['id']}", headers=hdrs), 204)
    expect(preflight(client, hdrs, deleted["id"]), 404, "NOT_FOUND")

    second = make_episode(client, hdrs, fx["project_id"])
    expect(client.delete(f"/api/v1/projects/{fx['project_id']}", headers=hdrs), 204)
    expect(preflight(client, hdrs, second["id"]), 404, "NOT_FOUND")
