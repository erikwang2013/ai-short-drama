# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Unit tests for production secret validation in Settings."""

import base64
from typing import Any

import pytest
from pydantic import ValidationError

from app.core.config import Settings

VALID_KEY = base64.b64encode(bytes(range(32))).decode()
BASE: dict[str, Any] = {
    "APP_ENV": "production",
    "DATABASE_URL": "postgresql+psycopg://app:app@127.0.0.1:6432/postgres",
    "REDIS_URL": "redis://127.0.0.1:6379/15",
    "RABBITMQ_URL": "amqp://guest:guest@127.0.0.1:5672//",
    "S3_ENDPOINT": "http://127.0.0.1:9000",
    "S3_ACCESS_KEY": "test",
    "S3_SECRET_KEY": "test",
    "S3_BUCKET": "media",
    "MEDIA_SIGN_SECRET": "strong-media-secret",
    "JWT_SECRET": "x" * 48,
    "CREDENTIAL_ENC_KEY": VALID_KEY,
}


def _settings(**overrides: Any) -> Settings:
    data = {**BASE, **overrides}
    return Settings(_env_file=None, **data)


def test_production_accepts_strong_secrets() -> None:
    settings = _settings()
    assert settings.APP_ENV == "production"
    assert settings.CREDENTIAL_ENC_KEY == VALID_KEY


@pytest.mark.parametrize(
    "overrides",
    [
        {"JWT_SECRET": "too-short"},
        {"JWT_SECRET": "change-me"},
        {"JWT_SECRET": "test-jwt-secret"},
        {"MEDIA_SIGN_SECRET": "change-me"},
        {"MEDIA_SIGN_SECRET": "short"},
        {"CREDENTIAL_ENC_KEY": ""},
        {"CREDENTIAL_ENC_KEY": "   "},
        {"CREDENTIAL_ENC_KEY": "not-base64!!"},
        {"CREDENTIAL_ENC_KEY": base64.b64encode(b"short-key").decode()},
        {"CREDENTIAL_ENC_KEY": base64.b64encode(bytes(33)).decode()},
    ],
)
def test_production_rejects_weak_secrets(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        _settings(**overrides)


@pytest.mark.parametrize("app_env", ["dev", "development", "local", "test", "TEST"])
def test_dev_environments_allow_weak_secrets(app_env: str) -> None:
    settings = _settings(
        APP_ENV=app_env,
        JWT_SECRET="test-jwt-secret",
        MEDIA_SIGN_SECRET="change-me",
        CREDENTIAL_ENC_KEY="",
    )
    assert settings.APP_ENV == app_env
