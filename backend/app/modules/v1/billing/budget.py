# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Scope budget checks, remaining-budget helper and threshold alerts."""

from __future__ import annotations

import uuid
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.notify import notify_tenant_owners

__all__ = ["budget_remaining"]

_ALERT_KIND = "budget_threshold"
_SCOPE_TABLES = {"project": "erik_project", "episode": "erik_episode", "shot": "erik_shot"}


def _credits(value: Decimal | int | str) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


# --------------------------------------------------------------------------
# Scope budgets and alerts
# --------------------------------------------------------------------------


def _scope_budget(
    session: Session, tenant_id: uuid.UUID, scope: str, scope_id: uuid.UUID
) -> Decimal | None:
    table = _SCOPE_TABLES[scope]
    row = session.execute(
        text(
            f"SELECT budget_credits FROM {table} "
            "WHERE id = :sid AND tenant_id = :tid AND deleted_at IS NULL"
        ),
        {"sid": scope_id, "tid": tenant_id},
    ).first()
    if row is None:
        raise AppError("NOT_FOUND", f"{scope.capitalize()} not found", 404)
    return None if row[0] is None else _credits(row[0])


def _scope_used(session: Session, tenant_id: uuid.UUID, scope: str, scope_id: uuid.UUID) -> Decimal:
    column = f"{scope}_id"
    spent = session.scalar(
        text(
            f"SELECT coalesce(sum(-amount), 0) FROM erik_credit_ledger "
            f"WHERE tenant_id = :tid AND kind = 'consume' AND {column} = :sid"
        ),
        {"tid": tenant_id, "sid": scope_id},
    )
    held = session.scalar(
        text(
            f"SELECT coalesce(sum(amount), 0) FROM erik_credit_hold "
            f"WHERE tenant_id = :tid AND status = 'held' AND {column} = :sid"
        ),
        {"tid": tenant_id, "sid": scope_id},
    )
    return _credits(_credits(spent or 0) + _credits(held or 0))


def budget_remaining(
    session: Session, tenant_id: uuid.UUID, *, scope: str, scope_id: uuid.UUID
) -> Decimal | None:
    """Remaining budget (budget - consumed - held); None when unlimited."""
    if scope not in _SCOPE_TABLES:
        raise AppError("VALIDATION_ERROR", "scope must be project, episode or shot", 422)
    tenant_uuid = uuid.UUID(str(tenant_id))
    target = uuid.UUID(str(scope_id))
    budget = _scope_budget(session, tenant_uuid, scope, target)
    if budget is None:
        return None
    return _credits(budget - _scope_used(session, tenant_uuid, scope, target))


def _emit_budget_alerts(
    session: Session, tenant_id: uuid.UUID, scopes: list[tuple[str, uuid.UUID]]
) -> None:
    # Callers hold the account row lock, so the dedupe check is race-free per tenant.
    for scope, scope_id in scopes:
        try:
            budget = _scope_budget(session, tenant_id, scope, scope_id)
        except AppError:
            continue  # deleted scope must not block settling an in-flight hold
        if budget is None:
            continue
        used = _scope_used(session, tenant_id, scope, scope_id)
        thresholds: list[int] = []
        if budget > 0:
            if used * 5 >= budget * 4:
                thresholds.append(80)
            if used >= budget:
                thresholds.append(100)
        elif used > 0:
            thresholds.append(100)
        for threshold in thresholds:
            already = session.scalar(
                text(
                    "SELECT 1 FROM erik_notification WHERE tenant_id = :tid "
                    "AND kind = :kind AND payload->>'scope' = :scope "
                    "AND payload->>'scope_id' = :sid AND payload->>'threshold' = :thr LIMIT 1"
                ),
                {
                    "tid": tenant_id,
                    "kind": _ALERT_KIND,
                    "scope": scope,
                    "sid": str(scope_id),
                    "thr": str(threshold),
                },
            )
            if already is not None:
                continue
            notify_tenant_owners(
                session,
                tenant_id=tenant_id,
                kind=_ALERT_KIND,
                payload={
                    "scope": scope,
                    "scope_id": str(scope_id),
                    "threshold": threshold,
                    "budget_credits": str(budget),
                    "used_credits": str(used),
                },
            )


def _hold_scopes(
    project_id: uuid.UUID | None, episode_id: uuid.UUID | None, shot_id: uuid.UUID | None
) -> list[tuple[str, uuid.UUID]]:
    scopes: list[tuple[str, uuid.UUID]] = []
    if project_id is not None:
        scopes.append(("project", project_id))
    if episode_id is not None:
        scopes.append(("episode", episode_id))
    if shot_id is not None:
        scopes.append(("shot", shot_id))
    return scopes


