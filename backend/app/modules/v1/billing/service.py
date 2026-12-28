# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Tenant credit accounting primitives: hold, settle, release, estimate, budget, alerts."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import switches
from app.core.audit import audit
from app.core.entitlements import resolve_entitlements
from app.core.errors import AppError
from app.modules.v1.billing.budget import (
    _emit_budget_alerts,
    _hold_scopes,
    _scope_budget,
    _scope_used,
    budget_remaining,
)
from app.modules.v1.billing.estimate import estimate_credits, estimate_units
from app.modules.v1.billing.models import CreditHold, CreditLedger

__all__ = [
    "available_credits",
    "budget_remaining",
    "consume_direct",
    "create_hold",
    "estimate_credits",
    "estimate_units",
    "release_hold",
    "settle_hold",
]

_CENT = Decimal("0.01")
_MICRO = Decimal("0.000001")


def _credits(value: Decimal | int | str) -> Decimal:
    return Decimal(str(value)).quantize(_CENT, rounding=ROUND_HALF_UP)


def _amount(value: Decimal | int | str) -> Decimal:
    return Decimal(str(value)).quantize(_MICRO, rounding=ROUND_HALF_UP)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _as_uuid(value: uuid.UUID | str | None) -> uuid.UUID | None:
    if value is None or isinstance(value, uuid.UUID):
        return value
    return uuid.UUID(str(value))


def _read_balance(session: Session, tenant_id: uuid.UUID) -> Decimal | None:
    # billing_account's ORM class lives in the tenant module; cross-module model
    # imports are forbidden by import-linter, so billing_account uses locked SQL.
    value = session.scalar(
        text("SELECT credit_balance FROM erik_billing_account WHERE tenant_id = :tid"),
        {"tid": tenant_id},
    )
    return None if value is None else _credits(value)


def _lock_account(session: Session, tenant_id: uuid.UUID) -> Decimal | None:
    value = session.scalar(
        text("SELECT credit_balance FROM erik_billing_account WHERE tenant_id = :tid FOR UPDATE"),
        {"tid": tenant_id},
    )
    return None if value is None else _credits(value)


def _lock_balance(session: Session, tenant_id: uuid.UUID) -> Decimal:
    value = _lock_account(session, tenant_id)
    if value is None:
        raise AppError("INSUFFICIENT_CREDITS", "Insufficient credits", 402)
    return value


def _held_total(session: Session, tenant_id: uuid.UUID) -> Decimal:
    total = session.scalar(
        select(func.coalesce(func.sum(CreditHold.amount), 0)).where(
            CreditHold.tenant_id == tenant_id,
            CreditHold.status == "held",
        )
    )
    return _credits(total or 0)


def _daily_consumed(session: Session, tenant_id: uuid.UUID) -> Decimal:
    value = session.scalar(
        text(
            "SELECT coalesce(sum(-amount), 0) FROM erik_credit_ledger "
            "WHERE tenant_id = :tid AND kind = 'consume' "
            "AND (created_at AT TIME ZONE 'UTC')::date = (now() AT TIME ZONE 'UTC')::date"
        ),
        {"tid": tenant_id},
    )
    return _credits(value or 0)


def available_credits(session: Session, tenant_id: uuid.UUID) -> Decimal:
    """Credit balance minus amounts currently held by in-flight tasks."""
    tenant_uuid = uuid.UUID(str(tenant_id))
    balance = _read_balance(session, tenant_uuid)
    if balance is None:
        return _credits(0)
    return _credits(balance - _held_total(session, tenant_uuid))


