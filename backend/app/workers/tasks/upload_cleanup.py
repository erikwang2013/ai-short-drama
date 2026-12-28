# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Periodic cleanup of abandoned pending/scanning uploads."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from app.core.config import get_settings
from app.core.db import SessionLocal, with_tenant
from app.workers.celery_app import celery_app
from app.workers.tasks.upload_scan import reject_abandoned_uploads

logger = logging.getLogger(__name__)


@celery_app.task(name="upload.cleanup_pending")  # type: ignore[untyped-decorator]
def cleanup_pending_uploads() -> int:
    ttl_s = max(1, int(get_settings().UPLOAD_PENDING_TTL_S))
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=ttl_s)
    with SessionLocal() as session:
        tenant_ids = [
            row[0]
            for row in session.execute(
                text(
                    "SELECT DISTINCT tenant_id FROM erik_upload "
                    "WHERE status IN ('pending', 'scanning') AND created_at < :cutoff"
                ),
                {"cutoff": cutoff},
            ).all()
        ]
    removed = 0
    for tenant_id in tenant_ids:
        try:
            with with_tenant(tenant_id) as session:
                removed += reject_abandoned_uploads(session, tenant_id, cutoff=cutoff)
        except Exception:
            logger.exception(
                "upload cleanup failed", extra={"tenant_id": str(tenant_id)}
            )
    return removed
