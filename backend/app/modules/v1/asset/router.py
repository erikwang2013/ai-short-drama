# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Upload presign, completion and status endpoints (mounted under /api/v1)."""

import uuid

from fastapi import APIRouter, Depends

from app.core.permissions import (
    TenantContext,
    get_tenant_context,
    require_permission,
)
from app.modules.v1.asset import schemas

router = APIRouter(tags=["uploads"])


@router.post(
    "/uploads/presign", response_model=schemas.UploadPresignOut, status_code=201
)
def presign_upload(
    payload: schemas.UploadPresignRequest,
    ctx: TenantContext = Depends(require_permission("project:write")),
) -> schemas.UploadPresignOut:
    from app.core.db import with_tenant
    from app.modules.v1.asset import _service

    with with_tenant(ctx.tenant_id) as session:
        result = _service.presign_upload(
            session,
            tenant_id=ctx.tenant_id,
            actor_id=ctx.user_id,
            payload=payload,
        )
    return schemas.UploadPresignOut.model_validate(result)


@router.post("/uploads/{id}/complete", response_model=schemas.UploadCompleteOut)
def complete_upload(
    id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission("project:write")),
) -> schemas.UploadCompleteOut:
    from app.core.db import with_tenant
    from app.core.errors import AppError
    from app.modules.v1.asset import _service

    with with_tenant(ctx.tenant_id) as session:
        result = _service.complete_upload(
            session,
            tenant_id=ctx.tenant_id,
            actor_id=ctx.user_id,
            upload_id=id,
        )
    if result.enqueue_scan:
        try:
            _service.enqueue_upload_scan(id)
        except Exception as exc:
            with with_tenant(ctx.tenant_id) as session:
                _service.compensate_enqueue_failure(
                    session, tenant_id=ctx.tenant_id, upload_id=id
                )
            raise AppError(
                "SCAN_ENQUEUE_FAILED", "Failed to enqueue upload scan", 503
            ) from exc
    return schemas.UploadCompleteOut(status=result.status)


@router.get("/uploads/{id}", response_model=schemas.UploadOut)
def get_upload(
    id: uuid.UUID,
    ctx: TenantContext = Depends(get_tenant_context),
) -> schemas.UploadOut:
    from app.core.db import with_tenant
    from app.modules.v1.asset import _service

    with with_tenant(ctx.tenant_id) as session:
        upload = _service.get_upload(
            session, tenant_id=ctx.tenant_id, upload_id=id
        )
        return schemas.UploadOut.model_validate(upload)
