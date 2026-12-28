# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Integration tests for G1 billing primitives (hold/settle/release/budget/alerts)."""

import threading
import uuid
from decimal import Decimal
from typing import Any

import pytest
from billing_test_support import (
    make_task,
    seed_billing_fixture,
    set_budget,
    set_daily_cap,
)
from sqlalchemy import func, select

pytest_plugins = ["billing_test_support"]


def D(value: Any) -> Decimal:
    return Decimal(str(value))


# --------------------------------------------------------------------------
# Primitives
# --------------------------------------------------------------------------


def test_create_hold_concurrent_grants_exactly_available(billing_env: Any) -> None:
    from app.core.db import with_tenant
    from app.core.errors import AppError
    from app.modules.v1.billing import service
    from app.modules.v1.billing.models import CreditHold

    fx = seed_billing_fixture(billing_env, balance="50.00")
    tid = fx["tenant_id"]
    task_ids = [make_task(billing_env, fx) for _ in range(20)]
    barrier = threading.Barrier(20, timeout=20)
    outcomes: list[tuple[str, int | None]] = []
    lock = threading.Lock()

    def _worker(task_id: uuid.UUID) -> None:
        try:
            barrier.wait()
            with with_tenant(tid) as session:
                service.create_hold(
                    session,
                    tenant_id=tid,
                    task_id=task_id,
                    amount=10,
                    project_id=fx["project_id"],
                    episode_id=fx["episode_id"],
                    shot_id=fx["shot_id"],
                )
            outcome: tuple[str, int | None] = ("ok", None)
        except AppError as exc:
            outcome = (exc.code, exc.status_code)
        except BaseException as exc:  # noqa: BLE001 - asserted empty below
            outcome = (f"unexpected:{exc!r}", None)
        with lock:
            outcomes.append(outcome)

    threads = [threading.Thread(target=_worker, args=(task_id,)) for task_id in task_ids]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=40)
    assert all(not thread.is_alive() for thread in threads)
    assert len(outcomes) == 20
    assert outcomes.count(("ok", None)) == 5, outcomes
    assert outcomes.count(("INSUFFICIENT_AVAILABLE_CREDITS", 402)) == 15, outcomes
    with with_tenant(tid) as session:
        active = session.scalar(
            select(func.count()).select_from(CreditHold).where(
                CreditHold.tenant_id == tid, CreditHold.status == "held"
            )
        )
        assert active == 5
        assert service.available_credits(session, tid) == D("0.00")


def test_hold_settle_overage_negative_balance_and_idempotent_retry(billing_env: Any) -> None:
    from app.core.db import with_tenant
    from app.core.errors import AppError
    from app.modules.v1.billing import service
    from app.modules.v1.billing.models import CreditLedger
    from app.modules.v1.tenant.models import BillingAccount

    fx = seed_billing_fixture(billing_env, balance="10.00")
    tid = fx["tenant_id"]
    task1 = make_task(billing_env, fx)
    task2 = make_task(billing_env, fx)
    with with_tenant(tid) as session:
        hold = service.create_hold(session, tenant_id=tid, task_id=task1, amount=10)
        assert hold.status == "held"
        assert hold.amount == D("10.00")
        assert (hold.project_id, hold.episode_id, hold.shot_id) == (
            fx["project_id"], fx["episode_id"], fx["shot_id"]
        )
        assert service.available_credits(session, tid) == D("0.00")
        settled = service.settle_hold(
            session, tenant_id=tid, task_id=task1, actual_credits=15, provider_cost="0.25"
        )
        assert settled.status == "settled"
        assert settled.closed_at is not None
    with with_tenant(tid) as session:
        account = session.get(BillingAccount, tid)
        assert account is not None and account.credit_balance == D("-5.00")
        assert service.available_credits(session, tid) == D("-5.00")
        rows = list(
            session.scalars(
                select(CreditLedger).where(
                    CreditLedger.task_id == task1, CreditLedger.kind == "consume"
                )
            )
        )
        assert len(rows) == 1
        assert rows[0].amount == D("-15.00")
        assert rows[0].balance_after == D("-5.00")
        assert rows[0].note == "provider_cost=0.250000"
        again = service.settle_hold(
            session, tenant_id=tid, task_id=task1, actual_credits=99, provider_cost="9"
        )
        assert again.status == "settled"
        count = session.scalar(
            select(func.count()).select_from(CreditLedger).where(CreditLedger.task_id == task1)
        )
        assert count == 1
        assert service.available_credits(session, tid) == D("-5.00")
    with pytest.raises(AppError) as blocked:
        with with_tenant(tid) as session:
            service.create_hold(session, tenant_id=tid, task_id=task2, amount=1)
    assert blocked.value.code == "INSUFFICIENT_AVAILABLE_CREDITS"
    assert blocked.value.status_code == 402


