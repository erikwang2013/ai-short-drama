# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Request/response schemas for script structuring."""

import uuid

from pydantic import BaseModel, ConfigDict, Field


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class StructuredDialogue(_Model):
    character: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=5000)


class StructuredScene(_Model):
    title: str = Field(min_length=1, max_length=200)
    location: str = Field(min_length=1, max_length=200)
    time_of_day: str = Field(min_length=1, max_length=100)
    summary: str = Field(min_length=1, max_length=5000)
    characters: list[str] = Field(default_factory=list, max_length=100)
    actions: list[str] = Field(default_factory=list, max_length=200)
    dialogues: list[StructuredDialogue] = Field(default_factory=list, max_length=200)


class StructuredScript(_Model):
    scenes: list[StructuredScene] = Field(min_length=1, max_length=500)


class StructureAcceptedOut(BaseModel):
    task_id: uuid.UUID


class StructuredScriptOut(BaseModel):
    structured_script: StructuredScript
    script_status: str
