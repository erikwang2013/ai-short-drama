# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Unit tests for upload/storage fix helpers (shared maps, quota math, guard)."""

from __future__ import annotations

import io
import json
import uuid
from collections.abc import Iterator
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import pytest
from PIL import Image

from app.core import storage as storage_service
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.file_validation import (
    ALLOWED_MEDIA_TYPES,
    CONTENT_TYPE_EXT,
    PURPOSE_MEDIA_TYPES,
    MediaValidationError,
    validate_media,
)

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


@pytest.fixture(autouse=True)
def _unit_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    for key, value in REQUIRED_ENV.items():
        monkeypatch.setenv(key, value)
    get_settings.cache_clear()
    try:
        yield
    finally:
        get_settings.cache_clear()


def _image_bytes(fmt: str) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (4, 4), (10, 20, 30)).save(buf, fmt)
    return buf.getvalue()


def _sample_media() -> dict[str, bytes]:
    return {
        "image/png": _image_bytes("PNG"),
        "image/jpeg": _image_bytes("JPEG"),
        "image/webp": _image_bytes("WEBP"),
        "application/pdf": b"%PDF-1.4\n%%EOF\n",
    }


def test_purpose_media_types_is_single_source_for_scan_and_presign() -> None:
    from app.modules.v1.asset import _service

    assert not hasattr(_service, "PURPOSE_CONTENT_TYPES")
    assert set(CONTENT_TYPE_EXT) == ALLOWED_MEDIA_TYPES
    assert set(PURPOSE_MEDIA_TYPES) == {"asset_ref", "license_doc", "cover", "other", "video"}
    samples = _sample_media()
    for purpose, allowed in PURPOSE_MEDIA_TYPES.items():
        for content_type, payload in samples.items():
            if content_type in allowed:
                assert validate_media(
                    payload, declared=content_type, purpose=purpose
                ) == content_type
            else:
                with pytest.raises(MediaValidationError) as exc:
                    validate_media(payload, declared=content_type, purpose=purpose)
                assert exc.value.code == "type_not_allowed"


def test_storage_key_for_type_rewrites_extension_only_when_needed() -> None:
    from app.workers.tasks.upload_scan import _storage_key_for_type

    assert _storage_key_for_type("tenants/t/abc.png", "image/jpeg") == "tenants/t/abc.jpg"
    assert _storage_key_for_type("tenants/t/abc.jpg", "image/jpeg") == "tenants/t/abc.jpg"
    assert _storage_key_for_type("tenants/t/abc", "application/pdf") == "tenants/t/abc.pdf"
    assert (
        _storage_key_for_type("tenants.dir/t/abc.png", "image/webp")
        == "tenants.dir/t/abc.webp"
    )


class _StubSession:
    def __init__(self, used: Decimal | None) -> None:
        self.used = used

    def scalar(self, statement: Any, params: Any = None) -> Any:
        return self.used


def test_storage_quota_uses_decimal_precision_and_plan_limits() -> None:
    from app.modules.v1.asset import _service

    tenant_id = uuid.uuid4()
    limit = Decimal(1024**3)
    assert storage_service.storage_used_bytes(
        _StubSession(Decimal("12.50")), tenant_id  # type: ignore[arg-type]
    ) == Decimal("12.50")

    with pytest.raises(AppError) as exc:
        _service._check_storage_quota(
            _StubSession(limit - Decimal("1.5")),  # type: ignore[arg-type]
            tenant_id,
            1,
            2,
        )
    assert exc.value.code == "QUOTA_EXCEEDED" and exc.value.status_code == 409

    # 0.5 bytes of headroom still fits a 1-byte upload.
    _service._check_storage_quota(
        _StubSession(limit - Decimal("1.5")),  # type: ignore[arg-type]
        tenant_id,
        1,
        1,
    )
    # storage_gb < 0 means unlimited and skips the quota lookup.
    _service._check_storage_quota(
        _StubSession(None),  # type: ignore[arg-type]
        tenant_id,
        -1,
        10**12,
    )
    with pytest.raises(AppError) as zero_exc:
        _service._check_storage_quota(
            _StubSession(Decimal(0)),  # type: ignore[arg-type]
            tenant_id,
            0,
            1,
        )
    assert zero_exc.value.code == "QUOTA_EXCEEDED"


def test_guard_media_calls_public_service_helper_and_persists_raw_blob(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.modules.v1.moderation import media_guard
    from app.modules.v1.moderation import service as moderation_service
    from app.modules.v1.moderation.service import ProviderDecision

    stored: dict[str, tuple[bytes, str]] = {}

    class _FakeStorage:
        def put(self, key: str, data: bytes, content_type: str) -> None:
            stored[key] = (data, content_type)

    class _FakeSession:
        def __init__(self) -> None:
            self.added: list[Any] = []
            self.flushed = False

        def add(self, item: Any) -> None:
            self.added.append(item)

        def flush(self) -> None:
            self.flushed = True

    calls: list[dict[str, Any]] = []

    def _decision(
        session: Any,
        tenant_id: uuid.UUID,
        *,
        kind: str,
        content: bytes | str,
        purposes: tuple[str, ...],
    ) -> ProviderDecision:
        calls.append({"kind": kind, "content": content, "purposes": purposes})
        return ProviderDecision("passed", "stub", [], {"source": "stub"}, {"ok": True})

    monkeypatch.setattr(moderation_service, "provider_decision", _decision)
    monkeypatch.setattr(
        moderation_service,
        "get_settings",
        lambda: SimpleNamespace(MODERATION_POLICY_VERSION="v9"),
    )
    monkeypatch.setattr(storage_service, "get_storage", lambda: _FakeStorage())
    session = _FakeSession()
    tenant_id = uuid.uuid4()
    record = media_guard.guard_media(
        session,  # type: ignore[arg-type]
        tenant_id=tenant_id,
        project_id=None,
        target_type="asset_image",
        target_id=uuid.uuid4(),
        data=b"png-bytes",
        content_type="image/png",
        direction="input",
    )
    assert calls == [
        {
            "kind": "image",
            "content": b"png-bytes",
            "purposes": ("moderation_media", "moderation_text"),
        }
    ]
    assert record.status == "passed" and record.provider == "stub"
    assert record.policy_version == "v9"
    assert record.raw == {
        "source": "stub",
        "content_type": "image/png",
        "kind": "image",
    }
    assert session.flushed and session.added == [record]
    assert record.raw_key is not None
    assert record.raw_key.startswith(f"tenants/{tenant_id}/moderation/")
    blob_data, blob_type = stored[record.raw_key]
    assert blob_type == "application/json"
    blob = json.loads(blob_data)
    assert blob["provider"] == "stub" and blob["raw"] == {"ok": True}
    assert blob["content_type"] == "image/png" and blob["kind"] == "image"
