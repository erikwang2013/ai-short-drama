# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Endpoint integration tests for G1 billing router (summary/ledger/estimate/costs/usage)."""

import uuid
from decimal import Decimal
from typing import Any

from billing_test_support import add_attempt, make_model, make_task, set_balance
from project_test_support import expect, headers, member, owner_team
from storyboard_test_support import base_flow, create_shot, make_episode, make_scene


def D(value: Any) -> Decimal:
    return Decimal(str(value))


def test_billing_summary_ledger_usage_and_cross_tenant(
    project_client: Any, app_db: Any
) -> None:
    from app.core.db import with_tenant
    from app.modules.v1.billing import service

    flow = base_flow(project_client, app_db, "Billing")
    tid = flow["team_id"]
    hdrs = flow["hdrs"]
    shot = create_shot(project_client, hdrs, flow["scene_id"])
    set_balance(app_db, uuid.UUID(tid), "100.00")
    fx = {
        "tenant_id": uuid.UUID(tid),
        "project_id": uuid.UUID(flow["project_id"]),
        "episode_id": uuid.UUID(flow["episode_id"]),
        "shot_id": uuid.UUID(shot["id"]),
    }
    task1, task2 = make_task(app_db, fx), make_task(app_db, fx)
    with with_tenant(tid) as session:
        service.create_hold(session, tenant_id=fx["tenant_id"], task_id=task1, amount=20)
        service.settle_hold(
            session, tenant_id=fx["tenant_id"], task_id=task1,
            actual_credits=15, provider_cost="1.5",
        )
    body = project_client.get("/api/v1/billing/summary", headers=hdrs).json()
    assert D(body["balance"]) == D("85.00") and D(body["held"]) == D("0.00")
    assert D(body["available"]) == D("85.00")
    assert D(body["daily_consumed"]) == D("15.00")
    assert body["daily_credit_cap"] == 3000
    assert body["active_holds"] == 0 and body["ledger_entries"] == 1
    with with_tenant(tid) as session:
        service.create_hold(session, tenant_id=fx["tenant_id"], task_id=task2, amount=10)
    body = project_client.get("/api/v1/billing/summary", headers=hdrs).json()
    assert D(body["held"]) == D("10.00") and D(body["available"]) == D("75.00")
    assert body["active_holds"] == 1
    page = project_client.get("/api/v1/billing/ledger?limit=1", headers=hdrs)
    expect(page, 200)
    first = page.json()
    assert len(first["items"]) == 1 and first["next_cursor"] is None
    assert first["items"][0]["task_id"] == str(task1)
    assert D(first["items"][0]["amount"]) == D("-15.00")
    assert D(first["items"][0]["balance_after"]) == D("85.00")
    with with_tenant(tid) as session:
        service.settle_hold(session, tenant_id=fx["tenant_id"], task_id=task2, actual_credits=10)
    page1 = project_client.get("/api/v1/billing/ledger?limit=1", headers=hdrs).json()
    assert page1["items"][0]["task_id"] == str(task2)
    assert page1["next_cursor"] is not None
    page2 = project_client.get(
        f"/api/v1/billing/ledger?limit=1&cursor={page1['next_cursor']}", headers=hdrs
    ).json()
    assert len(page2["items"]) == 1 and page2["items"][0]["task_id"] == str(task1)
    assert page2["next_cursor"] is None
    bad_cursor = project_client.get("/api/v1/billing/ledger?cursor=abc", headers=hdrs)
    expect(bad_cursor, 400, "INVALID_CURSOR")
    usage = project_client.get("/api/v1/usage", headers=hdrs)
    expect(usage, 200)
    assert usage.json()["limits"]["daily_credit_cap"] == 3000
    assert usage.json()["usage"] == []
    with app_db.engine.begin() as conn:
        from sqlalchemy import text

        conn.execute(
            text(
                "INSERT INTO erik_quota_usage (tenant_id, metric, period_start, used, limit_value) "
                "VALUES (:t, 'credits', DATE '2026-12-01', 15, 3000)"
            ),
            {"t": tid},
        )
    usage_rows = project_client.get("/api/v1/usage", headers=hdrs).json()["usage"]
    assert len(usage_rows) == 1
    assert usage_rows[0]["metric"] == "credits"
    assert D(usage_rows[0]["used"]) == D("15.00")
    assert D(usage_rows[0]["limit_value"]) == D("3000.00")
    _ed, ed_tokens, _addr = member(project_client, app_db, tid, "editor")
    expect(project_client.get("/api/v1/billing/summary", headers=headers(ed_tokens, tid)), 200)
    _ou, other_tokens, _ot = owner_team(project_client, "BillingOther")
    for path in ("/api/v1/billing/summary", "/api/v1/billing/ledger", "/api/v1/usage"):
        expect(project_client.get(path, headers=headers(other_tokens, tid)), 404, "NOT_FOUND")


