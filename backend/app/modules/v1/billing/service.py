# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Tenant credit accounting primitives (available balance and direct consume)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.v1.billing.models import CreditHold, CreditLedger

__all__ = ["available_credits", "consume_direct"]

_CENT = Decimal("0.01")
_MICRO = Decimal("0.000001")


def _credits(value: Decimal | int | str) -> Decimal:
    return Decimal(str(value)).quantize(_CENT, rounding=ROUND_HALF_UP)


def _amount(value: Decimal | int | str) -> Decimal:
    return Decimal(str(value)).quantize(_MICRO, rounding=ROUND_HALF_UP)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _read_balance(session: Session, tenant_id: uuid.UUID) -> Decimal | None:
    # billing_account's ORM class lives in the tenant module; cross-module model
    # imports are forbidden by import-linter, so billing_account uses locked SQL.
    value = session.scalar(
        text("SELECT credit_balance FROM erik_billing_account WHERE tenant_id = :tid"),
        {"tid": tenant_id},
    )
    return None if value is None else _credits(value)


def _lock_balance(session: Session, tenant_id: uuid.UUID) -> Decimal:
    value = session.scalar(
        text("SELECT credit_balance FROM erik_billing_account WHERE tenant_id = :tid FOR UPDATE"),
        {"tid": tenant_id},
    )
    if value is None:
        raise AppError("INSUFFICIENT_CREDITS", "Insufficient credits", 402)
    return _credits(value)


def _held_total(session: Session, tenant_id: uuid.UUID) -> Decimal:
    total = session.scalar(
        select(func.coalesce(func.sum(CreditHold.amount), 0)).where(
            CreditHold.tenant_id == tenant_id,
            CreditHold.status == "held",
        )
    )
    return _credits(total or 0)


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
    return ledger
