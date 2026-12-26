# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Request/response schemas for the moderation module."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ModerationReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["pass", "block"]
    note: str | None = Field(default=None, max_length=2000)


class ModerationRecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID | None
    target_type: str
    target_id: uuid.UUID
    direction: str
    provider: str | None
    policy_version: str | None
    status: str
    categories: list[Any]
    raw: dict[str, Any]
    reviewed_by: uuid.UUID | None
    review_note: str | None
    created_at: datetime
