# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
# shortcut: 真实供应商实现待商务确认后替换，接口不变
"""Default media adapter placeholders inheriting mock behavior and kinds."""

from app.providers.adapters.mock import MockImageAdapter, MockTtsAdapter, MockVideoAdapter


class ImageDefaultAdapter(MockImageAdapter):
    """Keyframe image adapter placeholder."""


class VideoDefaultAdapter(MockVideoAdapter):
    """Video submit/poll/fetch adapter placeholder."""


class TtsDefaultAdapter(MockTtsAdapter):
    """TTS adapter placeholder."""
