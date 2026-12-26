# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Request/response schemas for the project module."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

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


class EpisodeCreateRequest(_Request):
    order_no: int | None = Field(default=None, ge=1)
    title: str | None = Field(default=None, max_length=200)
    summary: str | None = Field(default=None, max_length=5000)
    budget_credits: Decimal | None = Field(
        default=None, ge=0, max_digits=14, decimal_places=2, allow_inf_nan=False
    )


class EpisodeUpdateRequest(_Request):
    title: str | None = Field(default=None, max_length=200)
    summary: str | None = Field(default=None, max_length=5000)
    budget_credits: Decimal | None = Field(
        default=None, ge=0, max_digits=14, decimal_places=2, allow_inf_nan=False
    )


class EpisodeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    order_no: int
    title: str | None
    summary: str | None
    script_status: str
    status: str
    budget_credits: Decimal | None
    created_at: datetime
    updated_at: datetime


class EpisodeScriptImportRequest(_Request):
    text: str


class EpisodeScriptOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    script_raw: str | None
    structured_script: dict[str, Any] | None
    script_status: str


class PreflightRequest(_Request):
    action: Literal["generate", "render"]


class TrashItemOut(BaseModel):
    type: Literal["project", "episode", "scene", "shot"]
    id: uuid.UUID
    name: str | None = None
    project_id: uuid.UUID | None = None
    episode_id: uuid.UUID | None = None
    scene_id: uuid.UUID | None = None
    title: str | None = None
    order_no: int | None = None
    deleted_at: datetime
