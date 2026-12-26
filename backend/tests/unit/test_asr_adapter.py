# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Unit tests for mock and OpenAI-compatible ASR adapters."""

from __future__ import annotations

import json

import httpx
import pytest
from llm_adapter_test_support import adapter_context, status_handler

from app.providers.adapters.asr import OpenAICompatibleAsrAdapter
from app.providers.adapters.mock import MockAsrAdapter, MockTtsAdapter
from app.providers.base import AsrReq, ProviderError, ProviderRuntime
from app.providers.registry import (
    ADAPTERS,
    adapter_is_mock,
    get_adapter_class,
)

AUDIO = b"RIFF\x24\x00\x00\x00WAVEfmt \x10\x00\x00\x00"
SEGMENTS_BODY = {
    "task": "transcribe",
    "language": "en",
    "duration": 2.5,
    "segments": [
        {"id": 0, "start": 0.0, "end": 1.25, "text": " Hello world ", "confidence": 0.91},
        {"id": 1, "start": 1.25, "end": 2.5, "text": "Second line"},
    ],
}


def _runtime(config: dict[str, object] | None = None) -> ProviderRuntime:
    return ProviderRuntime(
        provider_code="asr_mock",
        adapter="asr_mock",
        base_url=None,
        config=dict(config or {}),
        model_key="default-asr",
        secret=None,
        http=None,  # type: ignore[arg-type]
    )


def _segments(result_content: object) -> tuple[list[dict[str, object]], str | None]:
    payload = json.loads(str(result_content))
    return payload["segments"], payload.get("language")


def test_mock_asr_derives_two_segments_from_duration() -> None:
    adapter = MockAsrAdapter(_runtime())
    result = adapter.transcribe(AsrReq(audio=AUDIO, duration_s=3.0, language="en"))
    segments, language = _segments(result.content)
    assert language == "en"
    assert segments == [
        {"start_ms": 0, "end_ms": 1500, "text": "示例字幕一", "confidence": 0.99},
        {"start_ms": 1500, "end_ms": 3000, "text": "示例字幕二", "confidence": 0.98},
    ]
    assert result.cost_amount == 0
    assert result.raw["segment_count"] == 2
    assert result.raw["language"] == "en"


def test_mock_asr_defaults_duration_and_language() -> None:
    adapter = MockAsrAdapter(_runtime())
    result = adapter.transcribe(AsrReq(audio=AUDIO))
    segments, language = _segments(result.content)
    assert language == "zh"
    assert [(s["start_ms"], s["end_ms"]) for s in segments] == [(0, 1000), (1000, 2000)]
    assert [s["text"] for s in segments] == ["示例字幕一", "示例字幕二"]


def test_mock_asr_uses_configured_segments() -> None:
    configured = [
        {"start_ms": 100, "end_ms": 400, "text": "custom", "confidence": 0.5}
    ]
    adapter = MockAsrAdapter(_runtime({"mock_segments": configured}))
    result = adapter.transcribe(AsrReq(audio=AUDIO, duration_s=9.0, language="ja"))
    segments, language = _segments(result.content)
    assert language == "ja"
    assert segments == configured


def test_base_mock_adapter_rejects_transcribe() -> None:
    adapter = MockTtsAdapter(_runtime())
    with pytest.raises(ProviderError) as exc:
        adapter.transcribe(AsrReq(audio=AUDIO))
    assert exc.value.code == "invalid"
    assert "transcribe" in exc.value.message


def test_openai_asr_posts_multipart_and_parses_segments() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=SEGMENTS_BODY)

    with adapter_context(
        OpenAICompatibleAsrAdapter,
        handler,
        adapter="asr_openai",
        base_url="https://asr.example.com/v1",
        model_key="whisper-1",
    ) as (adapter, captured):
        result = adapter.transcribe(
            AsrReq(
                audio=AUDIO,
                filename="clip.wav",
                language="en",
                prompt="names: Ada",
                duration_s=2.5,
            )
        )

    assert len(captured) == 1
    request = captured[0]
    assert request.method == "POST"
    assert request.url.path == "/v1/audio/transcriptions"
    assert request.headers["host"] == "asr.example.com"
    assert request.headers["authorization"] == "Bearer sk-test-secret"
    assert request.headers["content-type"].startswith("multipart/form-data; boundary=")
    body = request.content
    assert b'name="file"' in body
    assert b'filename="clip.wav"' in body
    assert b"Content-Type: audio/wav" in body
    assert AUDIO in body
    assert b'name="model"' in body and b"whisper-1" in body
    assert b'name="response_format"' in body and b"verbose_json" in body
    assert b'name="language"' in body and b"\r\nen\r\n" in body
    assert b'name="prompt"' in body and b"names: Ada" in body
    assert b"sk-test-secret" not in body

    payload = json.loads(str(result.content))
    assert payload["segments"] == [
        {"start_ms": 0, "end_ms": 1250, "text": " Hello world ", "confidence": 0.91},
        {"start_ms": 1250, "end_ms": 2500, "text": "Second line"},
    ]
    assert payload["language"] == "en"
    assert result.cost_amount == 0
    assert result.raw == {
        "provider": "test",
        "model": "whisper-1",
        "segment_count": 2,
        "language": "en",
    }


