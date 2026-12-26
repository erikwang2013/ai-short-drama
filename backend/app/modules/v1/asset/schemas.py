# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Request/response schemas for uploads."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

UploadPurpose = Literal["asset_ref", "license_doc", "cover", "other", "video"]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class UploadPresignRequest(_Model):
    filename: str = Field(min_length=1, max_length=255)
    content_type: str = Field(min_length=1, max_length=100)
    size: int = Field(gt=0)
    purpose: UploadPurpose


class UploadPresignOut(BaseModel):
    upload_id: uuid.UUID
    upload_url: str
    fields: dict[str, str]
    method: str = "POST"
    headers: dict[str, str] = Field(default_factory=dict)
    storage_key: str
    expires_at: datetime


class UploadCompleteOut(BaseModel):
    status: str


class UploadOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: str
    reject_reason: str | None
    storage_key: str
    purpose: str
