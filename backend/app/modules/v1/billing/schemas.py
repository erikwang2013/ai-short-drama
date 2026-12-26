# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Response schemas for the billing endpoints."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict


class BillingSummaryOut(BaseModel):
    balance: Decimal
    held: Decimal
    available: Decimal
    daily_consumed: Decimal
    daily_credit_cap: int
    active_holds: int
    ledger_entries: int


class LedgerItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: str
    amount: Decimal
    balance_after: Decimal
    note: str | None
    task_id: uuid.UUID | None
    project_id: uuid.UUID | None
    episode_id: uuid.UUID | None
    shot_id: uuid.UUID | None
    created_at: datetime


class LedgerListOut(BaseModel):
    items: list[LedgerItemOut]
    next_cursor: str | None


class EstimateOut(BaseModel):
    shot_id: uuid.UUID
    kind: str
    route_kind: str
    purpose: str
    provider_model_id: uuid.UUID
    provider_code: str
    model_key: str
    unit: str
    units: Decimal
    unit_price: Decimal
    credit_rate: Decimal
    currency: str
    estimated_credits: Decimal
    available_credits: Decimal


class CostItemOut(BaseModel):
    key: str | None
    credits: Decimal
    provider_cost: Decimal
    margin: Decimal


class ProjectCostsOut(BaseModel):
    project_id: uuid.UUID
    group_by: str
    items: list[CostItemOut]


class UsageItemOut(BaseModel):
    metric: str
    period_start: date
    used: Decimal
    limit_value: Decimal | None


class UsageOut(BaseModel):
    limits: dict[str, Any]
    usage: list[UsageItemOut]
