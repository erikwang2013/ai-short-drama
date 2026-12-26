# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Request/response schemas for the storyboard module."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class _Request(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SceneUpdateRequest(_Request):
    title: str | None = Field(default=None, max_length=200)
    location_desc: str | None = Field(default=None, max_length=5000)
    time_of_day: str | None = Field(default=None, max_length=100)
    summary: str | None = Field(default=None, max_length=5000)
    scene_asset_id: uuid.UUID | None = None


class SceneOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    episode_id: uuid.UUID
    order_no: int
    title: str | None
    location_desc: str | None
    time_of_day: str | None
    summary: str | None
    scene_asset_id: uuid.UUID | None
    status: str
    created_at: datetime
    updated_at: datetime


class ShotFields(_Request):
    duration_sec: Decimal = Field(
        default=Decimal("3"),
        gt=0,
        le=Decimal("999.99"),
        max_digits=5,
        decimal_places=2,
        allow_inf_nan=False,
    )
    shot_size: str | None = Field(default=None, max_length=100)
    camera_angle: str | None = Field(default=None, max_length=100)
    camera_move: str | None = Field(default=None, max_length=100)
    action_desc: str | None = Field(default=None, max_length=10000)
    dialogue: str | None = Field(default=None, max_length=10000)
    emotion: str | None = Field(default=None, max_length=200)
    character_ids: list[uuid.UUID] = Field(default_factory=list)
    scene_asset_id: uuid.UUID | None = None
    prop_ids: list[uuid.UUID] = Field(default_factory=list)
    costume_ids: list[uuid.UUID] = Field(default_factory=list)
    ref_image_ids: list[uuid.UUID] = Field(default_factory=list)
    prompt: str | None = Field(default=None, max_length=20000)
    negative_prompt: str | None = Field(default=None, max_length=20000)
    continuity_anchor: dict[str, Any] = Field(default_factory=dict)
    budget_credits: Decimal | None = Field(
        default=None, ge=0, max_digits=14, decimal_places=2, allow_inf_nan=False
    )


class ShotCreateRequest(ShotFields):
    order_no: int | None = Field(default=None, ge=1)


class ShotUpdateRequest(ShotFields):
    pass


class DraftShot(_Request):
    shot_size: str | None = Field(default=None, max_length=100)
    camera_angle: str | None = Field(default=None, max_length=100)
    camera_move: str | None = Field(default=None, max_length=100)
    action_desc: str | None = Field(default=None, max_length=10000)
    dialogue: str | None = Field(default=None, max_length=10000)
    emotion: str | None = Field(default=None, max_length=200)
    duration_sec: Decimal = Field(
        gt=0, le=Decimal("999.99"), max_digits=5, decimal_places=2, allow_inf_nan=False
    )
    character_names: list[str] = Field(default_factory=list, max_length=100)


class StoryboardDraft(_Request):
    shots: list[DraftShot] = Field(min_length=1, max_length=200)


class StoryboardGenerateRequest(_Request):
    replace: bool = False


class StoryboardGenerateOut(BaseModel):
    task_id: uuid.UUID | None = None
    skipped: bool = False


class SceneStoryboardTaskOut(BaseModel):
    scene_id: uuid.UUID
    task_id: uuid.UUID


class EpisodeStoryboardGenerateOut(BaseModel):
    tasks: list[SceneStoryboardTaskOut]
    skipped: list[uuid.UUID]


class ShotOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    scene_id: uuid.UUID
    episode_id: uuid.UUID
    project_id: uuid.UUID
    order_no: int
    duration_sec: Decimal
    shot_size: str | None
    camera_angle: str | None
    camera_move: str | None
    action_desc: str | None
    dialogue: str | None
    emotion: str | None
    character_ids: list[uuid.UUID]
    scene_asset_id: uuid.UUID | None
    prop_ids: list[uuid.UUID]
    costume_ids: list[uuid.UUID]
    ref_image_ids: list[uuid.UUID]
    prompt: str | None
    negative_prompt: str | None
    prev_shot_id: uuid.UUID | None
    next_shot_id: uuid.UUID | None
    continuity_anchor: dict[str, Any]
    budget_credits: Decimal | None
    status: str
    last_error: str | None
    failed_stage: str | None
    current_version_id: uuid.UUID | None
    rev: int
    locked: bool
    created_at: datetime
    updated_at: datetime


class ReorderRequest(_Request):
    shot_ids: list[uuid.UUID]


class BatchUpdateItem(_Request):
    shot_id: uuid.UUID
    rev: int = Field(ge=1)
    fields: ShotUpdateRequest


class BatchUpdateRequest(_Request):
    items: list[BatchUpdateItem] = Field(min_length=1)


class DialogueItem(_Request):
    order_no: int | None = Field(default=None, ge=1)
    character_id: uuid.UUID | None = None
    voice_id: str | None = Field(default=None, max_length=200)
    text: str = Field(min_length=1, max_length=10000)
    emotion: str | None = Field(default=None, max_length=200)

    @field_validator("text")
    @classmethod
    def _text_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("text must not be blank")
        return value


class DialoguesReplaceRequest(_Request):
    items: list[DialogueItem]


class DialogueOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    shot_id: uuid.UUID
    order_no: int
    character_id: uuid.UUID | None
    voice_id: str | None
    text: str
    emotion: str | None
    created_at: datetime
