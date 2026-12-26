# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Upload presign, completion and storage quota service (tenant scoped)."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import NamedTuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import storage as storage_service
from app.core.audit import audit
from app.core.config import get_settings
from app.core.entitlements import resolve_entitlements
from app.core.errors import AppError
from app.modules.v1.asset.models import Upload
from app.modules.v1.asset.schemas import UploadPresignRequest

PURPOSE_CONTENT_TYPES: dict[str, frozenset[str]] = {
    "asset_ref": frozenset({"image/png", "image/jpeg", "image/webp"}),
    "license_doc": frozenset({"application/pdf", "image/png", "image/jpeg"}),
    "cover": frozenset({"image/png", "image/jpeg", "image/webp"}),
    "other": frozenset(
        {"image/png", "image/jpeg", "image/webp", "application/pdf"}
    ),
}
_CONTENT_TYPE_EXT = {
    "image/png": "png",
    "image/jpeg": "jpg",
    "image/webp": "webp",
    "application/pdf": "pdf",
}
_GIB = 1024 * 1024 * 1024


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


def presign_upload(
    session: Session,
    *,
    tenant_id: uuid.UUID,
    actor_id: uuid.UUID,
    payload: UploadPresignRequest,
) -> dict[str, object]:
    content_type = payload.content_type.strip().lower()
    if content_type not in PURPOSE_CONTENT_TYPES[payload.purpose]:
        raise AppError(
            "VALIDATION_ERROR", "Unsupported content_type for purpose", 422
        )
    limits = resolve_entitlements(session, tenant_id).limits
    if payload.size > _max_upload_bytes(limits.max_upload_mb):
        raise AppError("UPLOAD_TOO_LARGE", "File exceeds maximum upload size", 422)
    if limits.storage_gb >= 0:
        limit_bytes = limits.storage_gb * _GIB
        used = storage_service.storage_used_bytes(session, tenant_id)
        if used + payload.size > limit_bytes:
            raise AppError("QUOTA_EXCEEDED", "Storage quota exceeded", 409)

    key = f"tenants/{tenant_id}/{uuid.uuid4().hex}.{_CONTENT_TYPE_EXT[content_type]}"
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
    upload = session.scalars(
        select(Upload)
        .where(Upload.id == upload_id, Upload.tenant_id == tenant_id)
        .with_for_update()
    ).first()
    if upload is None:
        raise AppError("NOT_FOUND", "Upload not found", 404)
    if upload.status != "pending":
        return CompleteResult(status=upload.status, enqueue_scan=False)

    meta = storage_service.get_storage().head(upload.storage_key)
    if meta is None or meta.get("size") is None:
        raise AppError("UPLOAD_NOT_FOUND", "Uploaded object not found", 422)
    actual_size = int(meta["size"])
    if upload.size_bytes is not None and actual_size > upload.size_bytes:
        raise AppError(
            "UPLOAD_TOO_LARGE", "Uploaded object exceeds declared size", 422
        )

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