def test_release_hold_idempotent_and_task_reusable(billing_env: Any) -> None:
    from app.core.db import with_tenant
    from app.core.errors import AppError
    from app.modules.v1.billing import service
    from app.modules.v1.billing.models import CreditLedger

    fx = seed_billing_fixture(billing_env, balance="20.00")
    tid = fx["tenant_id"]
    task = make_task(billing_env, fx)
    with with_tenant(tid) as session:
        hold = service.create_hold(session, tenant_id=tid, task_id=task, amount="15.00")
        assert service.available_credits(session, tid) == D("5.00")
        released = service.release_hold(session, tenant_id=tid, task_id=task)
        assert released.id == hold.id and released.status == "released"
        assert released.closed_at is not None
        assert service.available_credits(session, tid) == D("20.00")
    with with_tenant(tid) as session:
        again = service.release_hold(session, tenant_id=tid, task_id=task)
        assert again.status == "released"
        assert service.available_credits(session, tid) == D("20.00")
        assert session.scalar(select(func.count()).select_from(CreditLedger)) == 0
    with pytest.raises(AppError) as conflict:
        with with_tenant(tid) as session:
            service.settle_hold(session, tenant_id=tid, task_id=task)
    assert conflict.value.code == "STATE_CONFLICT" and conflict.value.status_code == 409
    with with_tenant(tid) as session:
        rehold = service.create_hold(session, tenant_id=tid, task_id=task, amount=5)
        assert rehold.id != hold.id
        assert service.available_credits(session, tid) == D("15.00")
        settled = service.settle_hold(session, tenant_id=tid, task_id=task)
        assert settled.status == "settled"
        assert service.available_credits(session, tid) == D("15.00")
        rows = list(session.scalars(select(CreditLedger).where(CreditLedger.task_id == task)))
        assert len(rows) == 1 and rows[0].amount == D("-5.00")


def test_duplicate_active_hold_idempotent_conflict_and_validation(billing_env: Any) -> None:
    from app.core.db import with_tenant
    from app.core.errors import AppError
    from app.modules.v1.billing import service

    fx = seed_billing_fixture(billing_env, balance="50.00")
    tid = fx["tenant_id"]
    task = make_task(billing_env, fx)
    other_task = make_task(billing_env, fx)
    with with_tenant(tid) as session:
        first = service.create_hold(session, tenant_id=tid, task_id=task, amount=10)
        second = service.create_hold(session, tenant_id=tid, task_id=task, amount="10.00")
        assert second.id == first.id
        assert service._held_total(session, tid) == D("10.00")
    with pytest.raises(AppError) as conflict:
        with with_tenant(tid) as session:
            service.create_hold(session, tenant_id=tid, task_id=task, amount=12)
    assert conflict.value.code == "STATE_CONFLICT" and conflict.value.status_code == 409
    for bad_amount in (0, "-1.00"):
        with pytest.raises(AppError) as invalid:
            with with_tenant(tid) as session:
                service.create_hold(session, tenant_id=tid, task_id=task, amount=bad_amount)
        assert invalid.value.code == "VALIDATION_ERROR" and invalid.value.status_code == 422
    with pytest.raises(AppError) as missing:
        with with_tenant(tid) as session:
            service.create_hold(session, tenant_id=tid, task_id=uuid.uuid4(), amount=1)
    assert missing.value.code == "NOT_FOUND" and missing.value.status_code == 404
    with pytest.raises(AppError) as insufficient:
        with with_tenant(tid) as session:
            service.create_hold(session, tenant_id=tid, task_id=other_task, amount=41)
    assert insufficient.value.code == "INSUFFICIENT_AVAILABLE_CREDITS"
    assert insufficient.value.status_code == 402
    assert insufficient.value.details == {"available": "40.00", "required": "41.00"}


