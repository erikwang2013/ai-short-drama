# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Billing endpoints: summary, ledger, price estimate, project costs, usage."""

from __future__ import annotations

import uuid
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select, text

from app.core.errors import AppError
from app.core.permissions import TenantContext, get_tenant_id, require_permission
from app.modules.v1.billing import schemas

router = APIRouter(tags=["billing"])

_CENT = Decimal("0.01")
_MICRO = Decimal("0.000001")
# purpose chosen per estimate kind; must match configured model_route.purpose rows.
_ESTIMATE_ROUTES: dict[str, tuple[str, str]] = {
    "keyframe": ("keyframe", "keyframe"),
    "video": ("video", "main_shot"),
    "tts": ("tts", "voice"),
    "llm": ("llm", "script_structure"),
}


@router.get("/billing/summary", response_model=schemas.BillingSummaryOut)
def get_billing_summary(tenant_id: uuid.UUID = Depends(get_tenant_id)) -> schemas.BillingSummaryOut:
    from app.core.db import with_tenant
    from app.core.entitlements import resolve_entitlements
    from app.modules.v1.billing import service
    from app.modules.v1.billing.models import CreditHold, CreditLedger

    with with_tenant(tenant_id) as session:
        balance = service._read_balance(session, tenant_id) or Decimal("0.00")
        held = service._held_total(session, tenant_id)
        available = service.available_credits(session, tenant_id)
        daily_consumed = service._daily_consumed(session, tenant_id)
        cap = resolve_entitlements(session, tenant_id).limits.daily_credit_cap
        active_holds = session.scalar(
            select(func.count())
            .select_from(CreditHold)
            .where(CreditHold.tenant_id == tenant_id, CreditHold.status == "held")
        )
        ledger_entries = session.scalar(
            select(func.count())
            .select_from(CreditLedger)
            .where(CreditLedger.tenant_id == tenant_id)
        )
        return schemas.BillingSummaryOut(
            balance=balance,
            held=held,
            available=available,
            daily_consumed=daily_consumed,
            daily_credit_cap=cap,
            active_holds=int(active_holds or 0),
            ledger_entries=int(ledger_entries or 0),
        )


@router.get("/billing/ledger", response_model=schemas.LedgerListOut)
def list_billing_ledger(
    cursor: str | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    tenant_id: uuid.UUID = Depends(get_tenant_id),
) -> schemas.LedgerListOut:
    from app.core.db import with_tenant
    from app.modules.v1.billing.models import CreditLedger

    after_id: int | None = None
    if cursor is not None:
        try:
            after_id = int(cursor)
        except ValueError as exc:
            raise AppError("INVALID_CURSOR", "Invalid cursor", 400) from exc
        if after_id < 0:
            raise AppError("INVALID_CURSOR", "Invalid cursor", 400)
    with with_tenant(tenant_id) as session:
        stmt = select(CreditLedger).where(CreditLedger.tenant_id == tenant_id)
        if after_id is not None:
            stmt = stmt.where(CreditLedger.id < after_id)
        rows = list(session.scalars(stmt.order_by(CreditLedger.id.desc()).limit(limit + 1)).all())
        has_more = len(rows) > limit
        items = rows[:limit]
        return schemas.LedgerListOut(
            items=[schemas.LedgerItemOut.model_validate(item) for item in items],
            next_cursor=str(items[-1].id) if has_more and items else None,
        )


@router.get("/pricing/estimate", response_model=schemas.EstimateOut)
def estimate_price(
    shot_id: uuid.UUID,
    kind: Literal["keyframe", "video", "tts", "llm"],
    tenant_id: uuid.UUID = Depends(get_tenant_id),
) -> schemas.EstimateOut:
    from app.core.db import with_tenant
    from app.modules.v1.billing import service
    from app.modules.v1.generation.route_resolver import resolve_candidates

    route_kind, purpose = _ESTIMATE_ROUTES[kind]
    with with_tenant(tenant_id) as session:
        row = session.execute(
            text(
                "SELECT duration_sec FROM erik_shot "
                "WHERE id = :sid AND tenant_id = :tid AND deleted_at IS NULL"
            ),
            {"sid": shot_id, "tid": tenant_id},
        ).first()
        if row is None:
            raise AppError("NOT_FOUND", "Shot not found", 404)
        candidate = resolve_candidates(session, tenant_id, route_kind, purpose)[0]
        params = dict(candidate.params or {})
        if kind == "video" and row[0] is not None:
            for key in ("duration_s", "duration"):
                params.pop(key, None)
            params["duration_sec"] = float(row[0])
        units = service.estimate_units(candidate.unit, params)
        credits = service.estimate_credits(
            candidate.unit_price, candidate.credit_rate, candidate.unit, params=params
        )
        available = service.available_credits(session, tenant_id)
        return schemas.EstimateOut(
            shot_id=shot_id,
            kind=kind,
            route_kind=route_kind,
            purpose=purpose,
            provider_model_id=candidate.provider_model_id,
            provider_code=candidate.provider_code,
            model_key=candidate.model_key,
            unit=candidate.unit,
            units=units,
            unit_price=candidate.unit_price,
            credit_rate=candidate.credit_rate,
            currency=candidate.currency,
            estimated_credits=credits,
            available_credits=available,
        )


