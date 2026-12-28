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
    "MEDIA_SIGN_SECRET": "strong-media-sign-secret-0123456789",
    "JWT_SECRET": "x" * 48,
    "CREDENTIAL_ENC_KEY": VALID_KEY,
    "APP_BASE_URL": "https://drama.example.com",
    "S3_PUBLIC_ORIGIN": "https://upload.example.com",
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
        {"MEDIA_SIGN_SECRET": "x" * 31},
        {"MEDIA_SIGN_SECRET": "x" * 31 + "$"},
        {"MEDIA_SIGN_SECRET": "x" * 32 + " "},
        {"MEDIA_SIGN_SECRET": "x" * 32 + '"'},
        {"MEDIA_SIGN_SECRET": "test-jwt-secret"},
        {"CLAMAV_ENABLED": False},
        {"CREDENTIAL_ENC_KEY": ""},
        {"CREDENTIAL_ENC_KEY": "   "},
        {"CREDENTIAL_ENC_KEY": "not-base64!!"},
        {"CREDENTIAL_ENC_KEY": base64.b64encode(b"short-key").decode()},
        {"CREDENTIAL_ENC_KEY": base64.b64encode(bytes(33)).decode()},
        {"APP_BASE_URL": "http://drama.example.com"},
        {"APP_BASE_URL": "https://localhost:5173"},
        {"S3_PUBLIC_ORIGIN": "http://upload.example.com"},
        {"S3_PUBLIC_ORIGIN": "https://127.0.0.1:8090"},
        {"PLATFORM_ADMIN_EMAILS": "admin@example.com", "PLATFORM_ADMIN_BOOTSTRAP_TOKEN": ""},
        {
            "PLATFORM_ADMIN_EMAILS": "admin@example.com",
            "PLATFORM_ADMIN_BOOTSTRAP_TOKEN": "short",
        },
    ],
)
def test_production_rejects_weak_secrets(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        _settings(**overrides)


def test_production_accepts_admin_email_with_strong_bootstrap_token() -> None:
    settings = _settings(
        PLATFORM_ADMIN_EMAILS="admin@example.com",
        PLATFORM_ADMIN_BOOTSTRAP_TOKEN="strong-bootstrap-token-0123456789",
    )
    assert settings.PLATFORM_ADMIN_EMAILS == "admin@example.com"


def test_production_accepts_safe_charset_media_secret() -> None:
    settings = _settings(MEDIA_SIGN_SECRET="Abc123._~-" + "z" * 22)
    assert len(settings.MEDIA_SIGN_SECRET) == 32


@pytest.mark.parametrize("app_env", ["dev", "development", "local", "test", "TEST"])
def test_dev_environments_allow_weak_secrets(app_env: str) -> None:
    settings = _settings(
        APP_ENV=app_env,
        JWT_SECRET="test-jwt-secret",
        MEDIA_SIGN_SECRET="change-me",
        CREDENTIAL_ENC_KEY="",
        CLAMAV_ENABLED=False,
    )
    assert settings.APP_ENV == app_env
    assert settings.CLAMAV_ENABLED is False