def test_frozen_tenant_rejected(billing_env: Any) -> None:
    from app.core.db import with_tenant
    from app.core.errors import AppError
    from app.modules.v1.billing import service

    fx = seed_billing_fixture(billing_env, balance="100.00", tenant_status="suspended")
    task = make_task(billing_env, fx)
    with pytest.raises(AppError) as frozen:
        with with_tenant(fx["tenant_id"]) as session:
            service.create_hold(session, tenant_id=fx["tenant_id"], task_id=task, amount=1)
    assert frozen.value.code == "TENANT_FROZEN" and frozen.value.status_code == 403


def test_daily_cap_counts_consumed_and_held(billing_env: Any) -> None:
    from app.core.db import with_tenant
    from app.core.errors import AppError
    from app.modules.v1.billing import service

    fx = seed_billing_fixture(billing_env, balance="1000.00", daily_cap=15)
    tid = fx["tenant_id"]
    t1, t2, t3, t4 = (make_task(billing_env, fx) for _ in range(4))

    def _hold(task: uuid.UUID, amount: str) -> None:
        with with_tenant(tid) as session:
            service.create_hold(session, tenant_id=tid, task_id=task, amount=amount)

    _hold(t1, "10.00")
    with pytest.raises(AppError) as capped:
        _hold(t2, "6.00")
    assert capped.value.code == "SPEND_CAP_REACHED" and capped.value.status_code == 402
    assert capped.value.details["daily_credit_cap"] == 15
    _hold(t2, "5.00")
    with with_tenant(tid) as session:
        service.release_hold(session, tenant_id=tid, task_id=t2)
        service.settle_hold(session, tenant_id=tid, task_id=t1, actual_credits=12)
    _hold(t3, "3.00")
    with pytest.raises(AppError) as capped_again:
        _hold(t4, "0.01")
    assert capped_again.value.code == "SPEND_CAP_REACHED"
    set_daily_cap(billing_env, tid, -1)
    _hold(t4, "500.00")
    with with_tenant(tid) as session:
        assert service._held_total(session, tid) == D("503.00")