def _day_expr(column: str) -> str:
    return f"to_char({column} AT TIME ZONE 'UTC', 'YYYY-MM-DD')"


@router.get("/projects/{id}/costs", response_model=schemas.ProjectCostsOut)
def get_project_costs(
    id: uuid.UUID,
    group_by: Literal["episode", "shot", "day"] = Query(default="episode"),
    ctx: TenantContext = Depends(require_permission("project:manage", project_param="id")),
) -> schemas.ProjectCostsOut:
    from app.core.db import with_tenant

    with with_tenant(ctx.tenant_id) as session:
        exists = session.scalar(
            text(
                "SELECT 1 FROM erik_project "
                "WHERE id = :pid AND tenant_id = :tid AND deleted_at IS NULL"
            ),
            {"pid": id, "tid": ctx.tenant_id},
        )
        if exists is None:
            raise AppError("NOT_FOUND", "Project not found", 404)
        if group_by == "episode":
            ledger_key, attempt_key = "l.episode_id::text", "t.episode_id::text"
        elif group_by == "shot":
            ledger_key, attempt_key = "l.shot_id::text", "t.shot_id::text"
        else:
            ledger_key, attempt_key = _day_expr("l.created_at"), _day_expr("a.created_at")
        credit_rows = session.execute(
            text(
                f"SELECT {ledger_key} AS k, coalesce(sum(-l.amount), 0) AS v "
                "FROM erik_credit_ledger l WHERE l.tenant_id = :tid "
                "AND l.project_id = :pid AND l.kind = 'consume' GROUP BY 1"
            ),
            {"tid": ctx.tenant_id, "pid": id},
        ).mappings().all()
        cost_rows = session.execute(
            text(
                f"SELECT {attempt_key} AS k, coalesce(sum(a.cost_amount), 0) AS v "
                "FROM erik_generation_attempt a JOIN erik_generation_task t "
                "ON t.id = a.task_id AND t.tenant_id = a.tenant_id "
                "WHERE a.tenant_id = :tid AND t.project_id = :pid GROUP BY 1"
            ),
            {"tid": ctx.tenant_id, "pid": id},
        ).mappings().all()
        merged: dict[str | None, list[Decimal]] = {}
        for row in credit_rows:
            entry = merged.setdefault(row["k"], [Decimal("0"), Decimal("0")])
            entry[0] = Decimal(str(row["v"])).quantize(_CENT, rounding=ROUND_HALF_UP)
        for row in cost_rows:
            entry = merged.setdefault(row["k"], [Decimal("0"), Decimal("0")])
            entry[1] = Decimal(str(row["v"])).quantize(_MICRO, rounding=ROUND_HALF_UP)
        items = [
            schemas.CostItemOut(
                key=key,
                credits=values[0],
                provider_cost=values[1],
                # margin = billed credits minus provider cost (no currency conversion).
                margin=(values[0] - values[1]).quantize(_MICRO, rounding=ROUND_HALF_UP),
            )
            for key, values in sorted(merged.items(), key=lambda kv: (kv[0] is None, kv[0] or ""))
        ]
        return schemas.ProjectCostsOut(project_id=id, group_by=group_by, items=items)


@router.get("/usage", response_model=schemas.UsageOut)
def get_usage(tenant_id: uuid.UUID = Depends(get_tenant_id)) -> schemas.UsageOut:
    from app.core.db import with_tenant
    from app.core.entitlements import resolve_entitlements

    with with_tenant(tenant_id) as session:
        limits = resolve_entitlements(session, tenant_id).limits.model_dump()
        rows = session.execute(
            text(
                "SELECT metric, period_start, used, limit_value FROM erik_quota_usage "
                "WHERE tenant_id = :tid ORDER BY metric, period_start DESC"
            ),
            {"tid": tenant_id},
        ).mappings().all()
        return schemas.UsageOut(
            limits=limits,
            usage=[
                schemas.UsageItemOut(
                    metric=row["metric"],
                    period_start=row["period_start"],
                    used=row["used"],
                    limit_value=row["limit_value"],
                )
                for row in rows
            ],
        )