def consume_direct(
    session: Session,
    *,
    tenant_id: uuid.UUID,
    task_id: uuid.UUID,
    credits: Decimal | int | str,
    amount: Decimal | int | str,
    project_id: uuid.UUID | None = None,
    episode_id: uuid.UUID | None = None,
    shot_id: uuid.UUID | None = None,
) -> CreditLedger:
    """Charge a task's credits directly; idempotent per task via the consume index."""
    tenant_uuid = uuid.UUID(str(tenant_id))
    task_uuid = uuid.UUID(str(task_id))
    charge = _credits(credits)
    if charge < 0:
        raise AppError("VALIDATION_ERROR", "Credits to consume must not be negative", 422)
    balance = _lock_balance(session, tenant_uuid)
    existing = session.scalar(
        select(CreditLedger).where(
            CreditLedger.task_id == task_uuid,
            CreditLedger.kind == "consume",
        )
    )
    if existing is not None:
        return existing
    if _credits(balance - _held_total(session, tenant_uuid)) < charge:
        raise AppError("INSUFFICIENT_CREDITS", "Insufficient credits", 402)
    tenant_status = session.scalar(
        text("SELECT status FROM erik_tenant WHERE id = :tid"), {"tid": tenant_uuid}
    )
    if tenant_status is None:
        raise AppError("NOT_FOUND", "Tenant not found", 404)
    if tenant_status != "active":
        raise AppError("TENANT_FROZEN", "Tenant is frozen", 403)
    cap = resolve_entitlements(session, tenant_uuid).limits.daily_credit_cap
    if cap >= 0:
        spent_today = _daily_consumed(session, tenant_uuid)
        if _credits(spent_today + charge) > Decimal(cap):
            raise AppError(
                "SPEND_CAP_REACHED",
                "Daily credit cap reached",
                402,
                details={
                    "daily_credit_cap": cap,
                    "daily_consumed": str(spent_today),
                    "required": str(charge),
                },
            )
    scopes = _hold_scopes(project_id, episode_id, shot_id)
    for scope, scope_id in scopes:
        budget = _scope_budget(session, tenant_uuid, scope, scope_id)
        if budget is None:
            continue
        used = _scope_used(session, tenant_uuid, scope, scope_id)
        if _credits(used + charge) > budget:
            raise AppError(
                "BUDGET_EXCEEDED",
                "Budget exceeded",
                409,
                details={
                    "scope": scope,
                    "scope_id": str(scope_id),
                    "budget_credits": str(budget),
                    "used_credits": str(used),
                    "amount": str(charge),
                },
            )
    new_balance = _credits(balance - charge)
    try:
        with session.begin_nested():
            session.execute(
                text(
                    "UPDATE erik_billing_account SET credit_balance = :balance, updated_at = :now "
                    "WHERE tenant_id = :tid"
                ),
                {"balance": new_balance, "now": _now(), "tid": tenant_uuid},
            )
            ledger = CreditLedger(
                tenant_id=tenant_uuid,
                project_id=project_id,
                episode_id=episode_id,
                shot_id=shot_id,
                task_id=task_uuid,
                kind="consume",
                amount=-charge,
                balance_after=new_balance,
                note=f"provider_cost={_amount(amount)}",
            )
            session.add(ledger)
            session.flush()
    except IntegrityError:
        # A concurrent caller inserted the unique consume row first; our savepoint
        # rolled back the balance update, so return the winner's ledger row.
        existing = session.scalar(
            select(CreditLedger).where(
                CreditLedger.task_id == task_uuid,
                CreditLedger.kind == "consume",
            )
        )
        if existing is not None:
            return existing
        raise
    if scopes:
        _emit_budget_alerts(session, tenant_uuid, scopes)
    return ledger


# --------------------------------------------------------------------------
# Hold lifecycle
# --------------------------------------------------------------------------


