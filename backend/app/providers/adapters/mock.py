# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Deterministic mock provider adapters for local development and tests."""

from __future__ import annotations

import base64
import io
import json
import uuid
import wave
from decimal import Decimal
from typing import Any

from app.providers.base import (
    AsrReq,
    ImageReq,
    ModerationResult,
    PollResult,
    ProviderError,
    ProviderResult,
    ProviderRuntime,
    SubmitResult,
    TextReq,
    TtsReq,
    VideoReq,
)

_PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAAC0lEQVR4nGNgAAIAAAUAAXpeqz8AAAAASUVORK5CYII="
)
# Same bytes as tests/fixtures/mock.mp4 (16x16 single-frame H.264, ~1.5 KB).
_MP4_MOCK = base64.b64decode(
    "AAAAIGZ0eXBpc29tAAACAGlzb21pc28yYXZjMW1wNDEAAAMPbW9vdgAAAGxtdmhkAAAAAAAAAAAAAAAAAAAD"
    "6AAAAH0AAQAAAQAAAAAAAAAAAAAAAAEAAAAAAAAAAAAAAAAAAAABAAAAAAAAAAAAAAAAAABAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAgAAAjl0cmFrAAAAXHRraGQAAAADAAAAAAAAAAAAAAABAAAAAAAAAH0A"
    "AAAAAAAAAAAAAAAAAAAAAAEAAAAAAAAAAAAAAAAAAAABAAAAAAAAAAAAAAAAAABAAAAAABAAAAAQAAAAAAAk"
    "ZWR0cwAAABxlbHN0AAAAAAAAAAEAAAB9AAAAAAABAAAAAAGxbWRpYQAAACBtZGhkAAAAAAAAAAAAAAAAAABA"
    "AAAACABVxAAAAAAALWhkbHIAAAAAAAAAAHZpZGUAAAAAAAAAAAAAAABWaWRlb0hhbmRsZXIAAAABXG1pbmYA"
    "AAAUdm1oZAAAAAEAAAAAAAAAAAAAACRkaW5mAAAAHGRyZWYAAAAAAAAAAQAAAAx1cmwgAAAAAQAAARxzdGJs"
    "AAAAuHN0c2QAAAAAAAAAAQAAAKhhdmMxAAAAAAAAAAEAAAAAAAAAAAAAAAAAAAAAABAAEABIAAAASAAAAAAA"
    "AAABFUxhdmM2MC4zMS4xMDIgbGlieDI2NAAAAAAAAAAAAAAAGP//AAAALmF2Y0MBQsAK/+EAFmdCwArZHsBE"
    "AAADAAQAAAMAQDxImSABAAVoy4PLIAAAABBwYXNwAAAAAQAAAAEAAAAUYnRydAAAAAAAAKCAAACggAAAABhz"
    "dHRzAAAAAAAAAAEAAAABAAAIAAAAABxzdHNjAAAAAAAAAAEAAAABAAAAAQAAAAEAAAAUc3RzegAAAAAAAAKC"
    "AAAAAQAAABRzdGNvAAAAAAAAAAEAAAM/AAAAYnVkdGEAAABabWV0YQAAAAAAAAAhaGRscgAAAAAAAAAAbWRp"
    "cmFwcGwAAAAAAAAAAAAAAAAtaWxzdAAAACWpdG9vAAAAHWRhdGEAAAABAAAAAExhdmY2MC4xNi4xMDAAAAAI"
    "ZnJlZQAAAoptZGF0AAACcAYF//9s3EXpvebZSLeWLNgg2SPu73gyNjQgLSBjb3JlIDE2MCByMzAxMSBjZGU5"
    "YTkzIC0gSC4yNjQvTVBFRy00IEFWQyBjb2RlYyAtIENvcHlsZWZ0IDIwMDMtMjAyMCAtIGh0dHA6Ly93d3cu"
    "dmlkZW9sYW4ub3JnL3gyNjQuaHRtbCAtIG9wdGlvbnM6IGNhYmFjPTAgcmVmPTMgZGVibG9jaz0xOjA6MCBh"
    "bmFseXNlPTB4MToweDExMSBtZT1oZXggc3VibWU9NyBwc3k9MSBwc3lfcmQ9MS4wMDowLjAwIG1peGVkX3Jl"
    "Zj0xIG1lX3JhbmdlPTE2IGNocm9tYV9tZT0xIHRyZWxsaXM9MSA4eDhkY3Q9MCBjcW09MCBkZWFkem9uZT0y"
    "MSwxMSBmYXN0X3Bza2lwPTEgY2hyb21hX3FwX29mZnNldD0tMiB0aHJlYWRzPTEgbG9va2FoZWFkX3RocmVh"
    "ZHM9MSBzbGljZWRfdGhyZWFkcz0wIG5yPTAgZGVjaW1hdGU9MSBpbnRlcmxhY2VkPTAgYmx1cmF5X2NvbXBh"
    "dD0wIGNvbnN0cmFpbmVkX2ludHJhPTAgYmZyYW1lcz0wIHdlaWdodHA9MCBrZXlpbnQ9MjUwIGtleWludF9t"
    "aW49OCBzY2VuZWN1dD00MCBpbnRyYV9yZWZyZXNoPTAgcmNfbG9va2FoZWFkPTQwIHJjPWNyZiBtYnRyZWU9"
    "MSBjcmY9MjMuMCBxY29tcD0wLjYwIHFwbWluPTAgcXBtYXg9NjkgcXBzdGVwPTQgaXBfcmF0aW89MS40MCBh"
    "cT0xOjEuMDAAgAAAAApliIQO8mKAAL7+"
)


