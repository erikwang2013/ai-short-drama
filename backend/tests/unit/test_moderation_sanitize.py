# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
from app.modules.v1.moderation.service import _sanitize_categories


def test_sanitize_categories_keeps_only_whitelisted_keys() -> None:
    raw = [
        {"category": "violence", "confidence": 0.9, "raw_prompt": "secret", "drop": "x"},
        {"unexpected": "only"},
        "short-string",
    ]
    assert _sanitize_categories(raw) == [
        {"category": "violence", "confidence": 0.9},
        {},
        "short-string",
    ]
