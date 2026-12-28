# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Unit tests for storage settings, presigned URLs and head error handling."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest
from botocore.exceptions import ClientError
from botocore.stub import Stubber
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.core.storage import Storage

REQUIRED_ENV = {
    "APP_ENV": "test",
    "DATABASE_URL": "postgresql+psycopg://app:app@127.0.0.1:6432/postgres",
    "REDIS_URL": "redis://127.0.0.1:6379/15",
    "RABBITMQ_URL": "amqp://guest:guest@127.0.0.1:5672//",
    "S3_ENDPOINT": "http://127.0.0.1:9000",
    "S3_ACCESS_KEY": "test",
    "S3_SECRET_KEY": "test",
    "S3_BUCKET": "media",
    "MEDIA_SIGN_SECRET": "test-sign-secret",
    "JWT_SECRET": "test-jwt-secret",
}


@pytest.fixture()
def storage_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    for key, value in REQUIRED_ENV.items():
        monkeypatch.setenv(key, value)
    for key in ("S3_PUBLIC_ORIGIN", "S3_PRESIGN_MODE", "S3_UPSTREAM"):
        monkeypatch.delenv(key, raising=False)
    get_settings.cache_clear()
    try:
        yield
    finally:
        get_settings.cache_clear()


def _settings(**overrides: Any) -> Settings:
    return Settings(_env_file=None, **{**REQUIRED_ENV, **overrides})


def test_storage_settings_defaults() -> None:
    settings = _settings()
    assert settings.S3_PUBLIC_ORIGIN == "http://127.0.0.1:8090"
    assert settings.S3_PRESIGN_MODE == "post"
    assert settings.S3_UPSTREAM == "minio:9000"


def test_storage_settings_reject_unknown_presign_mode() -> None:
    with pytest.raises(ValidationError):
        _settings(S3_PRESIGN_MODE="patch")


def test_presign_post_and_put_use_public_origin_path_style(
    storage_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("S3_PUBLIC_ORIGIN", "http://upload.example.test:8090")
    get_settings.cache_clear()
    storage = Storage()

    post = storage.presign_post("tenants/t/a.png", "image/png", 123)
    assert post["url"] == "http://upload.example.test:8090/media"
    assert post["fields"]["key"] == "tenants/t/a.png"
    assert post["fields"]["Content-Type"] == "image/png"

    put = storage.presign_put("tenants/t/a.png", "image/png", 123)
    assert put["method"] == "PUT"
    assert put["headers"] == {"Content-Type": "image/png"}
    parsed = urlparse(put["url"])
    assert (parsed.scheme, parsed.netloc, parsed.path) == (
        "http",
        "upload.example.test:8090",
        "/media/tenants/t/a.png",
    )
    query = parse_qs(parsed.query)
    assert query["X-Amz-Algorithm"] == ["AWS4-HMAC-SHA256"]
    assert "X-Amz-Signature" in query


def test_head_distinguishes_missing_key_from_missing_bucket(
    storage_env: None,
) -> None:
    storage = Storage()
    stubber = Stubber(storage._client)
    stubber.add_client_error(
        "head_object",
        service_error_code="404",
        service_message="Not Found",
        http_status_code=404,
        response_meta={"HTTPHeaders": {"x-minio-error-code": "NoSuchKey"}},
    )
    stubber.add_client_error(
        "head_object",
        service_error_code="404",
        service_message="Not Found",
        http_status_code=404,
        response_meta={"HTTPHeaders": {"x-minio-error-code": "NoSuchBucket"}},
    )
    stubber.add_client_error(
        "head_object",
        service_error_code="404",
        service_message="Not Found",
        http_status_code=404,
    )
    stubber.add_client_error(
        "head_object",
        service_error_code="AccessDenied",
        service_message="Denied",
        http_status_code=403,
    )
    with stubber:
        assert storage.head("missing") is None
        with pytest.raises(RuntimeError, match="does not exist"):
            storage.head("missing-bucket")
        # Stores without an error-code header (e.g. oss) only send a bare 404.
        assert storage.head("missing") is None
        with pytest.raises(ClientError):
            storage.head("forbidden")
