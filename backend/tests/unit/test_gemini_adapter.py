# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Unit tests for the Gemini Generative Language API adapter."""

from __future__ import annotations

import json
from decimal import Decimal

import httpx
import pytest
from llm_adapter_test_support import (
    GEMINI_BODY,
    adapter_context,
    ok_handler,
    raising_handler,
    status_handler,
)

from app.providers.adapters.gemini import GeminiAdapter
from app.providers.base import ProviderError, TextReq


def test_gemini_generate_text_posts_payload_and_parses() -> None:
    with adapter_context(
        GeminiAdapter,
        ok_handler(GEMINI_BODY),
        adapter="gemini",
        base_url="https://generativelanguage.googleapis.com",
        model_key="gemini-2.0-flash",
        secret="gm-secret",
    ) as (adapter, captured):
        result = adapter.generate_text(
            TextReq(
                prompt="say hi",
                system="be nice",
                params={
                    "temperature": 0.2,
                    "top_p": 0.9,
                    "max_tokens": 64,
                    "stop_sequences": ["END"],
                    "candidateCount": 2,
                    "generationConfig": {"topK": 7, "maxOutputTokens": 32},
                    "responseMimeType": "application/json",
                    "unknown_param": 1,
                },
            )
        )

    request = captured[0]
    assert request.method == "POST"
    assert request.url.path == "/v1beta/models/gemini-2.0-flash:generateContent"
    assert "key" not in request.url.params
    assert request.headers["x-goog-api-key"] == "gm-secret"
    sent = json.loads(request.content)
    assert sent["contents"] == [{"role": "user", "parts": [{"text": "say hi"}]}]
    assert sent["systemInstruction"] == {"parts": [{"text": "be nice"}]}
    assert sent["generationConfig"] == {
        "topK": 7,
        "maxOutputTokens": 64,
        "temperature": 0.2,
        "topP": 0.9,
        "stopSequences": ["END"],
        "candidateCount": 2,
        "responseMimeType": "application/json",
    }
    assert result.content == "hello world"
    assert result.raw == GEMINI_BODY
    assert result.cost_amount == Decimal("0")
    assert result.meta == {
        "model": "gemini-2.0-flash",
        "usage": {"promptTokenCount": 4, "candidatesTokenCount": 2},
    }


def test_gemini_generate_text_minimal_body_and_no_config() -> None:
    with adapter_context(
        GeminiAdapter,
        ok_handler(GEMINI_BODY),
        adapter="gemini",
        base_url="https://generativelanguage.googleapis.com",
        model_key="gemini-2.0-flash",
    ) as (adapter, captured):
        adapter.generate_text(TextReq(prompt="hello"))
    sent = json.loads(captured[0].content)
    assert "systemInstruction" not in sent
    assert "generationConfig" not in sent


@pytest.mark.parametrize(
    ("base_url", "path"),
    [
        (
            "https://generativelanguage.googleapis.com",
            "/v1beta/models/gemini-2.0-flash:generateContent",
        ),
        (
            "https://generativelanguage.googleapis.com/v1beta",
            "/v1beta/models/gemini-2.0-flash:generateContent",
        ),
        (
            "https://generativelanguage.googleapis.com/v1",
            "/v1/models/gemini-2.0-flash:generateContent",
        ),
    ],
)
def test_gemini_generate_text_base_url_variants(base_url: str, path: str) -> None:
    with adapter_context(
        GeminiAdapter,
        ok_handler(GEMINI_BODY),
        adapter="gemini",
        base_url=base_url,
        model_key="gemini-2.0-flash",
    ) as (adapter, captured):
        adapter.generate_text(TextReq(prompt="hello"))
    assert captured[0].url.path == path


@pytest.mark.parametrize("secret", [None, "", "  "])
def test_gemini_missing_credential_makes_no_request(secret: str | None) -> None:
    with adapter_context(
        GeminiAdapter, ok_handler(GEMINI_BODY), adapter="gemini", secret=secret
    ) as (adapter, captured):
        with pytest.raises(ProviderError) as exc:
            adapter.generate_text(TextReq(prompt="hi"))
        with pytest.raises(ProviderError) as ping_exc:
            adapter.ping()
    assert exc.value.code == "invalid"
    assert "missing credential" in exc.value.message
    assert ping_exc.value.message == "missing credential"
    assert captured == []


def test_gemini_missing_base_url_makes_no_request() -> None:
    with adapter_context(
        GeminiAdapter, ok_handler(GEMINI_BODY), adapter="gemini", base_url=None
    ) as (adapter, captured):
        with pytest.raises(ProviderError) as exc:
            adapter.generate_text(TextReq(prompt="hi"))
    assert exc.value.message == "missing base_url"
    assert captured == []