def _make_wav() -> bytes:
    buf = io.BytesIO()
    writer = wave.open(buf, "wb")
    try:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(8000)
        writer.writeframes(b"\x00\x00" * 80)
    finally:
        writer.close()
    return buf.getvalue()


class _MockAdapter:
    is_mock: bool = True
    supported_kinds: set[str] = set()

    def __init__(self, runtime: ProviderRuntime) -> None:
        self.runtime = runtime

    def _unsupported(self, method: str) -> ProviderError:
        return ProviderError(
            "invalid", f"{type(self).__name__} does not support {method}", retryable=False
        )

    def _result(self, content: bytes | str, raw: dict[str, Any]) -> ProviderResult:
        return ProviderResult(
            content=content,
            raw=raw,
            duration_ms=1,
            cost_amount=Decimal("0"),
            meta={"mock": True, "model_key": self.runtime.model_key},
        )

    def generate_text(self, req: TextReq) -> ProviderResult:
        raise self._unsupported("generate_text")

    def generate_image(self, req: ImageReq) -> ProviderResult:
        raise self._unsupported("generate_image")

    def generate_tts(self, req: TtsReq) -> ProviderResult:
        raise self._unsupported("generate_tts")

    def transcribe(self, req: AsrReq) -> ProviderResult:
        raise self._unsupported("transcribe")

    def submit_video(self, req: VideoReq) -> SubmitResult:
        raise self._unsupported("submit_video")

    def poll(self, job_id: str) -> PollResult:
        raise self._unsupported("poll")

    def fetch(self, job_id: str) -> ProviderResult:
        raise self._unsupported("fetch")

    def cancel(self, job_id: str) -> None:
        raise self._unsupported("cancel")

    def moderate(self, kind: str, content: bytes | str) -> ModerationResult:
        raise self._unsupported("moderate")


def _mock_structured_script(*, blocked: bool = False) -> dict[str, Any]:
    summary = (
        "A BLOCK appears in structured_script mock output."
        if blocked
        else "Mock structured_script scene: Hero watches the city."
    )
    return {
        "scenes": [
            {
                "title": "Rooftop at Night",
                "location": "City rooftop",
                "time_of_day": "night",
                "summary": summary,
                "characters": ["Hero"],
                "actions": ["Hero steps toward the edge."],
                "dialogues": [{"character": "Hero", "text": "The city never sleeps."}],
            },
            {
                "title": "Morning Kitchen",
                "location": "Small kitchen",
                "time_of_day": "morning",
                "summary": "Hero pours coffee and plans the day.",
                "characters": ["Hero"],
                "actions": ["Hero pours coffee."],
                "dialogues": [{"character": "Hero", "text": "Let's begin."}],
            },
        ]
    }


def _mock_storyboard_draft(*, blocked: bool = False) -> dict[str, Any]:
    first_dialogue = (
        "A BLOCK appears in storyboard mock output." if blocked else "The city never sleeps."
    )
    return {
        "shots": [
            {
                "shot_size": "wide",
                "camera_angle": "eye_level",
                "camera_move": "static",
                "action_desc": "Hero steps onto the rooftop.",
                "dialogue": first_dialogue,
                "emotion": "calm",
                "duration_sec": 3,
                "character_names": ["Hero"],
            },
            {
                "shot_size": "close",
                "camera_angle": "over_shoulder",
                "camera_move": "push_in",
                "action_desc": "Hero looks out over the skyline.",
                "dialogue": "Let's begin.",
                "emotion": "determined",
                "duration_sec": 2.5,
                "character_names": ["Hero"],
            },
        ]
    }


