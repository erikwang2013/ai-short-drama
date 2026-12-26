# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Unit tests for the provider adapter registry and mock adapters."""

import json
from decimal import Decimal
from pathlib import Path

import pytest

from app.core.errors import AppError
from app.providers.adapters.mock import (
    MockImageAdapter,
    MockLLMAdapter,
    MockModerationAdapter,
    MockTtsAdapter,
    MockVideoAdapter,
)
from app.providers.base import (
    ImageReq,
    ProviderAdapter,
    ProviderRuntime,
    TextReq,
    TtsReq,
    VideoReq,
)
from app.providers.http import SafeHttpClient
from app.providers.registry import ADAPTERS, get_adapter_class

MP4_FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "mock.mp4"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
EXPECTED_KEYS = {
    "llm_mock",
    "image_mock",
    "video_mock",
    "tts_mock",
    "moderation_mock",
    "openai_compatible",
    "anthropic",
    "gemini",
    "image_default",
    "video_default",
    "tts_default",
}


def _runtime(key: str) -> ProviderRuntime:
    return ProviderRuntime(
        provider_code="mock",
        adapter=key,
        base_url=None,
        config={},
        model_key="mock-model",
        secret=None,
        http=SafeHttpClient(),
    )


def test_unknown_adapter_rejected() -> None:
    with pytest.raises(AppError) as exc:
        get_adapter_class("does_not_exist")
    assert exc.value.code == "INVALID_ADAPTER"
    assert exc.value.status_code == 422


def test_registry_contains_expected_keys() -> None:
    assert EXPECTED_KEYS <= set(ADAPTERS)
    for key in EXPECTED_KEYS:
        assert isinstance(get_adapter_class(key), type)


def test_mock_adapters_implement_protocol() -> None:
    for key in ADAPTERS:
        adapter = get_adapter_class(key)(_runtime(key))
        assert isinstance(adapter, ProviderAdapter), key
        assert isinstance(adapter.supported_kinds, set) and adapter.supported_kinds

    llm = MockLLMAdapter(_runtime("llm_mock"))
    assert llm.supported_kinds == {"llm"}
    first = llm.generate_text(TextReq(prompt="hello", params={}))
    second = llm.generate_text(TextReq(prompt="hello", params={}))
    assert isinstance(first.content, str)
    assert first.content == second.content
    assert json.loads(first.content)["prompt"] == "hello"
    assert isinstance(first.cost_amount, Decimal)
    assert isinstance(first.duration_ms, int) and first.duration_ms >= 0

    image = MockImageAdapter(_runtime("image_mock"))
    assert image.supported_kinds == {"keyframe"}
    img = image.generate_image(
        ImageReq(prompt="a cat", negative_prompt="blurry", ref_images=[], params={})
    )
    assert isinstance(img.content, bytes)
    assert img.content.startswith(PNG_MAGIC)
    assert int.from_bytes(img.content[16:20], "big") == 1
    assert int.from_bytes(img.content[20:24], "big") == 1

    video = MockVideoAdapter(_runtime("video_mock"))
    assert video.supported_kinds == {"video"}
    submitted = video.submit_video(
        VideoReq(prompt="pan", keyframe=b"keyframe", ref_images=[], duration_s=5.0, params={})
    )
    assert submitted.provider_job_id.startswith("job-")
    assert video.poll(submitted.provider_job_id).status == "pending"
    assert video.poll(submitted.provider_job_id).status == "succeeded"
    fetched = video.fetch(submitted.provider_job_id)
    assert isinstance(fetched.content, bytes)
    assert fetched.content[4:8] == b"ftyp"
    assert fetched.content == MP4_FIXTURE.read_bytes()
    assert video.cancel(submitted.provider_job_id) is None

    tts = MockTtsAdapter(_runtime("tts_mock"))
    assert tts.supported_kinds == {"tts"}
    speech = tts.generate_tts(TtsReq(text="hello", voice="voice-1", params={}))
    assert isinstance(speech.content, bytes)
    assert speech.content[:4] == b"RIFF"
    assert speech.content[8:12] == b"WAVE"

    moderation = MockModerationAdapter(_runtime("moderation_mock"))
    assert moderation.supported_kinds == {"moderation"}
    allowed = moderation.moderate("text", "a harmless line")
    assert allowed.passed is True
    assert allowed.categories == []
    blocked = moderation.moderate("text", "please BLOCK this")
    assert blocked.passed is False
    assert blocked.categories
    blocked_bytes = moderation.moderate("image", b"\x00BLOCK\x00")
    assert blocked_bytes.passed is False