def test_three_level_budgets_force_audit_and_budget_remaining(billing_env: Any) -> None:
    from sqlalchemy import text

    from app.core.db import with_tenant
    from app.core.errors import AppError
    from app.modules.v1.billing import service

    fx = seed_billing_fixture(
        billing_env, balance="1000.00", project_budget="100",
        episode_budget="50", shot_budget="20",
    )
    tid = fx["tenant_id"]
    t1, t2, t3 = (make_task(billing_env, fx) for _ in range(3))
    with with_tenant(tid) as session:
        service.create_hold(session, tenant_id=tid, task_id=t1, amount=15)
        shot_left = service.budget_remaining(session, tid, scope="shot", scope_id=fx["shot_id"])
        project_left = service.budget_remaining(
            session, tid, scope="project", scope_id=fx["project_id"]
        )
        assert shot_left == D("5.00") and project_left == D("85.00")
    with pytest.raises(AppError) as shot_exceeded:
        with with_tenant(tid) as session:
            service.create_hold(session, tenant_id=tid, task_id=t2, amount=10)
    assert shot_exceeded.value.code == "BUDGET_EXCEEDED"
    assert shot_exceeded.value.status_code == 409
    assert shot_exceeded.value.details["scope"] == "shot"
    assert shot_exceeded.value.details["budget_credits"] == "20.00"
    assert shot_exceeded.value.details["used_credits"] == "15.00"
    with with_tenant(tid) as session:
        service.settle_hold(session, tenant_id=tid, task_id=t1, actual_credits=15)
        shot_left = service.budget_remaining(session, tid, scope="shot", scope_id=fx["shot_id"])
        assert shot_left == D("5.00")
    with with_tenant(tid) as session:
        forced = service.create_hold(
            session, tenant_id=tid, task_id=t2, amount=10,
            force=True, actor_id=fx["owner_id"],
        )
        assert forced.status == "held"
    with with_tenant(tid) as session:
        remaining = {
            scope: service.budget_remaining(session, tid, scope=scope, scope_id=fx[f"{scope}_id"])
            for scope in ("shot", "episode", "project")
        }
        assert remaining == {"shot": D("-5.00"), "episode": D("25.00"), "project": D("75.00")}
        with pytest.raises(AppError) as bad_scope:
            service.budget_remaining(session, tid, scope="tenant", scope_id=fx["tenant_id"])
        assert bad_scope.value.code == "VALIDATION_ERROR"
    with billing_env.engine.connect() as conn:
        audit_rows = conn.execute(
            text("SELECT target_type, target_id, meta FROM erik_audit_log "
                 "WHERE tenant_id = :t AND action = 'budget.force'"),
            {"t": tid},
        ).mappings().all()
    assert len(audit_rows) == 1
    assert audit_rows[0]["target_type"] == "shot"
    assert audit_rows[0]["target_id"] == fx["shot_id"]
    assert audit_rows[0]["meta"]["scope"] == "shot"
    assert audit_rows[0]["meta"]["amount"] == "10.00"

    set_budget(billing_env, "shot", fx["shot_id"], None)
    set_budget(billing_env, "episode", fx["episode_id"], "20")
    with pytest.raises(AppError) as episode_exceeded:
        with with_tenant(tid) as session:
            service.create_hold(session, tenant_id=tid, task_id=t3, amount=1)
    assert episode_exceeded.value.code == "BUDGET_EXCEEDED"
    assert episode_exceeded.value.details["scope"] == "episode"
    set_budget(billing_env, "episode", fx["episode_id"], None)
    set_budget(billing_env, "project", fx["project_id"], "20")
    with pytest.raises(AppError) as project_exceeded:
        with with_tenant(tid) as session:
            service.create_hold(session, tenant_id=tid, task_id=t3, amount=1)
    assert project_exceeded.value.code == "BUDGET_EXCEEDED"
    assert project_exceeded.value.details["scope"] == "project"
    set_budget(billing_env, "project", fx["project_id"], None)
    with with_tenant(tid) as session:
        for scope in ("project", "episode", "shot"):
            left = service.budget_remaining(session, tid, scope=scope, scope_id=fx[f"{scope}_id"])
            assert left is None
        service.create_hold(session, tenant_id=tid, task_id=t3, amount=100)


def test_budget_alerts_80_and_100_once_per_scope_and_threshold(billing_env: Any) -> None:
    from sqlalchemy import text

    from app.core.db import with_tenant
    from app.modules.v1.billing import service

    fx = seed_billing_fixture(
        billing_env, balance="1000.00", owners=2, project_budget="100",
        episode_budget="100", shot_budget="100",
    )
    tid = fx["tenant_id"]
    t1, t2, t3, t4 = (make_task(billing_env, fx) for _ in range(4))

    def _notifications() -> list[Any]:
        with billing_env.engine.connect() as conn:
            return list(
                conn.execute(
                    text(
                        "SELECT user_id, kind, payload FROM erik_notification "
                        "WHERE tenant_id = :t ORDER BY user_id, payload::text"
                    ),
                    {"t": tid},
                ).mappings().all()
            )

    with with_tenant(tid) as session:
        service.create_hold(session, tenant_id=tid, task_id=t1, amount=70)
    assert _notifications() == []
    with with_tenant(tid) as session:
        service.create_hold(session, tenant_id=tid, task_id=t2, amount=10)
    rows = _notifications()
    assert len(rows) == 6
    assert {r["kind"] for r in rows} == {"budget_threshold"}
    assert {r["payload"]["threshold"] for r in rows} == {80}
    assert {r["payload"]["scope"] for r in rows} == {"project", "episode", "shot"}
    assert {r["payload"]["scope_id"] for r in rows} == {
        str(fx["project_id"]), str(fx["episode_id"]), str(fx["shot_id"])
    }
    assert {r["user_id"] for r in rows} == set(fx["owner_ids"])
    with with_tenant(tid) as session:
        service.create_hold(session, tenant_id=tid, task_id=t1, amount=70)
        service.create_hold(session, tenant_id=tid, task_id=t3, amount=5)
    assert len(_notifications()) == 6
    with with_tenant(tid) as session:
        service.settle_hold(session, tenant_id=tid, task_id=t1, actual_credits=100)
    rows = _notifications()
    assert len(rows) == 12
    counts: dict[tuple[str, int], int] = {}
    for row in rows:
        key = (row["payload"]["scope"], row["payload"]["threshold"])
        counts[key] = counts.get(key, 0) + 1
    assert counts == {
        ("project", 80): 2, ("episode", 80): 2, ("shot", 80): 2,
        ("project", 100): 2, ("episode", 100): 2, ("shot", 100): 2,
    }
    with with_tenant(tid) as session:
        service.settle_hold(session, tenant_id=tid, task_id=t2, actual_credits=10)
        service.settle_hold(session, tenant_id=tid, task_id=t3, actual_credits=5)
    set_budget(billing_env, "project", fx["project_id"], "200")
    set_budget(billing_env, "episode", fx["episode_id"], "200")
    set_budget(billing_env, "shot", fx["shot_id"], "200")
    with with_tenant(tid) as session:
        service.create_hold(session, tenant_id=tid, task_id=t4, amount=1)
    assert len(_notifications()) == 12


