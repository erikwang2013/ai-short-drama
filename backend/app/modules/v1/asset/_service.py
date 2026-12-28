# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Upload presign, completion and storage quota service (tenant scoped)."""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import NamedTuple

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core import storage as storage_service
from app.core import switches
from app.core.audit import audit
from app.core.config import get_settings
from app.core.entitlements import resolve_entitlements
from app.core.errors import AppError
from app.core.file_validation import CONTENT_TYPE_EXT, PURPOSE_MEDIA_TYPES
from app.modules.v1.asset.models import Upload
from app.modules.v1.asset.schemas import UploadPresignRequest

_GIB = 1024 * 1024 * 1024
logger = logging.getLogger(__name__)


class CompleteResult(NamedTuple):
    status: str
    enqueue_scan: bool


def _max_upload_bytes(max_upload_mb: int) -> int:
    # -1 = unlimited plan limit: fall back to the global default cap.
    default_mb = get_settings().MAX_UPLOAD_MB_DEFAULT
    if max_upload_mb < 0:
        limit_mb = default_mb
    elif default_mb < 0:
        limit_mb = max_upload_mb
    else:
        limit_mb = min(max_upload_mb, default_mb)
    return limit_mb * 1024 * 1024


def _check_storage_quota(
    session: Session, tenant_id: uuid.UUID, storage_gb: int, incoming_bytes: int
) -> None:
    if storage_gb < 0:
        return
    used = storage_service.storage_used_bytes(session, tenant_id)
    limit_bytes = Decimal(storage_gb) * _GIB
    if used + Decimal(incoming_bytes) > limit_bytes:
        raise AppError("QUOTA_EXCEEDED", "Storage quota exceeded", 409)


def _lock_tenant_storage(session: Session, tenant_id: uuid.UUID) -> None:
    # Serialize quota checks/increments per tenant across concurrent completes.
    session.execute(
        text("SELECT id FROM erik_tenant WHERE id = :tid FOR UPDATE"), {"tid": tenant_id}
    )


def _delete_object_quietly(storage: storage_service.Storage, upload: Upload) -> None:
    try:
        storage.delete([upload.storage_key])
    except Exception:
        logger.warning(
            "failed to delete rejected upload object", extra={"upload_id": str(upload.id)}
        )


def presign_upload(
    session: Session,
    *,
    tenant_id: uuid.UUID,
    actor_id: uuid.UUID,
    payload: UploadPresignRequest,
) -> dict[str, object]:
    switches.assert_enabled(session, "file_upload")
    content_type = payload.content_type.strip().lower()
    if content_type not in PURPOSE_MEDIA_TYPES[payload.purpose]:
        raise AppError(
            "VALIDATION_ERROR", "Unsupported content_type for purpose", 422
        )
    limits = resolve_entitlements(session, tenant_id).limits
    if payload.size > _max_upload_bytes(limits.max_upload_mb):
        raise AppError("UPLOAD_TOO_LARGE", "File exceeds maximum upload size", 422)
    _check_storage_quota(session, tenant_id, limits.storage_gb, payload.size)

    key = f"tenants/{tenant_id}/{uuid.uuid4().hex}.{CONTENT_TYPE_EXT[content_type]}"
    upload = Upload(
        tenant_id=tenant_id,
        storage_key=key,
        filename=payload.filename,
        content_type=content_type,
        size_bytes=payload.size,
        purpose=payload.purpose,
        status="pending",
        created_by=actor_id,
    )
    session.add(upload)
    session.flush()
    audit(
        session,
        tenant_id=tenant_id,
        actor_id=actor_id,
        action="upload.presign",
        target_type="upload",
        target_id=upload.id,
        meta={"purpose": payload.purpose, "size_bytes": payload.size, "status": "pending"},
    )
    storage = storage_service.get_storage()
    if get_settings().S3_PRESIGN_MODE == "put":
        presigned = storage.presign_put(key, content_type, payload.size)
        fields: dict[str, str] = {}
        method = "PUT"
        headers = presigned["headers"]
    else:
        presigned = storage.presign_post(key, content_type, payload.size)
        fields = presigned["fields"]
        method = "POST"
        headers = {}
    return {
        "upload_id": upload.id,
        "upload_url": presigned["url"],
        "fields": fields,
        "method": method,
        "headers": headers,
        "storage_key": key,
        "expires_at": datetime.now(timezone.utc)
        + timedelta(seconds=storage_service.PRESIGN_TTL_S),
    }


