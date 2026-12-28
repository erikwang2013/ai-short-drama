# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Shared helpers and fixtures for upload scan integration tests (A2)."""

from __future__ import annotations

import io
import struct
import threading
import uuid
import zlib
from collections.abc import Iterator
from datetime import date, datetime, timezone
from decimal import Decimal
from types import ModuleType
from typing import Any

import pytest
from botocore.exceptions import ClientError
from fastapi.testclient import TestClient
from PIL import Image
from PIL.PngImagePlugin import PngInfo
from redis import Redis
from sqlalchemy import text
from upload_test_support import S3_BUCKET, minio, put_object

from app.core import storage as storage_service
from app.core.file_validation import VirusScanResult

REDIS_DB15 = "redis://127.0.0.1:6379/15"
PROVIDER_PREFIX = "a2-"
STORAGE_PERIOD = date(1970, 1, 1)


class FakeScanner:
    def __init__(self, infected: bool = False, signature: str = "Eicar-Test-Signature"):
        self.infected = infected
        self.signature = signature
        self.calls = 0

    def scan(self, data: bytes) -> VirusScanResult:
        self.calls += 1
        return VirusScanResult(self.infected, self.signature if self.infected else None)


def _assert_clean(meta: Any) -> None:
    from app.core.audit import assert_payload_clean

    assert_payload_clean(meta)


def _png(text: str | None = None, size: tuple[int, int] = (8, 8)) -> bytes:
    buf = io.BytesIO()
    info = PngInfo()
    if text is not None:
        info.add_text("Author", text)
    Image.new("RGB", size, (12, 34, 56)).save(buf, "PNG", pnginfo=info)
    return buf.getvalue()


def _zip_bytes() -> bytes:
    import zipfile

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr("a.txt", "hello")
    return buf.getvalue()


def _jpeg(size: tuple[int, int] = (8, 8)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, (200, 30, 40)).save(buf, "JPEG")
    return buf.getvalue()


def _oversized_png(width: int, height: int) -> bytes:
    data = bytearray(_png(size=(2, 2)))
    struct.pack_into(">II", data, 16, width, height)
    crc = zlib.crc32(bytes(data[12:29])) & 0xFFFFFFFF
    struct.pack_into(">I", data, 29, crc)
    return bytes(data)


def _object_exists(key: str) -> bool:
    try:
        minio().head_object(Bucket=S3_BUCKET, Key=key)
    except ClientError:
        return False
    return True


def _used(app_db: ModuleType, tenant_id: str) -> Decimal:
    rows = _rows(
        app_db,
        "SELECT used FROM erik_quota_usage WHERE tenant_id = :t AND metric = 'storage_bytes' "
        "AND period_start = :p",
        t=tenant_id,
        p=STORAGE_PERIOD,
    )
    return Decimal(rows[0]["used"]) if rows else Decimal(0)


def _seed_used(app_db: ModuleType, tenant_id: str, used: Decimal | int) -> None:
    with app_db.engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO erik_quota_usage (tenant_id, metric, period_start, used) "
                "VALUES (:t, 'storage_bytes', :p, :u) "
                "ON CONFLICT (tenant_id, metric, period_start) "
                "DO UPDATE SET used = EXCLUDED.used"
            ),
            {"t": tenant_id, "p": STORAGE_PERIOD, "u": used},
        )


def _set_storage_gb(client: TestClient, hdrs: dict[str, str], storage_gb: int) -> None:
    resp = client.patch(
        "/api/v1/tenants/current",
        json={"settings": {"limits": {"storage_gb": storage_gb}}},
        headers=hdrs,
    )
    assert resp.status_code == 200, resp.text


def _complete_in_thread(
    tenant_id: str, actor_id: str, upload_id: str, results: list[tuple[str, Any]]
) -> None:
    from app.core.db import with_tenant
    from app.modules.v1.asset import _service

    lock = threading.Lock()
    try:
        with with_tenant(tenant_id) as session:
            result = _service.complete_upload(
                session,
                tenant_id=uuid.UUID(tenant_id),
                actor_id=uuid.UUID(actor_id),
                upload_id=uuid.UUID(upload_id),
            )
        entry: tuple[str, Any] = ("ok", result)
    except BaseException as exc:
        entry = ("err", exc)
    with lock:
        results.append(entry)