def test_settle_hold_after_scope_soft_deleted_still_charges(billing_env: Any) -> None:
    from sqlalchemy import text

    from app.core.db import with_tenant
    from app.modules.v1.billing import service
    from app.modules.v1.billing.models import CreditLedger

    fx = seed_billing_fixture(billing_env, balance="20.00", shot_budget="10")
    tid = fx["tenant_id"]
    task = make_task(billing_env, fx)
    with with_tenant(tid) as session:
        service.create_hold(session, tenant_id=tid, task_id=task, amount=5)
    with billing_env.engine.begin() as conn:
        conn.execute(
            text("UPDATE erik_shot SET deleted_at = now() WHERE id = :id"),
            {"id": fx["shot_id"]},
        )
    with with_tenant(tid) as session:
        settled = service.settle_hold(session, tenant_id=tid, task_id=task, actual_credits=5)
        assert settled.status == "settled"
        assert service._read_balance(session, tid) == D("15.00")
        row = session.scalar(
            select(CreditLedger).where(CreditLedger.task_id == task)
        )
        assert row is not None and row.amount == D("-5.00")


def test_consume_direct_enforces_frozen_cap_and_budget(billing_env: Any) -> None:
    from app.core.db import with_tenant
    from app.core.errors import AppError
    from app.modules.v1.billing import service

    frozen_fx = seed_billing_fixture(billing_env, balance="100.00", tenant_status="suspended")
    frozen_task = make_task(billing_env, frozen_fx)
    with pytest.raises(AppError) as frozen:
        with with_tenant(frozen_fx["tenant_id"]) as session:
            service.consume_direct(
                session,
                tenant_id=frozen_fx["tenant_id"],
                task_id=frozen_task,
                credits=5,
                amount=1,
            )
    assert frozen.value.code == "TENANT_FROZEN" and frozen.value.status_code == 403

    cap_fx = seed_billing_fixture(billing_env, balance="100.00", daily_cap=5)
    cap_task = make_task(billing_env, cap_fx)
    with pytest.raises(AppError) as capped:
        with with_tenant(cap_fx["tenant_id"]) as session:
            service.consume_direct(
                session,
                tenant_id=cap_fx["tenant_id"],
                task_id=cap_task,
                credits=6,
                amount=1,
            )
    assert capped.value.code == "SPEND_CAP_REACHED" and capped.value.status_code == 402

    budget_fx = seed_billing_fixture(
        billing_env, balance="100.00", shot_budget="4"
    )
    budget_task = make_task(billing_env, budget_fx)
    with pytest.raises(AppError) as budget:
        with with_tenant(budget_fx["tenant_id"]) as session:
            service.consume_direct(
                session,
                tenant_id=budget_fx["tenant_id"],
                task_id=budget_task,
                credits=5,
                amount=1,
                project_id=budget_fx["project_id"],
                episode_id=budget_fx["episode_id"],
                shot_id=budget_fx["shot_id"],
            )
    assert budget.value.code == "BUDGET_EXCEEDED" and budget.value.status_code == 409