def test_pricing_estimate_endpoint(project_client: Any, app_db: Any) -> None:
    from sqlalchemy import text

    from app.modules.v1.generation.route_cache import invalidate_route_cache

    flow = base_flow(project_client, app_db, "Estimate")
    tid = uuid.UUID(flow["team_id"])
    hdrs = flow["hdrs"]
    shot = create_shot(project_client, hdrs, flow["scene_id"])
    sid = shot["id"]
    with app_db.engine.begin() as conn:
        conn.execute(
            text("UPDATE erik_shot SET duration_sec = 4 WHERE id = :id"), {"id": sid}
        )
    set_balance(app_db, tid, "42.50")
    no_route = project_client.get(
        f"/api/v1/pricing/estimate?shot_id={sid}&kind=keyframe", headers=hdrs
    )
    expect(no_route, 409, "NO_ROUTE")
    kf_model = make_model(app_db, kind="keyframe", purpose="keyframe", unit="image",
                          unit_price="0.5", credit_rate="10", tenant_id=tid,
                          route_params={"n": 2})
    make_model(app_db, kind="video", purpose="main_shot", unit="second",
               unit_price="0.333333", credit_rate="10", tenant_id=tid)
    make_model(app_db, kind="llm", purpose="script_structure", unit="1k_tokens",
               unit_price="0.002", credit_rate="1000", tenant_id=tid,
               route_params={"max_tokens": 1500})
    make_model(app_db, kind="tts", purpose="voice", unit_price=None, tenant_id=tid)
    invalidate_route_cache(tid)

    def _estimate(kind: str) -> dict[str, Any]:
        resp = project_client.get(
            f"/api/v1/pricing/estimate?shot_id={sid}&kind={kind}", headers=hdrs
        )
        expect(resp, 200)
        out: dict[str, Any] = resp.json()
        return out

    keyframe = _estimate("keyframe")
    assert keyframe["purpose"] == "keyframe" and keyframe["unit"] == "image"
    assert keyframe["provider_code"] == kf_model["provider_code"]
    assert keyframe["provider_model_id"] == str(kf_model["model_id"])
    assert keyframe["model_key"] == kf_model["model_key"]
    assert D(keyframe["units"]) == D("2") and D(keyframe["estimated_credits"]) == D("10.00")
    assert D(keyframe["available_credits"]) == D("42.50")
    video = _estimate("video")
    assert video["purpose"] == "main_shot" and video["unit"] == "second"
    assert D(video["units"]) == D("4") and D(video["estimated_credits"]) == D("13.33")
    llm = _estimate("llm")
    assert llm["purpose"] == "script_structure" and llm["unit"] == "1k_tokens"
    assert D(llm["units"]) == D("1.5") and D(llm["estimated_credits"]) == D("3.00")
    expect(
        project_client.get(f"/api/v1/pricing/estimate?shot_id={sid}&kind=tts", headers=hdrs),
        409,
        "NO_PRICE",
    )
    _ou, other_tokens, other_tid = owner_team(project_client, "EstimateOther")
    expect(
        project_client.get(
            f"/api/v1/pricing/estimate?shot_id={sid}&kind=keyframe",
            headers=headers(other_tokens, other_tid),
        ),
        404,
        "NOT_FOUND",
    )
    summary = project_client.get("/api/v1/billing/summary", headers=hdrs).json()
    assert D(summary["balance"]) == D("42.50") and summary["ledger_entries"] == 0
    assert summary["active_holds"] == 0


