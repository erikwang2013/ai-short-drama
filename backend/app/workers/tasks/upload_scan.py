# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Upload scan worker: magic bytes, ClamAV, EXIF strip and media moderation."""

from __future__ import annotations

import logging
import posixpath
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy import text as sa_text
from sqlalchemy.orm import Session

from app.core import storage as storage_service
from app.core.audit import audit
from app.core.db import SessionLocal, with_tenant
from app.core.errors import AppError
from app.core.file_validation import (
    CONTENT_TYPE_EXT,
    IMAGE_CONTENT_TYPES,
    MediaValidationError,
    VirusScanError,
    VirusScanner,
    get_virus_scanner,
    sanitize_image,
    validate_media,
)
from app.modules.v1.asset.models import Upload
from app.modules.v1.moderation import service as moderation_service
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)

SCAN_ACTION = "upload.scan"


def _counted_storage_bytes(upload: Upload) -> int:
    """Bytes currently counted in quota for this upload (complete counts on scanning)."""
    if upload.status != "scanning" or upload.size_bytes is None:
        return 0
    return int(upload.size_bytes)


def _reject(session: Session, upload: Upload, reason: str) -> Upload:
    counted = _counted_storage_bytes(upload)
    deleted = True
    try:
        storage_service.get_storage().delete([upload.storage_key])
    except Exception:
        deleted = False
        logger.warning(
            "failed to delete rejected upload object",
            extra={"upload_id": str(upload.id), "reason": reason},
        )
    if counted and deleted:
        storage_service.add_storage_usage(session, upload.tenant_id, -counted)
    upload.status = "rejected"
    upload.reject_reason = reason
    upload.updated_at = datetime.now(timezone.utc)
    audit(
        session,
        tenant_id=upload.tenant_id,
        actor_id=None,
        action=SCAN_ACTION,
        target_type="upload",
        target_id=upload.id,
        meta={"upload_id": str(upload.id), "status": "rejected", "reason": reason},
    )
    session.flush()
    return upload


def _storage_key_for_type(key: str, content_type: str) -> str:
    stem, current_ext = posixpath.splitext(key)
    ext = CONTENT_TYPE_EXT[content_type]
    if current_ext.lstrip(".").lower() == ext:
        return key
    return f"{stem}.{ext}"


def _adjust_quota(
    session: Session, upload: Upload, stored_size: int, fallback_old_size: int
) -> None:
    if upload.status == "pending":
        delta = stored_size
    else:
        old_size = (
            int(upload.size_bytes) if upload.size_bytes is not None else fallback_old_size
        )
        delta = stored_size - old_size
    if delta:
        storage_service.add_storage_usage(session, upload.tenant_id, delta)


def scan_upload(
    session: Session,
    upload_id: uuid.UUID,
    *,
    scanner: VirusScanner | None = None,
) -> Upload:
    """Scan one upload; leaves ready/rejected rows unchanged so retries are idempotent."""
    upload = session.scalars(
        select(Upload).where(Upload.id == upload_id).with_for_update()
    ).first()
    if upload is None:
        raise AppError("NOT_FOUND", "Upload not found", 404)
    if upload.status not in ("scanning", "pending"):
        return upload

    storage = storage_service.get_storage()
    if storage.head(upload.storage_key) is None:
        return _reject(session, upload, "not_found")
    data = storage.get(upload.storage_key)
    try:
        actual_type = validate_media(
            data, declared=upload.content_type, purpose=upload.purpose
        )
    except MediaValidationError as exc:
        return _reject(session, upload, exc.code)

    active_scanner = scanner if scanner is not None else get_virus_scanner()
    if active_scanner is not None:
        try:
            result = active_scanner.scan(data)
        except (OSError, VirusScanError):
            logger.warning(
                "virus scan unavailable; rejecting upload",
                extra={"upload_id": str(upload.id)},
            )
            return _reject(session, upload, "scan_unavailable")
        if result.infected:
            return _reject(session, upload, "virus")

    if actual_type in IMAGE_CONTENT_TYPES:
        try:
            stored = sanitize_image(data, actual_type)
        except MediaValidationError as exc:
            return _reject(session, upload, exc.code)
    else:
        stored = data

    try:
        record = moderation_service.guard_media(
            session,
            tenant_id=upload.tenant_id,
            project_id=None,
            target_type="asset_image",
            target_id=upload.id,
            data=stored,
            content_type=actual_type,
            direction="input",
        )
    except AppError as exc:
        if exc.code == "MODERATION_FAILED":
            return _reject(session, upload, "moderation_failed")
        raise
    if record.status != "passed":
        return _reject(session, upload, "moderation")

    target_key = _storage_key_for_type(upload.storage_key, actual_type)
    if target_key != upload.storage_key:
        if stored == data:
            storage.copy(upload.storage_key, target_key, actual_type)
        else:
            storage.put(target_key, stored, actual_type)
        storage.delete([upload.storage_key])
        upload.storage_key = target_key
    elif stored != data or actual_type != upload.content_type:
        storage.put(upload.storage_key, stored, actual_type)
    _adjust_quota(session, upload, len(stored), len(data))
    upload.content_type = actual_type
    upload.size_bytes = len(stored)
    upload.status = "ready"
    upload.reject_reason = None
    upload.updated_at = datetime.now(timezone.utc)
    audit(
        session,
        tenant_id=upload.tenant_id,
        actor_id=None,
        action=SCAN_ACTION,
        target_type="upload",
        target_id=upload.id,
        meta={"upload_id": str(upload.id), "status": "ready"},
    )
    session.flush()
    return upload


def reject_abandoned_uploads(
    session: Session, tenant_id: uuid.UUID, *, cutoff: datetime
) -> int:
    """Reject and delete pending/scanning uploads created before cutoff."""
    rows = list(
        session.scalars(
            select(Upload)
            .where(
                Upload.tenant_id == tenant_id,
                Upload.status.in_(("pending", "scanning")),
                Upload.created_at < cutoff,
            )
            .with_for_update(skip_locked=True)
        ).all()
    )
    count = 0
    for upload in rows:
        if upload.status not in ("pending", "scanning"):
            continue
        _reject(session, upload, "expired")
        count += 1
    return count


def _task_tenant(upload_id: uuid.UUID) -> uuid.UUID | None:
    with SessionLocal() as session:
        tenant_id: uuid.UUID | None = session.scalar(
            sa_text("SELECT tenant_id FROM erik_upload WHERE id = :id"), {"id": upload_id}
        )
    return tenant_id


def _contain_failure(tenant_id: uuid.UUID, upload_id: uuid.UUID, exc: Exception) -> None:
    logger.exception("upload scan task failed", extra={"upload_id": str(upload_id)})
    with with_tenant(tenant_id) as session:
        upload = session.scalars(
            select(Upload).where(Upload.id == upload_id).with_for_update()
        ).first()
        if upload is None or upload.status not in ("scanning", "pending"):
            return
        _reject(session, upload, "scan_error")


@celery_app.task(name="upload.scan")  # type: ignore[untyped-decorator]
def scan_upload_task(upload_id: str) -> None:
    parsed = uuid.UUID(str(upload_id))
    tenant_id = _task_tenant(parsed)
    if tenant_id is None:
        logger.warning("upload scan task not found", extra={"upload_id": str(parsed)})
        return
    try:
        with with_tenant(tenant_id) as session:
            scan_upload(session, parsed)
    except Exception as exc:
        # The upload row was committed by the API before enqueueing; contain failures
        # in a fresh transaction so the row is rejected instead of left scanning.
        _contain_failure(tenant_id, parsed, exc)
