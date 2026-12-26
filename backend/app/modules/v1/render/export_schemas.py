# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Request/response schemas for video export endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.v1.render import presets

Resolution = Literal["1080p", "2k", "4k", "5k", "8k"]
AspectRatio = Literal["9:16", "16:9", "1:1", "4:5", "4:3", "21:9", "16:10"]
FitMode = Literal["cover", "contain"]
Region = Literal["domestic", "international"]
PlatformCategory = Literal["short_video", "long_video", "social"]


class ExportCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_upload_id: uuid.UUID
    platform: str | None = None
    resolution: Resolution | None = None
    aspect_ratio: AspectRatio | None = None
    fps: int | None = Field(default=None, ge=1, le=120)
    start_frame: int | None = Field(default=None, ge=0)
    end_frame: int | None = Field(default=None, ge=1)
    fit: FitMode | None = None
    video_bitrate_kbps: int | None = Field(default=None, ge=100, le=200000)
    burn_overlays: bool = True
    include_ai_label: bool = True
    ai_label_text: str = presets.DEFAULT_AI_LABEL_TEXT

    @field_validator("platform")
    @classmethod
    def _validate_platform(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if presets.get_platform(value) is None:
            raise ValueError("unsupported platform")
        return value

    @field_validator("resolution", mode="before")
    @classmethod
    def _normalize_resolution(cls, value: object) -> object:
        if value is None:
            return None
        if isinstance(value, str):
            try:
                return presets.normalize_resolution(value)
            except ValueError as exc:
                raise ValueError("unsupported resolution") from exc
        return value

    @field_validator("ai_label_text")
    @classmethod
    def _validate_ai_label_text(cls, value: str) -> str:
        value = value.strip()
        if not 1 <= len(value) <= presets.MAX_AI_LABEL_LENGTH:
            raise ValueError(
                f"ai_label_text must be 1..{presets.MAX_AI_LABEL_LENGTH} characters"
            )
        return value

    @model_validator(mode="after")
    def _normalize_frame_range(self) -> ExportCreate:
        if (
            self.start_frame is not None
            and self.end_frame is not None
            and self.end_frame <= self.start_frame
        ):
            raise ValueError("end_frame must be greater than start_frame")
        if self.end_frame is not None and self.start_frame is None:
            self.start_frame = 0
        return self


class RenderJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    episode_id: uuid.UUID
    status: str
    params: dict[str, Any]
    output_url: str | None = Field(
        default=None,
        description="Storage key of the rendered MP4 (not a signed URL).",
    )
    error: str | None
    duration_ms: int | None
    render_meta: dict[str, Any]
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class PlatformRecommended(BaseModel):
    model_config = ConfigDict(extra="forbid")

    aspect_ratio: str
    resolution: str
    fps: int
    fit: str


class PlatformOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    name_en: str
    region: Region
    category: PlatformCategory
    recommended: PlatformRecommended
    max_recommended_duration_s: int | None
    video_bitrate_kbps: int | None
    container: str
    video_codec: str
    audio_codec: str
    common_aspect_ratios: list[str]
    notes: str


class ResolutionOption(BaseModel):
    id: str
    label: str
    short_edge: int


class AspectRatioOption(BaseModel):
    id: str
    label: str
    width_ratio: int
    height_ratio: int


class OverlayDefaultsOut(BaseModel):
    anchor: str
    x: float
    y: float
    font_size: int
    font_color: str
    background_color: str
    background_opacity: float


class FrameAdjustmentOut(BaseModel):
    fields: list[str]
    description: str


class PresetsOut(BaseModel):
    resolutions: list[ResolutionOption]
    aspect_ratios: list[AspectRatioOption]
    fps_options: list[int]
    fit_modes: list[str]
    platforms: list[PlatformOut]
    overlay_defaults: OverlayDefaultsOut
    frame_adjustment: FrameAdjustmentOut