def test_openai_asr_audio_content_type_config_and_no_optional_fields() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"segments": [], "language": "fr"})

    with adapter_context(
        OpenAICompatibleAsrAdapter,
        handler,
        adapter="asr_openai",
        base_url="https://asr.example.com/v1/",
        config={"audio_content_type": "audio/mpeg"},
    ) as (adapter, captured):
        result = adapter.transcribe(AsrReq(audio=AUDIO, filename="clip.mp3"))

    body = captured[0].content
    assert captured[0].url.path == "/v1/audio/transcriptions"
    assert b"Content-Type: audio/mpeg" in body
    assert b'name="language"' not in body
    assert b'name="prompt"' not in body
    assert json.loads(str(result.content)) == {"segments": [], "language": "fr"}


@pytest.mark.parametrize(
    ("payload", "duration_s", "expected_end"),
    [
        ({"text": "plain transcript"}, 2.5, 2500),
        ({"text": "plain transcript"}, 0.0, 1000),
    ],
)
def test_openai_asr_text_only_fallback(
    payload: dict[str, object], duration_s: float, expected_end: int
) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload)

    with adapter_context(
        OpenAICompatibleAsrAdapter,
        handler,
        adapter="asr_openai",
        base_url="https://asr.example.com/v1",
    ) as (adapter, _captured):
        result = adapter.transcribe(
            AsrReq(audio=AUDIO, duration_s=duration_s, language="zh")
        )
    out = json.loads(str(result.content))
    assert out["segments"] == [
        {"start_ms": 0, "end_ms": expected_end, "text": "plain transcript"}
    ]
    assert out["language"] == "zh"


@pytest.mark.parametrize(
    ("status", "code", "retryable"),
    [
        (400, "invalid", False),
        (401, "invalid", False),
        (403, "invalid", False),
        (422, "invalid", False),
        (429, "transient", True),
        (500, "transient", True),
        (503, "transient", True),
    ],
)
def test_openai_asr_maps_http_errors(status: int, code: str, retryable: bool) -> None:
    with adapter_context(
        OpenAICompatibleAsrAdapter,
        status_handler(status),
        adapter="asr_openai",
        base_url="https://asr.example.com/v1",
    ) as (adapter, _captured):
        with pytest.raises(ProviderError) as exc:
            adapter.transcribe(AsrReq(audio=AUDIO))
    assert exc.value.code == code
    assert exc.value.retryable is retryable
    assert str(status) in exc.value.message


def test_openai_asr_transport_error_is_transient_and_redacts_secret() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.RequestError("upstream said sk-test-secret", request=request)

    with adapter_context(
        OpenAICompatibleAsrAdapter,
        handler,
        adapter="asr_openai",
        base_url="https://asr.example.com/v1",
    ) as (adapter, _captured):
        with pytest.raises(ProviderError) as exc:
            adapter.transcribe(AsrReq(audio=AUDIO))
    assert exc.value.code == "transient"
    assert exc.value.retryable is True
    assert "sk-test-secret" not in exc.value.message
    assert "[redacted]" in exc.value.message


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, content=b"not json"),
        httpx.Response(200, json=["not", "an", "object"]),
        httpx.Response(200, json={"segments": "nope"}),
        httpx.Response(200, json={"segments": [{"start": 0, "end": 1}]}),
        httpx.Response(200, json={"segments": [{"start": 1, "end": 1, "text": "x"}]}),
        httpx.Response(200, json={"segments": [{"start": "0", "end": 1, "text": "x"}]}),
        httpx.Response(200, json={"segments": [{"start": 0, "end": 1, "text": 5}]}),
        httpx.Response(200, json={"text": 5}),
        httpx.Response(200, json={}),
    ],
)
def test_openai_asr_rejects_bad_response_shapes(response: httpx.Response) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return response

    with adapter_context(
        OpenAICompatibleAsrAdapter,
        handler,
        adapter="asr_openai",
        base_url="https://asr.example.com/v1",
    ) as (adapter, _captured):
        with pytest.raises(ProviderError) as exc:
            adapter.transcribe(AsrReq(audio=AUDIO))
    assert exc.value.code == "invalid"
    assert exc.value.retryable is False


@pytest.mark.parametrize("secret", [None, "", "   "])
def test_openai_asr_missing_credential_makes_no_request(secret: str | None) -> None:
    with adapter_context(
        OpenAICompatibleAsrAdapter,
        status_handler(500),
        adapter="asr_openai",
        base_url="https://asr.example.com/v1",
        secret=secret,
    ) as (adapter, captured):
        with pytest.raises(ProviderError) as exc:
            adapter.transcribe(AsrReq(audio=AUDIO))
    assert exc.value.code == "invalid"
    assert exc.value.retryable is False
    assert "missing credential" in exc.value.message
    assert captured == []


def test_openai_asr_missing_base_url_makes_no_request() -> None:
    with adapter_context(
        OpenAICompatibleAsrAdapter,
        status_handler(500),
        adapter="asr_openai",
        base_url=None,
    ) as (adapter, captured):
        with pytest.raises(ProviderError) as exc:
            adapter.transcribe(AsrReq(audio=AUDIO))
    assert exc.value.code == "invalid"
    assert "missing base_url" in exc.value.message
    assert captured == []


def test_registry_registers_asr_adapters() -> None:
    assert ADAPTERS["asr_mock"] is MockAsrAdapter
    assert ADAPTERS["asr_openai"] is OpenAICompatibleAsrAdapter
    assert get_adapter_class("asr_mock") is MockAsrAdapter
    assert get_adapter_class("asr_openai") is OpenAICompatibleAsrAdapter
    assert adapter_is_mock("asr_mock") is True
    assert adapter_is_mock("asr_openai") is False
    assert MockAsrAdapter.supported_kinds == {"asr"}
    assert OpenAICompatibleAsrAdapter.supported_kinds == {"asr"}
