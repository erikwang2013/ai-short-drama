# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings, get_settings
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

@pytest.fixture()
def ready_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for key, value in REQUIRED_ENV.items():
        monkeypatch.setenv(key, value)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_readyz_ok(ready_env: None, monkeypatch: pytest.MonkeyPatch) -> None:
    statements: list[str] = []

    class _Session:
        def __enter__(self) -> "_Session":
            return self

        def __exit__(self, *args: object) -> bool:
            return False

        def execute(self, statement: object) -> None:
            statements.append(str(statement))

    monkeypatch.setattr("app.core.db.SessionLocal", lambda: _Session())
    resp = TestClient(app).get("/readyz")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}
    assert statements == ["SELECT 1"]
    assert "x-api-version" not in resp.headers


def test_readyz_unavailable(
    ready_env: None,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def _fail() -> object:
        raise RuntimeError("database down")

    monkeypatch.setattr("app.core.db.SessionLocal", _fail)
    with caplog.at_level("WARNING"):
        resp = TestClient(app).get("/readyz")
    assert resp.status_code == 503
    assert resp.json() == {"status": "unavailable"}
    assert any("readiness check failed" in record.getMessage() for record in caplog.records)
