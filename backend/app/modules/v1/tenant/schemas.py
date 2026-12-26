# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Request/response schemas for the tenant module."""

import re
import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.core.entitlements import FlowSettings, PlanFeatures, PlanLimits, TenantSettings

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

MemberRole = Literal["owner", "admin", "producer", "editor", "reviewer", "viewer"]
InviteRole = Literal["admin", "producer", "editor", "reviewer", "viewer"]
TenantType = Literal["team", "enterprise"]


def _clean_name(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("name must not be blank")
    return value


class TenantCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    type: TenantType = "team"

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str) -> str:
        return _clean_name(value)


class TenantUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    settings: dict[str, Any] | None = None

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str | None) -> str | None:
        return None if value is None else _clean_name(value)


class TenantOut(BaseModel):
    id: uuid.UUID
    name: str
    type: str
    plan_code: str
    status: str
    features: PlanFeatures
    limits: PlanLimits
    settings: TenantSettings
    flow: FlowSettings
    created_at: datetime


class MemberOut(BaseModel):
    user_id: uuid.UUID
    email: str
    display_name: str
    role: str
    joined_at: datetime


class MemberInviteRequest(BaseModel):
    email: str = Field(max_length=254)
    role: InviteRole

    @field_validator("email")
    @classmethod
    def _validate_email(cls, value: str) -> str:
        email = value.strip().lower()
        if not _EMAIL_RE.match(email):
            raise ValueError("Invalid email address")
        return email


class MemberInviteOut(BaseModel):
    id: uuid.UUID
    email: str
    role: str
    expires_at: datetime


class MemberRoleUpdateRequest(BaseModel):
    role: MemberRole


class InviteAcceptOut(BaseModel):
    tenant_id: uuid.UUID
    role: str


class PlanOut(BaseModel):
    code: str
    name: str
    tenant_type: str
    price_monthly_cents: int
    monthly_credits: int
    features: PlanFeatures
    limits: PlanLimits
