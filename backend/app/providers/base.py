# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Provider adapter protocol, request/result types and runtime context."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Literal, Protocol, runtime_checkable

if TYPE_CHECKING:
    from app.providers.http import SafeHttpClient


@dataclass(slots=True)
class TextReq:
    prompt: str
    params: dict[str, Any] = field(default_factory=dict)
    system: str | None = None


@dataclass(slots=True)
class ImageReq:
    prompt: str
    negative_prompt: str = ""
    ref_images: list[bytes] = field(default_factory=list)
    params: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class VideoReq:
    prompt: str
    keyframe: bytes
    ref_images: list[bytes]
    duration_s: float
    params: dict[str, Any]


@dataclass(slots=True)
class TtsReq:
    text: str
    voice: str = ""
    params: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class AsrReq:
    audio: bytes
    filename: str = "audio.wav"
    language: str | None = None
    prompt: str | None = None
    duration_s: float = 0.0
    params: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class ProviderResult:
    content: bytes | str
    raw: dict[str, Any] = field(default_factory=dict)
    duration_ms: int = 0
    cost_amount: Decimal = Decimal("0")
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class SubmitResult:
    provider_job_id: str


@dataclass(slots=True)
class PollResult:
    status: Literal["pending", "succeeded", "failed"]
    error_code: str | None = None
    error: str | None = None


@dataclass(slots=True)
class ModerationResult:
    passed: bool
    categories: list[dict[str, Any]] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)


class ProviderError(Exception):
    def __init__(
        self,
        code: Literal["transient", "content", "invalid"],
        message: str,
        retryable: bool | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = (code == "transient") if retryable is None else retryable


@dataclass(slots=True)
class ProviderRuntime:
    provider_code: str
    adapter: str
    base_url: str | None
    config: dict[str, Any]
    model_key: str
    secret: str | None
    http: SafeHttpClient


@runtime_checkable
class ProviderAdapter(Protocol):
    supported_kinds: set[str]

    def __init__(self, runtime: ProviderRuntime) -> None: ...

    def generate_text(self, req: TextReq) -> ProviderResult: ...

    def generate_image(self, req: ImageReq) -> ProviderResult: ...

    def generate_tts(self, req: TtsReq) -> ProviderResult: ...

    def transcribe(self, req: AsrReq) -> ProviderResult: ...

    def submit_video(self, req: VideoReq) -> SubmitResult: ...

    def poll(self, job_id: str) -> PollResult: ...

    def fetch(self, job_id: str) -> ProviderResult: ...

    def cancel(self, job_id: str) -> None: ...

    def moderate(self, kind: str, content: bytes | str) -> ModerationResult: ...
