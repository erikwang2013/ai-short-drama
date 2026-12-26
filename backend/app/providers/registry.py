# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Adapter registry mapping provider adapter keys to implementation classes."""

from typing import Any

from app.core.errors import AppError
from app.providers.adapters.anthropic import AnthropicAdapter
from app.providers.adapters.defaults import (
    ImageDefaultAdapter,
    TtsDefaultAdapter,
    VideoDefaultAdapter,
)
from app.providers.adapters.gemini import GeminiAdapter
from app.providers.adapters.mock import (
    MockImageAdapter,
    MockLLMAdapter,
    MockModerationAdapter,
    MockTtsAdapter,
    MockVideoAdapter,
)
from app.providers.adapters.openai_compatible import OpenAICompatibleAdapter
from app.providers.base import ProviderAdapter, ProviderRuntime
from app.providers.http import SafeHttpClient

ADAPTERS: dict[str, type[ProviderAdapter]] = {
    "llm_mock": MockLLMAdapter,
    "image_mock": MockImageAdapter,
    "video_mock": MockVideoAdapter,
    "tts_mock": MockTtsAdapter,
    "moderation_mock": MockModerationAdapter,
    "openai_compatible": OpenAICompatibleAdapter,
    "anthropic": AnthropicAdapter,
    "gemini": GeminiAdapter,
    "image_default": ImageDefaultAdapter,
    "video_default": VideoDefaultAdapter,
    "tts_default": TtsDefaultAdapter,
}


def get_adapter_class(key: str) -> type[ProviderAdapter]:
    adapter_cls = ADAPTERS.get(key)
    if adapter_cls is None:
        raise AppError("INVALID_ADAPTER", f"Unknown provider adapter: {key}", 422)
    return adapter_cls


def build_runtime(
    *,
    provider_code: str,
    adapter: str,
    base_url: str | None,
    config: dict[str, Any],
    model_key: str,
    secret: str | None,
) -> ProviderRuntime:
    """Assemble a SafeHttpClient-backed runtime for one adapter invocation.

    The caller owns the returned client and must close ``runtime.http``.
    """
    timeout_s = config.get("timeout_s", 30.0)
    if (
        isinstance(timeout_s, bool)
        or not isinstance(timeout_s, (int, float))
        or timeout_s <= 0
    ):
        timeout_s = 30.0
    return ProviderRuntime(
        provider_code=provider_code,
        adapter=adapter,
        base_url=base_url,
        config=dict(config),
        model_key=model_key,
        secret=secret,
        http=SafeHttpClient(timeout_s=float(timeout_s)),
    )


def build_adapter(runtime: ProviderRuntime) -> ProviderAdapter:
    """Instantiate the registered adapter class for a prepared runtime."""
    return get_adapter_class(runtime.adapter)(runtime)