@pytest.mark.parametrize(
    ("status", "code", "retryable"),
    [
        (400, "invalid", False),
        (401, "invalid", False),
        (403, "invalid", False),
        (429, "transient", True),
        (500, "transient", True),
        (503, "transient", True),
    ],
)
def test_gemini_maps_http_errors(status: int, code: str, retryable: bool) -> None:
    with adapter_context(GeminiAdapter, status_handler(status), adapter="gemini") as (
        adapter,
        _,
    ):
        with pytest.raises(ProviderError) as exc:
            adapter.generate_text(TextReq(prompt="hi"))
    assert exc.value.code == code
    assert exc.value.retryable is retryable
    assert str(status) in exc.value.message


def test_gemini_maps_transport_errors_to_transient() -> None:
    with adapter_context(GeminiAdapter, raising_handler, adapter="gemini") as (adapter, _):
        with pytest.raises(ProviderError) as exc:
            adapter.generate_text(TextReq(prompt="hi"))
        with pytest.raises(ProviderError) as ping_exc:
            adapter.ping()
    assert exc.value.code == "transient"
    assert exc.value.retryable is True
    assert ping_exc.value.code == "transient"


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, content=b"not json"),
        httpx.Response(200, json=[]),
        httpx.Response(200, json={}),
        httpx.Response(200, json={"candidates": []}),
        httpx.Response(200, json={"candidates": [{}]}),
        httpx.Response(200, json={"candidates": [{"content": {"parts": []}}]}),
        httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": ""}]}}]}),
    ],
)
def test_gemini_rejects_bad_response_shapes(response: httpx.Response) -> None:
    with adapter_context(GeminiAdapter, lambda _request: response, adapter="gemini") as (
        adapter,
        _,
    ):
        with pytest.raises(ProviderError) as exc:
            adapter.generate_text(TextReq(prompt="hi"))
    assert exc.value.code == "invalid"
    assert exc.value.retryable is False


def test_gemini_accepts_max_tokens_with_text() -> None:
    response = httpx.Response(
        200,
        json={
            "candidates": [
                {
                    "content": {"parts": [{"text": "partial"}]},
                    "finishReason": "MAX_TOKENS",
                }
            ]
        },
    )
    with adapter_context(GeminiAdapter, lambda _request: response, adapter="gemini") as (
        adapter,
        _,
    ):
        result = adapter.generate_text(TextReq(prompt="hi"))
    assert result.content == "partial"


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(
            200,
            json={
                "promptFeedback": {"blockReason": "SAFETY"},
                "candidates": [
                    {"content": {"parts": [{"text": "ignored"}]}, "finishReason": "STOP"}
                ],
            },
        ),
        httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"parts": [{"text": "x"}]}, "finishReason": "SAFETY"}
                ]
            },
        ),
        httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"parts": [{"text": "x"}]}, "finishReason": "BLOCKLIST"}
                ]
            },
        ),
        httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"parts": [{"text": "x"}]}, "finishReason": "PROHIBITED_CONTENT"}
                ]
            },
        ),
    ],
)
def test_gemini_safety_blocks_map_to_content_errors(response: httpx.Response) -> None:
    with adapter_context(
        GeminiAdapter, lambda _request: response, adapter="gemini"
    ) as (adapter, _):
        with pytest.raises(ProviderError) as exc:
            adapter.generate_text(TextReq(prompt="hi"))
    assert exc.value.code == "content"
    assert exc.value.retryable is False


@pytest.mark.parametrize(
    ("base_url", "path"),
    [
        ("https://generativelanguage.googleapis.com", "/v1beta/models"),
        ("https://generativelanguage.googleapis.com/v1beta", "/v1beta/models"),
        ("https://generativelanguage.googleapis.com/v1", "/v1/models"),
    ],
)
def test_gemini_ping_paths_and_headers(base_url: str, path: str) -> None:
    with adapter_context(
        GeminiAdapter,
        ok_handler({"models": []}),
        adapter="gemini",
        base_url=base_url,
        secret="gm-secret",
    ) as (adapter, captured):
        assert adapter.ping() is None
    request = captured[0]
    assert request.method == "GET"
    assert request.url.path == path
    assert request.headers["x-goog-api-key"] == "gm-secret"
    assert "key" not in request.url.params


def test_gemini_ping_error_mapping() -> None:
    def invalid_key(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": {"message": "API key not valid"}})

    with adapter_context(GeminiAdapter, invalid_key, adapter="gemini") as (adapter, _):
        with pytest.raises(ProviderError) as exc:
            adapter.ping()
    assert exc.value.code == "invalid"
    assert exc.value.message == "HTTP 400: API key not valid"

    for status, code, retryable in [
        (401, "invalid", False),
        (403, "invalid", False),
        (429, "transient", True),
        (500, "transient", True),
    ]:
        with adapter_context(
            GeminiAdapter, status_handler(status), adapter="gemini"
        ) as (adapter, _):
            with pytest.raises(ProviderError) as status_exc:
                adapter.ping()
        assert status_exc.value.code == code
        assert status_exc.value.retryable is retryable
