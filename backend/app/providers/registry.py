# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Adapter registry mapping provider adapter keys to implementation classes."""

from typing import Any

from app.core.errors import AppError
from app.providers.adapters.anthropic import AnthropicAdapter
from app.providers.adapters.asr import OpenAICompatibleAsrAdapter
from app.providers.adapters.defaults import (
    ImageDefaultAdapter,
    TtsDefaultAdapter,
    VideoDefaultAdapter,
)
from app.providers.adapters.gemini import GeminiAdapter
from app.providers.adapters.mock import (
    MockAsrAdapter,
    MockImageAdapter,
    MockLLMAdapter,
    MockModerationAdapter,
    MockTtsAdapter,
    MockVideoAdapter,
)
from app.providers.adapters.openai_compatible import OpenAICompatibleAdapter
from app.providers.base import ProviderAdapter, ProviderError, ProviderRuntime
from app.providers.http import SafeHttpClient

ADAPTERS: dict[str, type[ProviderAdapter]] = {
    "llm_mock": MockLLMAdapter,
    "image_mock": MockImageAdapter,
    "video_mock": MockVideoAdapter,
    "tts_mock": MockTtsAdapter,
    "moderation_mock": MockModerationAdapter,
    "asr_mock": MockAsrAdapter,
    "asr_openai": OpenAICompatibleAsrAdapter,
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


def adapter_is_mock(key: str) -> bool:
    """True when the registered adapter declares mock behavior via class metadata."""
    adapter_cls = ADAPTERS.get(key)
    return bool(getattr(adapter_cls, "is_mock", False))


def build_adapter(runtime: ProviderRuntime) -> ProviderAdapter:
    """Instantiate the registered adapter class, classifying failures as ProviderError."""
    try:
        adapter_cls = get_adapter_class(runtime.adapter)
    except AppError as exc:
        raise ProviderError("invalid", exc.message, retryable=False) from exc
    try:
        return adapter_cls(runtime)
    except ProviderError:
        raise
    except (TimeoutError, ConnectionError) as exc:
        raise ProviderError(
            "transient", "adapter initialization failed", retryable=True
        ) from exc
    except Exception as exc:  # noqa: BLE001 - classified so attempts record cleanly
        # Exception text may contain provider secrets; keep only the type name.
        raise ProviderError(
            "invalid",
            f"adapter initialization failed: {type(exc).__name__}",
            retryable=False,
        ) from exc