class MockLLMAdapter(_MockAdapter):
    supported_kinds = {"llm"}

    def generate_text(self, req: TextReq) -> ProviderResult:
        if "structured_script" in req.prompt:
            payload = _mock_structured_script(blocked="BLOCK" in req.prompt)
            content = json.dumps(payload, ensure_ascii=False, sort_keys=True)
        elif "storyboard_draft" in req.prompt:
            payload = _mock_storyboard_draft(
                blocked="storyboard_unsafe" in req.prompt or "BLOCK" in req.prompt
            )
            content = json.dumps(payload, ensure_ascii=False, sort_keys=True)
        elif "BLOCK" in req.prompt:
            content = json.dumps(
                {"mock": True, "blocked": "BLOCK"}, ensure_ascii=False, sort_keys=True
            )
        else:
            content = json.dumps(
                {
                    "mock": True,
                    "model": self.runtime.model_key,
                    "prompt": req.prompt,
                    "system": req.system,
                },
                ensure_ascii=False,
                sort_keys=True,
            )
        return self._result(content, {"text": content})


class MockImageAdapter(_MockAdapter):
    supported_kinds = {"keyframe"}

    def generate_image(self, req: ImageReq) -> ProviderResult:
        return self._result(_PNG_1X1, {"mime": "image/png"})


class MockVideoAdapter(_MockAdapter):
    supported_kinds = {"video"}

    def __init__(self, runtime: ProviderRuntime) -> None:
        super().__init__(runtime)
        self._polls: dict[str, int] = {}

    def submit_video(self, req: VideoReq) -> SubmitResult:
        job_id = f"job-{uuid.uuid4()}"
        self._polls[job_id] = 0
        return SubmitResult(provider_job_id=job_id)

    def poll(self, job_id: str) -> PollResult:
        count = self._polls.get(job_id, 0) + 1
        self._polls[job_id] = count
        if count == 1:
            return PollResult(status="pending")
        return PollResult(status="succeeded")

    def fetch(self, job_id: str) -> ProviderResult:
        return self._result(_MP4_MOCK, {"mime": "video/mp4", "job_id": job_id})

    def cancel(self, job_id: str) -> None:
        self._polls.pop(job_id, None)


class MockTtsAdapter(_MockAdapter):
    supported_kinds = {"tts"}

    def generate_tts(self, req: TtsReq) -> ProviderResult:
        return self._result(_make_wav(), {"mime": "audio/wav", "voice": req.voice})


class MockAsrAdapter(_MockAdapter):
    supported_kinds = {"asr"}

    def transcribe(self, req: AsrReq) -> ProviderResult:
        configured = self.runtime.config.get("mock_segments")
        if isinstance(configured, list):
            segments = [dict(item) for item in configured if isinstance(item, dict)]
        else:
            total_ms = max(2, int(round(req.duration_s * 1000))) if req.duration_s > 0 else 2000
            half = total_ms // 2
            segments = [
                {
                    "start_ms": 0,
                    "end_ms": half,
                    "text": "示例字幕一",
                    "confidence": 0.99,
                },
                {
                    "start_ms": half,
                    "end_ms": total_ms,
                    "text": "示例字幕二",
                    "confidence": 0.98,
                },
            ]
        language = req.language or "zh"
        payload = {"segments": segments, "language": language}
        content = json.dumps(payload, ensure_ascii=False, sort_keys=True)
        return self._result(
            content,
            {"mock": True, "segment_count": len(segments), "language": language},
        )


class MockModerationAdapter(_MockAdapter):
    supported_kinds = {"moderation"}

    def moderate(self, kind: str, content: bytes | str) -> ModerationResult:
        blocked = b"BLOCK" in content if isinstance(content, bytes) else "BLOCK" in content
        if blocked:
            return ModerationResult(
                passed=False,
                categories=[{"category": "mock_block", "confidence": 1.0}],
                raw={"kind": kind, "matched": "BLOCK"},
            )
        return ModerationResult(passed=True, categories=[], raw={"kind": kind})