def complete_upload(
    session: Session,
    *,
    tenant_id: uuid.UUID,
    actor_id: uuid.UUID,
    upload_id: uuid.UUID,
) -> CompleteResult:
    switches.assert_enabled(session, "file_upload")
    upload = session.scalars(
        select(Upload).where(Upload.id == upload_id, Upload.tenant_id == tenant_id)
    ).first()
    if upload is None:
        raise AppError("NOT_FOUND", "Upload not found", 404)
    if upload.status != "pending":
        return CompleteResult(status=upload.status, enqueue_scan=False)

    # Remote HEAD runs before any row lock so slow S3 calls never hold DB locks.
    storage = storage_service.get_storage()
    meta = storage.head(upload.storage_key)

    _lock_tenant_storage(session, tenant_id)
    upload = session.scalars(
        select(Upload)
        .where(Upload.id == upload_id, Upload.tenant_id == tenant_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).first()
    if upload is None:
        raise AppError("NOT_FOUND", "Upload not found", 404)
    if upload.status != "pending":
        return CompleteResult(status=upload.status, enqueue_scan=False)

    if meta is None or meta.get("size") is None:
        raise AppError("UPLOAD_NOT_FOUND", "Uploaded object not found", 422)
    actual_size = int(meta["size"])
    if upload.size_bytes is not None and actual_size > upload.size_bytes:
        _delete_object_quietly(storage, upload)
        raise AppError(
            "UPLOAD_TOO_LARGE", "Uploaded object exceeds declared size", 422
        )
    limits = resolve_entitlements(session, tenant_id).limits
    _check_storage_quota(session, tenant_id, limits.storage_gb, actual_size)

    upload.size_bytes = actual_size
    upload.status = "scanning"
    upload.updated_at = datetime.now(timezone.utc)
    storage_service.add_storage_usage(session, tenant_id, actual_size)
    audit(
        session,
        tenant_id=tenant_id,
        actor_id=actor_id,
        action="upload.complete",
        target_type="upload",
        target_id=upload.id,
        meta={
            "purpose": upload.purpose,
            "size_bytes": actual_size,
            "status": "scanning",
        },
    )
    return CompleteResult(status="scanning", enqueue_scan=True)


def compensate_enqueue_failure(
    session: Session, *, tenant_id: uuid.UUID, upload_id: uuid.UUID
) -> None:
    """Undo a committed completion so the client can retry after enqueue failure."""
    _lock_tenant_storage(session, tenant_id)
    upload = session.scalars(
        select(Upload)
        .where(Upload.id == upload_id, Upload.tenant_id == tenant_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).first()
    if upload is None or upload.status != "scanning":
        return
    counted = int(upload.size_bytes) if upload.size_bytes is not None else 0
    if counted:
        storage_service.add_storage_usage(session, tenant_id, -counted)
    upload.status = "pending"
    upload.updated_at = datetime.now(timezone.utc)
    session.flush()


def get_upload(
    session: Session, *, tenant_id: uuid.UUID, upload_id: uuid.UUID
) -> Upload:
    upload = session.scalars(
        select(Upload).where(Upload.id == upload_id, Upload.tenant_id == tenant_id)
    ).first()
    if upload is None:
        raise AppError("NOT_FOUND", "Upload not found", 404)
    return upload


def enqueue_upload_scan(upload_id: uuid.UUID) -> None:
    from app.workers.celery_app import celery_app

    celery_app.send_task("upload.scan", args=[str(upload_id)], queue="moderation")
