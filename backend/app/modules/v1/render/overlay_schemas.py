# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Request/response schemas for text overlays and ASR caption jobs."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Anchor = Literal[
    "top_left",
    "top_center",
    "top_right",
    "center_left",
    "center",
    "center_right",
    "bottom_left",
    "bottom_center",
    "bottom_right",
]
HEX_COLOR_PATTERN = r"^#[0-9A-Fa-f]{6}$"


def _strip_text(value: Any) -> Any:
    return value.strip() if isinstance(value, str) else value


def _strip_language(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    return value


class _OverlayFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator("text", mode="before", check_fields=False)
    @classmethod
    def _clean_text(cls, value: Any) -> Any:
        return _strip_text(value)

    @field_validator("font_color", "background_color", mode="after", check_fields=False)
    @classmethod
    def _upper_color(cls, value: str | None) -> str | None:
        return value.upper() if isinstance(value, str) else value


class TextOverlayCreate(_OverlayFields):
    text: str = Field(min_length=1, max_length=2000)
    start_ms: int = Field(ge=0)
    end_ms: int = Field(ge=0)
    x: float = Field(default=0.5, ge=0, le=1)
    y: float = Field(default=0.88, ge=0, le=1)
    anchor: Anchor = "bottom_center"
    font_size: int = Field(default=48, ge=8, le=400)
    font_color: str = Field(default="#FFFFFF", pattern=HEX_COLOR_PATTERN)
    background_color: str = Field(default="#000000", pattern=HEX_COLOR_PATTERN)
    background_opacity: float = Field(default=0.55, ge=0, le=1)
    language: str | None = Field(default=None, max_length=16)

    @field_validator("language", mode="before")
    @classmethod
    def _clean_language(cls, value: Any) -> Any:
        return _strip_language(value)

    @model_validator(mode="after")
    def _check_timing(self) -> TextOverlayCreate:
        if self.end_ms <= self.start_ms:
            raise ValueError("end_ms must be greater than start_ms")
        return self


class TextOverlayUpdate(_OverlayFields):
    text: str | None = Field(default=None, min_length=1, max_length=2000)
    start_ms: int | None = Field(default=None, ge=0)
    end_ms: int | None = Field(default=None, ge=0)
    x: float | None = Field(default=None, ge=0, le=1)
    y: float | None = Field(default=None, ge=0, le=1)
    anchor: Anchor | None = None
    font_size: int | None = Field(default=None, ge=8, le=400)
    font_color: str | None = Field(default=None, pattern=HEX_COLOR_PATTERN)
    background_color: str | None = Field(default=None, pattern=HEX_COLOR_PATTERN)
    background_opacity: float | None = Field(default=None, ge=0, le=1)

    @model_validator(mode="after")
    def _check_patch(self) -> TextOverlayUpdate:
        if not self.model_fields_set:
            raise ValueError("at least one field must be provided")
        for name in self.model_fields_set:
            if getattr(self, name) is None:
                raise ValueError(f"{name} must not be null")
        if (
            self.start_ms is not None
            and self.end_ms is not None
            and self.end_ms <= self.start_ms
        ):
            raise ValueError("end_ms must be greater than start_ms")
        return self


class TextOverlayOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    episode_id: uuid.UUID
    source: str
    text: str
    start_ms: int
    end_ms: int
    x: float
    y: float
    anchor: str
    font_size: int
    font_color: str
    background_color: str
    background_opacity: float
    confidence: float | None
    language: str | None
    segment_index: int | None
    created_by: uuid.UUID | None
    created_at: datetime
    updated_at: datetime

    @field_validator("x", "y", "background_opacity", "confidence", mode="before")
    @classmethod
    def _decimal_to_float(cls, value: Any) -> Any:
        return float(value) if isinstance(value, Decimal) else value


class CaptionTranscribeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    upload_id: uuid.UUID
    language: str | None = Field(default=None, max_length=16)
    replace_existing: bool = True

    @field_validator("language", mode="before")
    @classmethod
    def _clean_language(cls, value: Any) -> Any:
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                raise ValueError("language must be 1-16 characters")
            return stripped
        return value


class CaptionAcceptedOut(BaseModel):
    task_id: uuid.UUID
    status: str


class CaptionJobOut(BaseModel):
    id: uuid.UUID
    status: str
    error_code: str | None
    error: str | None
    language: str | None
    overlay_count: int | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
