# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Pydantic schemas for platform feature switches."""

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StrictBool, StringConstraints

SwitchReason = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=200)
]


class SwitchOut(BaseModel):
    key: str
    name: str
    name_en: str
    category: str
    description: str
    default_enabled: bool
    enabled: bool
    reason: str | None
    updated_by: uuid.UUID | None
    updated_at: datetime | None


class SwitchUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: StrictBool
    reason: SwitchReason | None = None


class TenantSwitchesOut(BaseModel):
    switches: dict[str, bool]