def test_project_costs_grouping_and_rbac(project_client: Any, app_db: Any) -> None:
    from sqlalchemy import text

    from app.core.db import with_tenant
    from app.modules.v1.billing import service

    flow = base_flow(project_client, app_db, "Costs")
    tid = flow["team_id"]
    hdrs = flow["hdrs"]
    pid = flow["project_id"]
    ep2 = make_episode(project_client, hdrs, pid)
    scene2 = make_scene(tid, ep2["id"])
    shot1 = create_shot(project_client, hdrs, flow["scene_id"])["id"]
    shot2 = create_shot(project_client, hdrs, scene2["id"])["id"]
    set_balance(app_db, uuid.UUID(tid), "100.00")
    model = make_model(app_db, kind="llm", purpose="script_structure")
    fx1 = {"tenant_id": uuid.UUID(tid), "project_id": uuid.UUID(pid),
           "episode_id": uuid.UUID(flow["episode_id"]), "shot_id": uuid.UUID(shot1)}
    fx2 = {"tenant_id": uuid.UUID(tid), "project_id": uuid.UUID(pid),
           "episode_id": uuid.UUID(ep2["id"]), "shot_id": uuid.UUID(shot2)}
    t1, t2 = make_task(app_db, fx1), make_task(app_db, fx2)
    with with_tenant(tid) as session:
        service.create_hold(session, tenant_id=uuid.UUID(tid), task_id=t1, amount=30)
        service.settle_hold(session, tenant_id=uuid.UUID(tid), task_id=t1, actual_credits=25)
    with with_tenant(tid) as session:
        service.create_hold(session, tenant_id=uuid.UUID(tid), task_id=t2, amount=10)
        service.settle_hold(session, tenant_id=uuid.UUID(tid), task_id=t2, actual_credits=10)
    add_attempt(app_db, tenant_id=uuid.UUID(tid), task_id=t1,
                provider_model_id=model["model_id"], cost_amount="1.5", attempt_no=1)
    add_attempt(app_db, tenant_id=uuid.UUID(tid), task_id=t1,
                provider_model_id=model["model_id"], cost_amount="0.5", attempt_no=2)
    add_attempt(app_db, tenant_id=uuid.UUID(tid), task_id=t2,
                provider_model_id=model["model_id"], cost_amount="0.75", attempt_no=1)

    def _costs(group_by: str) -> dict[str, Any]:
        resp = project_client.get(
            f"/api/v1/projects/{pid}/costs?group_by={group_by}", headers=hdrs
        )
        expect(resp, 200)
        out: dict[str, Any] = resp.json()
        return out

    by_shot = {item["key"]: item for item in _costs("shot")["items"]}
    assert set(by_shot) == {shot1, shot2}
    assert D(by_shot[shot1]["credits"]) == D("25.00")
    assert D(by_shot[shot1]["provider_cost"]) == D("2.000000")
    assert D(by_shot[shot1]["margin"]) == D("23.000000")
    assert D(by_shot[shot2]["credits"]) == D("10.00")
    assert D(by_shot[shot2]["provider_cost"]) == D("0.750000")
    assert D(by_shot[shot2]["margin"]) == D("9.250000")
    by_episode = {item["key"]: item for item in _costs("episode")["items"]}
    assert set(by_episode) == {flow["episode_id"], ep2["id"]}
    assert D(by_episode[flow["episode_id"]]["credits"]) == D("25.00")
    assert D(by_episode[ep2["id"]]["provider_cost"]) == D("0.750000")
    with app_db.engine.connect() as conn:
        today = conn.execute(
            text("SELECT to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD')")
        ).scalar()
    by_day = _costs("day")["items"]
    assert len(by_day) == 1 and by_day[0]["key"] == today
    assert D(by_day[0]["credits"]) == D("35.00")
    assert D(by_day[0]["provider_cost"]) == D("2.750000")
    assert D(by_day[0]["margin"]) == D("32.250000")
    expect(
        project_client.get(f"/api/v1/projects/{pid}/costs?group_by=bogus", headers=hdrs),
        422,
        "VALIDATION_ERROR",
    )
    _ed, ed_tokens, _addr = member(project_client, app_db, tid, "editor")
    expect(
        project_client.get(
            f"/api/v1/projects/{pid}/costs", headers=headers(ed_tokens, tid)
        ),
        403,
        "FORBIDDEN",
    )
    _pr, pr_tokens, _paddr = member(project_client, app_db, tid, "producer")
    expect(
        project_client.get(
            f"/api/v1/projects/{pid}/costs", headers=headers(pr_tokens, tid)
        ),
        200,
    )
    _ou, other_tokens, other_tid = owner_team(project_client, "CostsOther")
    expect(
        project_client.get(
            f"/api/v1/projects/{pid}/costs",
            headers=headers(other_tokens, other_tid),
        ),
        404,
        "NOT_FOUND",
    )