def _concurrent_completes(
    monkeypatch: pytest.MonkeyPatch,
    tenant_id: str,
    actor_id: str,
    upload_ids: list[str],
) -> list[tuple[str, Any]]:
    barrier = threading.Barrier(len(upload_ids), timeout=15)
    original_head = storage_service.Storage.head

    def _synced_head(self: storage_service.Storage, key: str) -> dict[str, Any] | None:
        meta = original_head(self, key)
        barrier.wait()
        return meta

    monkeypatch.setattr(storage_service.Storage, "head", _synced_head)
    results: list[tuple[str, Any]] = []
    threads = [
        threading.Thread(
            target=_complete_in_thread,
            args=(tenant_id, actor_id, upload_id, results),
        )
        for upload_id in upload_ids
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    assert all(not thread.is_alive() for thread in threads)
    return results


def _rows(app_db: ModuleType, sql: str, **params: Any) -> list[dict[str, Any]]:
    with app_db.engine.connect() as conn:
        return [dict(row) for row in conn.execute(text(sql), params).mappings().all()]


def _row(app_db: ModuleType, upload_id: str) -> dict[str, Any]:
    found = _rows(app_db, "SELECT * FROM erik_upload WHERE id = :id", id=upload_id)
    assert len(found) == 1
    return found[0]


def _quota(app_db: ModuleType, tenant_id: str) -> int:
    rows = _rows(
        app_db,
        "SELECT used FROM erik_quota_usage WHERE tenant_id = :t AND metric = 'storage_bytes' "
        "AND period_start = :p",
        t=tenant_id,
        p=STORAGE_PERIOD,
    )
    return int(rows[0]["used"]) if rows else 0


def _scan_audits(app_db: ModuleType, tenant_id: str) -> list[dict[str, Any]]:
    return _rows(
        app_db,
        "SELECT actor_id, target_id, meta FROM erik_audit_log "
        "WHERE tenant_id = :t AND action = 'upload.scan' ORDER BY id",
        t=tenant_id,
    )


def _moderation_records(app_db: ModuleType, tenant_id: str) -> list[dict[str, Any]]:
    return _rows(
        app_db,
        "SELECT * FROM erik_moderation_record WHERE tenant_id = :t ORDER BY created_at, id",
        t=tenant_id,
    )


def _purge(app_db: ModuleType) -> None:
    with app_db.engine.begin() as conn:
        conn.execute(
            text("DELETE FROM erik_provider WHERE code LIKE :p"), {"p": f"{PROVIDER_PREFIX}%"}
        )
    redis = Redis.from_url(REDIS_DB15, decode_responses=True)
    try:
        keys = list(redis.scan_iter(match="routes:*"))
        if keys:
            redis.delete(*keys)
    finally:
        redis.close()


@pytest.fixture(autouse=True)
def _scan_env(upload_client: TestClient, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    from app.core.config import get_settings

    monkeypatch.setenv("CLAMAV_ENABLED", "false")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def _purge_scan(app_db: ModuleType) -> Iterator[None]:
    _purge(app_db)
    yield
    _purge(app_db)


def _create_upload(
    app_db: ModuleType,
    user_id: str,
    team_id: str,
    data: bytes,
    *,
    declared: str = "image/png",
    purpose: str = "cover",
    filename: str = "hero@example.test.png",
    ext: str = "png",
    status: str = "scanning",
    put: bool = True,
) -> tuple[str, str]:
    upload_id = uuid.uuid4()
    key = f"tenants/{team_id}/{upload_id.hex}.{ext}"
    if put:
        put_object(key, data, declared)
    with app_db.engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO erik_upload (id, tenant_id, storage_key, filename, content_type, "
                "size_bytes, purpose, status, created_by) VALUES "
                "(:id, :t, :k, :f, :ct, :sz, :p, :s, :u)"
            ),
            {
                "id": upload_id,
                "t": team_id,
                "k": key,
                "f": filename,
                "ct": declared,
                "sz": len(data),
                "p": purpose,
                "s": status,
                "u": user_id,
            },
        )
        conn.execute(
            text(
                "INSERT INTO erik_quota_usage (tenant_id, metric, period_start, used) "
                "VALUES (:t, 'storage_bytes', :p, :u) "
                "ON CONFLICT (tenant_id, metric, period_start) "
                "DO UPDATE SET used = erik_quota_usage.used + :u"
            ),
            {"t": team_id, "p": STORAGE_PERIOD, "u": len(data)},
        )
    return str(upload_id), key


def _scan(team_id: str, upload_id: str, scanner: Any = None) -> tuple[str, str | None]:
    from app.core.db import with_tenant
    from app.workers.tasks.upload_scan import scan_upload

    with with_tenant(team_id) as session:
        upload = scan_upload(session, uuid.UUID(upload_id), scanner=scanner)
        return upload.status, upload.reject_reason


def _seed_moderation_route(app_db: ModuleType, tenant_id: str, purpose: str) -> str:
    from app.core.db import with_tenant
    from app.modules.v1.generation.models import (
        ModelPrice,
        ModelRoute,
        Provider,
        ProviderModel,
    )

    tid = uuid.UUID(tenant_id)
    code = f"{PROVIDER_PREFIX}mod-{uuid.uuid4().hex[:8]}"
    with with_tenant(tid) as session:
        provider = Provider(
            code=code,
            name="A2 Moderation",
            adapter="moderation_mock",
            config={"timeout_s": 5},
        )
        session.add(provider)
        session.flush()
        model = ProviderModel(
            provider_id=provider.id,
            model_key="a2-mod",
            display_name="A2 Moderation",
            kind="moderation",
            defaults={},
            capabilities={},
        )
        session.add(model)
        session.flush()
        session.add(
            ModelPrice(
                provider_model_id=model.id,
                unit="request",
                unit_price=Decimal("0"),
                credit_rate=Decimal("0"),
                currency="CNY",
                effective_from=datetime(2020, 1, 1, tzinfo=timezone.utc),
            )
        )
        session.add(
            ModelRoute(
                tenant_id=tid,
                kind="moderation",
                purpose=purpose,
                provider_model_id=model.id,
                params={},
                priority=10,
                enabled=True,
            )
        )
    return code


def _get_object(key: str) -> bytes:
    body = minio().get_object(Bucket=S3_BUCKET, Key=key)["Body"]
    data: bytes = body.read()
    return data
