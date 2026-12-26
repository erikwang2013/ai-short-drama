# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
import pytest

_ENV = {
    "APP_ENV": "test",
    "DATABASE_URL": "postgresql+psycopg://app:app@127.0.0.1:6432/postgres",
    "REDIS_URL": "redis://127.0.0.1:6379/15",
    "RABBITMQ_URL": "amqp://guest:guest@127.0.0.1:5672//",
    "S3_ENDPOINT": "http://127.0.0.1:9000",
    "S3_ACCESS_KEY": "test",
    "S3_SECRET_KEY": "test",
    "S3_BUCKET": "media",
    "MEDIA_SIGN_SECRET": "test-sign-secret",
    "JWT_SECRET": "test-jwt-secret-0123456789abcdef0123456789abcdef",
}


def test_sanitize_categories_keeps_only_whitelisted_keys(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for key, value in _ENV.items():
        monkeypatch.setenv(key, value)
    from app.core.config import get_settings
    from app.modules.v1.moderation.service import _sanitize_categories

    get_settings.cache_clear()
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
