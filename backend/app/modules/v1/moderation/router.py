# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Moderation queue and manual review endpoints (mounted under /api/v1)."""

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query

from app.core.permissions import TenantContext, require_permission
from app.modules.v1.moderation import schemas

router = APIRouter(tags=["moderation"])


@router.get("/moderation/queue", response_model=list[schemas.ModerationRecordOut])
def list_moderation_queue(
    status: Literal["blocked", "manual_review"] = Query(default="blocked"),
    ctx: TenantContext = Depends(require_permission("project:review")),
) -> list[schemas.ModerationRecordOut]:
    from app.core.db import with_tenant
    from app.modules.v1.moderation import service

    with with_tenant(ctx.tenant_id) as session:
        items = service.list_queue(session, ctx.tenant_id, status)
        return [schemas.ModerationRecordOut.model_validate(item) for item in items]


@router.post("/moderation/{id}/review", response_model=schemas.ModerationRecordOut)
def review_moderation_record(
    id: uuid.UUID,
    payload: schemas.ModerationReviewRequest,
    ctx: TenantContext = Depends(require_permission("project:review")),
) -> schemas.ModerationRecordOut:
    from app.core.db import with_tenant
    from app.modules.v1.moderation import service

    with with_tenant(ctx.tenant_id) as session:
        record = service.review_record(
            session,
            ctx.tenant_id,
            id,
            actor_id=ctx.user_id,
            decision=payload.decision,
            note=payload.note,
        )
        return schemas.ModerationRecordOut.model_validate(record)
