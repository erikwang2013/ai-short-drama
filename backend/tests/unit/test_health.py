# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings
from app.main import app

REQUIRED_ENV = {
    "APP_ENV": "test",
    "DATABASE_URL": "postgresql+psycopg://app:app@127.0.0.1:6432/app",
    "REDIS_URL": "redis://127.0.0.1:6379/0",
    "RABBITMQ_URL": "amqp://app:app@127.0.0.1:5672//",
    "S3_ENDPOINT": "http://127.0.0.1:9000",
    "S3_ACCESS_KEY": "test",
    "S3_SECRET_KEY": "test",
    "S3_BUCKET": "media",
    "MEDIA_SIGN_SECRET": "test-sign-secret",
    "JWT_SECRET": "test-jwt-secret",
}


def test_healthz() -> None:
    resp = TestClient(app).get("/healthz")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_settings_reads_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for key, value in REQUIRED_ENV.items():
        monkeypatch.setenv(key, value)
    settings = Settings()
    assert settings.APP_ENV == "test"
    assert settings.DATABASE_URL == REQUIRED_ENV["DATABASE_URL"]
    assert settings.JWT_ISSUER == "ai-short-drama"
    assert settings.JWT_AUDIENCE == "api"
    assert settings.TRUSTED_PROXIES == ""


def test_settings_missing_required_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in REQUIRED_ENV:
        monkeypatch.delenv(key, raising=False)
    with pytest.raises(ValidationError):
        Settings()
