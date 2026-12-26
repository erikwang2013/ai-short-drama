# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Shared helpers and fixtures for LLM HTTP adapter unit tests."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

import httpx

from app.providers.base import ProviderRuntime
from app.providers.http import SafeHttpClient

PUBLIC_IP = "93.184.216.34"
Handler = Callable[[httpx.Request], httpx.Response]


def public_resolver(_host: str) -> list[str]:
    return [PUBLIC_IP]


def runtime(
    http: Any,
    *,
    adapter: str,
    base_url: str | None,
    config: dict[str, Any] | None = None,
    model_key: str = "test-model",
    secret: str | None = "sk-test-secret",
) -> ProviderRuntime:
    return ProviderRuntime(
        provider_code="test",
        adapter=adapter,
        base_url=base_url,
        config=config or {},
        model_key=model_key,
        secret=secret,
        http=http,
    )


@contextmanager
def adapter_context(
    adapter_cls: type[Any],
    handler: Handler,
    *,
    adapter: str,
    base_url: str | None = "https://llm.example.com",
    config: dict[str, Any] | None = None,
    model_key: str = "test-model",
    secret: str | None = "sk-test-secret",
) -> Iterator[tuple[Any, list[httpx.Request]]]:
    captured: list[httpx.Request] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return handler(request)

    with SafeHttpClient(
        resolver=public_resolver, transport=httpx.MockTransport(_handler)
    ) as http:
        runtime_obj = runtime(
            http,
            adapter=adapter,
            base_url=base_url,
            config=config,
            model_key=model_key,
            secret=secret,
        )
        yield adapter_cls(runtime_obj), captured


def status_handler(status: int) -> Handler:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json={"error": {"message": "upstream failure"}})

    return handler


def raising_handler(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectTimeout("timed out", request=request)


def ok_handler(body: dict[str, Any]) -> Handler:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=body)

    return handler


ANTHROPIC_BODY = {
    "id": "msg_1",
    "type": "message",
    "role": "assistant",
    "model": "claude-test",
    "content": [
        {"type": "text", "text": "hello "},
        {"type": "thinking", "thinking": "hidden"},
        {"type": "text", "text": "world"},
    ],
    "stop_reason": "end_turn",
    "usage": {"input_tokens": 5, "output_tokens": 3},
}

GEMINI_BODY = {
    "candidates": [
        {
            "content": {
                "role": "model",
                "parts": [{"text": "hello "}, {"text": "world"}],
            },
            "finishReason": "STOP",
        }
    ],
    "usageMetadata": {"promptTokenCount": 4, "candidatesTokenCount": 2},
    "modelVersion": "gemini-2.0-flash",
}
