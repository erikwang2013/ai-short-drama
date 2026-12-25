"""Adapter registry mapping provider adapter keys to implementation classes."""

from app.core.errors import AppError
from app.providers.adapters.mock import (
    MockImageAdapter,
    MockLLMAdapter,
    MockModerationAdapter,
    MockTtsAdapter,
    MockVideoAdapter,
)
from app.providers.base import ProviderAdapter

# The *_default / openai_compatible entries point at mocks until M6 adds real adapters.
ADAPTERS: dict[str, type[ProviderAdapter]] = {
    "llm_mock": MockLLMAdapter,
    "image_mock": MockImageAdapter,
    "video_mock": MockVideoAdapter,
    "tts_mock": MockTtsAdapter,
    "moderation_mock": MockModerationAdapter,
    "openai_compatible": MockLLMAdapter,
    "image_default": MockImageAdapter,
    "video_default": MockVideoAdapter,
    "tts_default": MockTtsAdapter,
}


def get_adapter_class(key: str) -> type[ProviderAdapter]:
    adapter_cls = ADAPTERS.get(key)
    if adapter_cls is None:
        raise AppError("INVALID_ADAPTER", f"Unknown provider adapter: {key}", 422)
    return adapter_cls