def create_hold(
    session: Session,
    *,
    tenant_id: uuid.UUID,
    task_id: uuid.UUID,
    amount: Decimal | int | str,
    project_id: uuid.UUID | None = None,
    episode_id: uuid.UUID | None = None,
    shot_id: uuid.UUID | None = None,
    force: bool = False,
    actor_id: uuid.UUID | None = None,
) -> CreditHold:
    """Reserve credits for a task; locks the tenant account row to serialize holds.

    Holds count toward the tenant's daily cap and toward project/episode/shot
    budgets (consumed credits + active holds). ``force=True`` bypasses only the
    budget check and writes an ``budget.force`` audit row; the caller is
    responsible for verifying producer+ permission before passing it.
    """
    switches.assert_enabled(session, "billing_hold")
    tenant_uuid = uuid.UUID(str(tenant_id))
    task_uuid = uuid.UUID(str(task_id))
    hold_amount = _credits(amount)
    if hold_amount <= 0:
        raise AppError("VALIDATION_ERROR", "Hold amount must be positive", 422)
    pid = _as_uuid(project_id)
    eid = _as_uuid(episode_id)
    sid = _as_uuid(shot_id)

    tenant_status = session.scalar(
        text("SELECT status FROM erik_tenant WHERE id = :tid"), {"tid": tenant_uuid}
    )
    if tenant_status is None:
        raise AppError("NOT_FOUND", "Tenant not found", 404)
    if tenant_status != "active":
        raise AppError("TENANT_FROZEN", "Tenant is frozen", 403)

    task_row = session.execute(
        text(
            "SELECT project_id, episode_id, shot_id FROM erik_generation_task "
            "WHERE id = :id AND tenant_id = :tid"
        ),
        {"id": task_uuid, "tid": tenant_uuid},
    ).first()
    if task_row is None:
        raise AppError("NOT_FOUND", "Task not found", 404)
    if pid is None and task_row[0] is not None:
        pid = uuid.UUID(str(task_row[0]))
    if eid is None and task_row[1] is not None:
        eid = uuid.UUID(str(task_row[1]))
    if sid is None and task_row[2] is not None:
        sid = uuid.UUID(str(task_row[2]))

    balance = _lock_account(session, tenant_uuid)
    if balance is None:
        raise AppError("INSUFFICIENT_AVAILABLE_CREDITS", "Insufficient available credits", 402)
    existing = session.scalar(
        select(CreditHold).where(CreditHold.task_id == task_uuid, CreditHold.status == "held")
    )
    if existing is not None:
        if _credits(existing.amount) == hold_amount:
            return existing
        raise AppError("STATE_CONFLICT", "Task already has an active credit hold", 409)

    held_total = _held_total(session, tenant_uuid)
    available = _credits(balance - held_total)
    if hold_amount > available:
        raise AppError(
            "INSUFFICIENT_AVAILABLE_CREDITS",
            "Insufficient available credits",
            402,
            details={"available": str(available), "required": str(hold_amount)},
        )

    cap = resolve_entitlements(session, tenant_uuid).limits.daily_credit_cap
    if cap >= 0:
        spent_today = _daily_consumed(session, tenant_uuid)
        if _credits(spent_today + held_total + hold_amount) > Decimal(cap):
            raise AppError(
                "SPEND_CAP_REACHED",
                "Daily credit cap reached",
                402,
                details={
                    "daily_credit_cap": cap,
                    "daily_consumed": str(spent_today),
                    "held": str(held_total),
                    "required": str(hold_amount),
                },
            )

    scopes = _hold_scopes(pid, eid, sid)
    violations: list[tuple[str, uuid.UUID, Decimal, Decimal]] = []
    for scope, scope_id in scopes:
        budget = _scope_budget(session, tenant_uuid, scope, scope_id)
        if budget is None:
            continue
        used = _scope_used(session, tenant_uuid, scope, scope_id)
        if _credits(used + hold_amount) > budget:
            violations.append((scope, scope_id, budget, used))
    if violations:
        if not force:
            scope, scope_id, budget, used = violations[0]
            raise AppError(
                "BUDGET_EXCEEDED",
                "Budget exceeded",
                409,
                details={
                    "scope": scope,
                    "scope_id": str(scope_id),
                    "budget_credits": str(budget),
                    "used_credits": str(used),
                    "amount": str(hold_amount),
                },
            )
        for scope, scope_id, budget, used in violations:
            audit(
                session,
                tenant_id=tenant_uuid,
                actor_id=actor_id,
                action="budget.force",
                target_type=scope,
                target_id=scope_id,
                meta={
                    "scope": scope,
                    "scope_id": str(scope_id),
                    "budget_credits": str(budget),
                    "used_credits": str(used),
                    "amount": str(hold_amount),
                },
            )

    hold = CreditHold(
        tenant_id=tenant_uuid,
        project_id=pid,
        episode_id=eid,
        shot_id=sid,
        task_id=task_uuid,
        amount=hold_amount,
        status="held",
    )
    session.add(hold)
    session.flush()
    _emit_budget_alerts(session, tenant_uuid, scopes)
    return hold


