# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Unit tests for Anthropic and OpenAI-compatible HTTP adapters."""

from __future__ import annotations

import json
from decimal import Decimal

import httpx
import pytest
from llm_adapter_test_support import (
    ANTHROPIC_BODY,
    adapter_context,
    ok_handler,
    raising_handler,
    status_handler,
)

from app.providers.adapters.anthropic import AnthropicAdapter
from app.providers.adapters.openai_compatible import OpenAICompatibleAdapter
from app.providers.base import ProviderError, TextReq


def test_anthropic_generate_text_posts_messages_payload() -> None:
    handler = ok_handler(ANTHROPIC_BODY)
    with adapter_context(
        AnthropicAdapter,
        handler,
        adapter="anthropic",
        base_url="https://api.anthropic.com",
        config={"anthropic_version": "2024-01-01", "max_tokens": 2048},
        model_key="claude-test",
        secret="sk-ant-secret",
    ) as (adapter, captured):
        result = adapter.generate_text(
            TextReq(
                prompt="say hi",
                system="be nice",
                params={
                    "temperature": 0.2,
                    "top_k": 5,
                    "max_tokens": 64,
                    "model": "ignored",
                    "messages": [],
                    "system": "ignored",
                    "unknown": "dropped",
                },
            )
        )

    assert len(captured) == 1
    request = captured[0]
    assert request.method == "POST"
    assert request.url.path == "/v1/messages"
    assert request.headers["host"] == "api.anthropic.com"
    assert request.headers["x-api-key"] == "sk-ant-secret"
    assert request.headers["anthropic-version"] == "2024-01-01"
    sent = json.loads(request.content)
    assert sent["model"] == "claude-test"
    assert sent["max_tokens"] == 64
    assert sent["messages"] == [{"role": "user", "content": "say hi"}]
    assert sent["system"] == "be nice"
    assert sent["temperature"] == 0.2
    assert sent["top_k"] == 5
    assert "unknown" not in sent
    assert result.content == "hello world"
    assert result.raw == ANTHROPIC_BODY
    assert result.cost_amount == Decimal("0")
    assert result.meta == {
        "model": "claude-test",
        "usage": {"input_tokens": 5, "output_tokens": 3},
    }


def test_anthropic_generate_text_base_url_variant_and_defaults() -> None:
    with adapter_context(
        AnthropicAdapter,
        ok_handler(ANTHROPIC_BODY),
        adapter="anthropic",
        base_url="https://api.anthropic.com/v1",
        config={"max_tokens": 2048},
        model_key="claude-test",
    ) as (adapter, captured):
        first = adapter.generate_text(TextReq(prompt="hello"))
        second = adapter.generate_text(TextReq(prompt="hello", params={"max_tokens": 32}))

    first_request, second_request = captured
    assert first_request.url.path == "/v1/messages"
    assert first_request.headers["anthropic-version"] == "2023-06-01"
    first_body = json.loads(first_request.content)
    assert first_body["max_tokens"] == 2048
    assert "system" not in first_body
    second_body = json.loads(second_request.content)
    assert second_body["max_tokens"] == 32
    assert second.cost_amount == Decimal("0")
    assert first.content == "hello world"


def test_anthropic_generate_text_default_max_tokens() -> None:
    with adapter_context(
        AnthropicAdapter,
        ok_handler(ANTHROPIC_BODY),
        adapter="anthropic",
        base_url="https://api.anthropic.com",
        config={},
    ) as (adapter, captured):
        adapter.generate_text(TextReq(prompt="hello"))
    assert json.loads(captured[0].content)["max_tokens"] == 4096


@pytest.mark.parametrize("secret", [None, "", "   "])
def test_anthropic_missing_credential_makes_no_request(secret: str | None) -> None:
    with adapter_context(
        AnthropicAdapter, ok_handler(ANTHROPIC_BODY), adapter="anthropic", secret=secret
    ) as (adapter, captured):
        with pytest.raises(ProviderError) as exc:
            adapter.generate_text(TextReq(prompt="hi"))
    assert exc.value.code == "invalid"
    assert exc.value.retryable is False
    assert "missing credential" in exc.value.message
    assert captured == []


def test_anthropic_missing_base_url_makes_no_request() -> None:
    with adapter_context(
        AnthropicAdapter, ok_handler(ANTHROPIC_BODY), adapter="anthropic", base_url=None
    ) as (adapter, captured):
        with pytest.raises(ProviderError) as exc:
            adapter.generate_text(TextReq(prompt="hi"))
        with pytest.raises(ProviderError) as ping_exc:
            adapter.ping()
    assert exc.value.message == "missing base_url"
    assert ping_exc.value.message == "missing base_url"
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
def test_anthropic_maps_http_errors(status: int, code: str, retryable: bool) -> None:
    with adapter_context(
        AnthropicAdapter, status_handler(status), adapter="anthropic"
    ) as (adapter, _):
        with pytest.raises(ProviderError) as exc:
            adapter.generate_text(TextReq(prompt="hi"))
    assert exc.value.code == code
    assert exc.value.retryable is retryable
    assert str(status) in exc.value.message


def test_anthropic_maps_transport_errors_to_transient() -> None:
    with adapter_context(
        AnthropicAdapter, raising_handler, adapter="anthropic"
    ) as (adapter, _):
        with pytest.raises(ProviderError) as exc:
            adapter.generate_text(TextReq(prompt="hi"))
        with pytest.raises(ProviderError) as ping_exc:
            adapter.ping()
    assert exc.value.code == "transient"
    assert exc.value.retryable is True
    assert ping_exc.value.code == "transient"


