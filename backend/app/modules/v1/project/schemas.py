"""Request/response schemas for the project module."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ProjectStatus = Literal["active", "archived"]
ProjectRole = Literal["manager", "editor", "reviewer", "viewer"]


class _Request(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProjectCreateRequest(_Request):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    cover_url: str | None = Field(default=None, max_length=2048)
    default_style_id: uuid.UUID | None = None
    budget_credits: Decimal | None = Field(
        default=None, ge=0, max_digits=14, decimal_places=2, allow_inf_nan=False
    )

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("name must not be blank")
        return value


class ProjectUpdateRequest(_Request):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    cover_url: str | None = Field(default=None, max_length=2048)
    default_style_id: uuid.UUID | None = None
    budget_credits: Decimal | None = Field(
        default=None, ge=0, max_digits=14, decimal_places=2, allow_inf_nan=False
    )

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str | None) -> str:
        if value is None:
            raise ValueError("name must not be null")
        value = value.strip()
        if not value:
            raise ValueError("name must not be blank")
        return value


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    name: str
    description: str | None
    cover_url: str | None
    default_style_id: uuid.UUID | None
    budget_credits: Decimal | None
    status: str
    created_by: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class ProjectListOut(BaseModel):
    items: list[ProjectOut]
    next_cursor: str | None


class ProjectMemberAddRequest(_Request):
    user_id: uuid.UUID
    role: ProjectRole


class ProjectMemberRoleUpdateRequest(_Request):
    role: ProjectRole


class ProjectMemberOut(BaseModel):
    user_id: uuid.UUID
    email: str
    display_name: str
    role: str
    created_at: datetime


class TrashItemOut(BaseModel):
    type: Literal["project"]
    id: uuid.UUID
    name: str
    deleted_at: datetime