def _latest_hold(session: Session, tenant_id: uuid.UUID, task_id: uuid.UUID) -> CreditHold | None:
    return session.scalar(
        select(CreditHold)
        .where(CreditHold.tenant_id == tenant_id, CreditHold.task_id == task_id)
        .order_by(CreditHold.created_at.desc(), CreditHold.id.desc())
        .limit(1)
        .with_for_update()
    )


def settle_hold(
    session: Session,
    *,
    tenant_id: uuid.UUID,
    task_id: uuid.UUID,
    actual_credits: Decimal | int | str | None = None,
    provider_cost: Decimal | int | str | None = None,
) -> CreditHold:
    """Settle a held reservation by charging actual credits; idempotent per task.

    Actual credits may exceed the hold (balance may go negative). Remaining
    held amount is released implicitly; repeated calls return the settled hold
    without charging again.
    """
    tenant_uuid = uuid.UUID(str(tenant_id))
    task_uuid = uuid.UUID(str(task_id))
    balance = _lock_account(session, tenant_uuid)
    hold = _latest_hold(session, tenant_uuid, task_uuid)
    if hold is None:
        raise AppError("NOT_FOUND", "Credit hold not found", 404)
    if hold.status == "settled":
        return hold
    if hold.status == "released":
        raise AppError("STATE_CONFLICT", "Credit hold already released", 409)
    if hold.status != "held":
        raise AppError("STATE_CONFLICT", "Credit hold is not active", 409)
    if balance is None:
        raise AppError("NOT_FOUND", "Billing account not found", 404)

    actual = _credits(hold.amount if actual_credits is None else actual_credits)
    if actual < 0:
        raise AppError("VALIDATION_ERROR", "Actual credits must not be negative", 422)
    cost_note: str | None = None
    if provider_cost is not None:
        cost = _amount(provider_cost)
        if cost < 0:
            raise AppError("VALIDATION_ERROR", "Provider cost must not be negative", 422)
        cost_note = f"provider_cost={cost}"

    existing = session.scalar(
        select(CreditLedger).where(
            CreditLedger.task_id == task_uuid, CreditLedger.kind == "consume"
        )
    )
    if existing is None:
        new_balance = _credits(balance - actual)
        try:
            with session.begin_nested():
                session.execute(
                    text(
                        "UPDATE erik_billing_account SET credit_balance = :balance, "
                        "updated_at = :now WHERE tenant_id = :tid"
                    ),
                    {"balance": new_balance, "now": _now(), "tid": tenant_uuid},
                )
                session.add(
                    CreditLedger(
                        tenant_id=tenant_uuid,
                        project_id=hold.project_id,
                        episode_id=hold.episode_id,
                        shot_id=hold.shot_id,
                        task_id=task_uuid,
                        kind="consume",
                        amount=-actual,
                        balance_after=new_balance,
                        note=cost_note,
                    )
                )
                session.flush()
        except IntegrityError:
            existing = session.scalar(
                select(CreditLedger).where(
                    CreditLedger.task_id == task_uuid, CreditLedger.kind == "consume"
                )
            )
            if existing is None:
                raise
    hold.status = "settled"
    hold.closed_at = _now()
    session.flush()
    _emit_budget_alerts(
        session, tenant_uuid, _hold_scopes(hold.project_id, hold.episode_id, hold.shot_id)
    )
    return hold


def release_hold(
    session: Session, *, tenant_id: uuid.UUID, task_id: uuid.UUID
) -> CreditHold:
    """Release a held reservation back to available credits; idempotent."""
    tenant_uuid = uuid.UUID(str(tenant_id))
    task_uuid = uuid.UUID(str(task_id))
    _lock_account(session, tenant_uuid)
    hold = _latest_hold(session, tenant_uuid, task_uuid)
    if hold is None:
        raise AppError("NOT_FOUND", "Credit hold not found", 404)
    if hold.status == "released":
        return hold
    if hold.status == "settled":
        raise AppError("STATE_CONFLICT", "Credit hold already settled", 409)
    if hold.status != "held":
        raise AppError("STATE_CONFLICT", "Credit hold is not active", 409)
    hold.status = "released"
    hold.closed_at = _now()
    session.flush()
    return hold