@pytest.mark.parametrize(
    ("response", "code"),
    [
        (httpx.Response(200, content=b"not json"), "invalid"),
        (httpx.Response(200, json=[]), "invalid"),
        (httpx.Response(200, json={"content": "nope"}), "invalid"),
        (httpx.Response(200, json={"content": [], "stop_reason": "end_turn"}), "invalid"),
        (
            httpx.Response(
                200, json={"content": [{"type": "text", "text": "x"}], "stop_reason": "refusal"}
            ),
            "content",
        ),
        (
            httpx.Response(200, json={"content": [], "stop_reason": "safety"}),
            "content",
        ),
        (
            httpx.Response(
                200,
                json={"content": [{"type": "text", "text": ""}], "stop_reason": "safety"},
            ),
            "content",
        ),
    ],
)
def test_anthropic_rejects_bad_or_blocked_responses(
    response: httpx.Response, code: str
) -> None:
    with adapter_context(
        AnthropicAdapter, lambda _request: response, adapter="anthropic"
    ) as (adapter, _):
        with pytest.raises(ProviderError) as exc:
            adapter.generate_text(TextReq(prompt="hi"))
    assert exc.value.code == code
    assert exc.value.retryable is False


@pytest.mark.parametrize(
    ("base_url", "path"),
    [
        ("https://api.anthropic.com", "/v1/models"),
        ("https://api.anthropic.com/v1", "/v1/models"),
    ],
)
def test_anthropic_ping_paths_and_headers(base_url: str, path: str) -> None:
    with adapter_context(
        AnthropicAdapter,
        ok_handler({"data": []}),
        adapter="anthropic",
        base_url=base_url,
        secret="sk-ant-secret",
    ) as (adapter, captured):
        assert adapter.ping() is None
    request = captured[0]
    assert request.method == "GET"
    assert request.url.path == path
    assert request.headers["x-api-key"] == "sk-ant-secret"
    assert request.headers["anthropic-version"] == "2023-06-01"


def test_anthropic_ping_error_mapping() -> None:
    def denied(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": "invalid x-api-key"}})

    with adapter_context(AnthropicAdapter, denied, adapter="anthropic") as (adapter, _):
        with pytest.raises(ProviderError) as exc:
            adapter.ping()
    assert exc.value.code == "invalid"
    assert exc.value.retryable is False
    assert exc.value.message == "HTTP 401: invalid x-api-key"

    for status, code, retryable in [
        (403, "invalid", False),
        (400, "invalid", False),
        (429, "transient", True),
        (503, "transient", True),
    ]:
        with adapter_context(
            AnthropicAdapter, status_handler(status), adapter="anthropic"
        ) as (adapter, _):
            with pytest.raises(ProviderError) as status_exc:
                adapter.ping()
        assert status_exc.value.code == code
        assert status_exc.value.retryable is retryable
        assert str(status) in status_exc.value.message


def test_openai_compatible_ping_path_and_errors() -> None:
    with adapter_context(
        OpenAICompatibleAdapter,
        ok_handler({"data": []}),
        adapter="openai_compatible",
        base_url="https://api.openai.com/v1",
        secret="sk-openai",
    ) as (adapter, captured):
        assert adapter.ping() is None
    request = captured[0]
    assert request.method == "GET"
    assert request.url.path == "/v1/models"
    assert request.headers["authorization"] == "Bearer sk-openai"

    def invalid_key(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": "bad key"}})

    with adapter_context(
        OpenAICompatibleAdapter, invalid_key, adapter="openai_compatible"
    ) as (adapter, _):
        with pytest.raises(ProviderError) as exc:
            adapter.ping()
    assert exc.value.code == "invalid"
    assert exc.value.message == "HTTP 401: bad key"

    for status, code, retryable in [
        (400, "invalid", False),
        (429, "transient", True),
        (503, "transient", True),
    ]:
        with adapter_context(
            OpenAICompatibleAdapter, status_handler(status), adapter="openai_compatible"
        ) as (adapter, _):
            with pytest.raises(ProviderError) as status_exc:
                adapter.ping()
        assert status_exc.value.code == code
        assert status_exc.value.retryable is retryable

    with adapter_context(
        OpenAICompatibleAdapter, raising_handler, adapter="openai_compatible"
    ) as (adapter, _):
        with pytest.raises(ProviderError) as transport_exc:
            adapter.ping()
    assert transport_exc.value.code == "transient"

    with adapter_context(
        OpenAICompatibleAdapter,
        ok_handler({"data": []}),
        adapter="openai_compatible",
        secret=None,
    ) as (adapter, captured):
        with pytest.raises(ProviderError) as missing_exc:
            adapter.ping()
    assert missing_exc.value.code == "invalid"
    assert "missing credential" in missing_exc.value.message
    assert captured == []

    with adapter_context(
        OpenAICompatibleAdapter,
        ok_handler({"data": []}),
        adapter="openai_compatible",
        base_url=None,
    ) as (adapter, captured):
        with pytest.raises(ProviderError) as url_exc:
            adapter.ping()
    assert url_exc.value.message == "missing base_url"
    assert captured == []
