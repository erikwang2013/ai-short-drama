# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Text overlay and ASR caption endpoints (mounted under /api/v1)."""

import uuid
from collections.abc import Callable

from fastapi import APIRouter, Depends, Header, Response

from app.core.errors import AppError
from app.core.permissions import (
    TenantContext,
    get_tenant_context,
    get_tenant_id,
    has_permission,
)
from app.modules.v1.project.episode_router import require_episode_permission
from app.modules.v1.render import overlay_schemas as schemas

router = APIRouter(tags=["overlays"])


def require_overlay_permission(action: str) -> Callable[..., TenantContext]:
    """Permission dependency for `/text-overlays/{id}` (no project id in path)."""

    def dependency(
        id: uuid.UUID, ctx: TenantContext = Depends(get_tenant_context)
    ) -> TenantContext:
        if has_permission(action, tenant_role=ctx.role):
            return ctx
        from app.core.db import with_tenant
        from app.modules.v1.render import overlay_service

        with with_tenant(ctx.tenant_id) as session:
            project_id = overlay_service.overlay_project_id(session, ctx.tenant_id, id)
            if project_id is None:
                raise AppError("NOT_FOUND", "Overlay not found", 404)
            roles = overlay_service.project_roles(session, project_id, ctx.user_id)
        if not has_permission(action, tenant_role=ctx.role, project_roles=roles):
            raise AppError("FORBIDDEN", "Forbidden", 403)
        return ctx

    return dependency


@router.get(
    "/episodes/{id}/text-overlays", response_model=list[schemas.TextOverlayOut]
)
def list_text_overlays(
    id: uuid.UUID,
    tenant_id: uuid.UUID = Depends(get_tenant_id),
) -> list[schemas.TextOverlayOut]:
    from app.core.db import with_tenant
    from app.modules.v1.render import overlay_service

    with with_tenant(tenant_id) as session:
        items = overlay_service.list_overlays(session, tenant_id, id)
        return [schemas.TextOverlayOut.model_validate(item) for item in items]


@router.post(
    "/episodes/{id}/text-overlays",
    response_model=schemas.TextOverlayOut,
    status_code=201,
)
def create_text_overlay(
    id: uuid.UUID,
    payload: schemas.TextOverlayCreate,
    ctx: TenantContext = Depends(require_episode_permission("project:write")),
) -> schemas.TextOverlayOut:
    from app.core.db import with_tenant
    from app.modules.v1.render import overlay_service

    with with_tenant(ctx.tenant_id) as session:
        overlay = overlay_service.create_overlay(
            session,
            tenant_id=ctx.tenant_id,
            episode_id=id,
            payload=payload,
            actor_id=ctx.user_id,
        )
        return schemas.TextOverlayOut.model_validate(overlay)


@router.patch("/text-overlays/{id}", response_model=schemas.TextOverlayOut)
def update_text_overlay(
    id: uuid.UUID,
    payload: schemas.TextOverlayUpdate,
    ctx: TenantContext = Depends(require_overlay_permission("project:write")),
) -> schemas.TextOverlayOut:
    from app.core.db import with_tenant
    from app.modules.v1.render import overlay_service

    fields = payload.model_dump(exclude_unset=True)
    with with_tenant(ctx.tenant_id) as session:
        overlay = overlay_service.update_overlay(
            session,
            tenant_id=ctx.tenant_id,
            overlay_id=id,
            fields=fields,
            actor_id=ctx.user_id,
        )
        return schemas.TextOverlayOut.model_validate(overlay)


@router.delete("/text-overlays/{id}", status_code=204)
def delete_text_overlay(
    id: uuid.UUID,
    ctx: TenantContext = Depends(require_overlay_permission("project:write")),
) -> Response:
    from app.core.db import with_tenant
    from app.modules.v1.render import overlay_service

    with with_tenant(ctx.tenant_id) as session:
        overlay_service.delete_overlay(
            session,
            tenant_id=ctx.tenant_id,
            overlay_id=id,
            actor_id=ctx.user_id,
        )
    return Response(status_code=204)


@router.post(
    "/episodes/{id}/captions/transcribe",
    response_model=schemas.CaptionAcceptedOut,
    status_code=202,
)
def transcribe_episode_captions(
    id: uuid.UUID,
    payload: schemas.CaptionTranscribeRequest,
    idempotency_key: str | None = Header(
        default=None,
        alias="Idempotency-Key",
        max_length=200,
        description=(
            "Optional idempotency key for safe retries; same key and payload "
            "returns the original task, same key with a different payload returns "
            "409 IDEMPOTENCY_CONFLICT."
        ),
    ),
    ctx: TenantContext = Depends(require_episode_permission("project:write")),
) -> schemas.CaptionAcceptedOut:
    from app.core.db import with_tenant
    from app.modules.v1.render import overlay_service
    from app.workers.celery_app import celery_app

    key: str | None = None
    if idempotency_key is not None:
        key = idempotency_key.strip()
        if not key:
            raise AppError("VALIDATION_ERROR", "Idempotency-Key must not be empty", 422)
    with with_tenant(ctx.tenant_id) as session:
        task, created = overlay_service.request_transcribe(
            session,
            tenant_id=ctx.tenant_id,
            episode_id=id,
            upload_id=payload.upload_id,
            language=payload.language,
            replace_existing=payload.replace_existing,
            actor_id=ctx.user_id,
            idempotency_key=key,
        )
        task_id = task.id
        status = task.status
    if created:
        try:
            celery_app.send_task("captions.transcribe", args=[str(task_id)], queue="audio")
        except Exception as exc:
            overlay_service.compensate_enqueue_failure(ctx.tenant_id, task_id)
            raise AppError(
                "CAPTION_ENQUEUE_FAILED", "Failed to enqueue caption transcription", 503
            ) from exc
    return schemas.CaptionAcceptedOut(task_id=task_id, status=status)


@router.get(
    "/episodes/{id}/captions/jobs", response_model=list[schemas.CaptionJobOut]
)
def list_caption_jobs(
    id: uuid.UUID,
    tenant_id: uuid.UUID = Depends(get_tenant_id),
) -> list[schemas.CaptionJobOut]:
    from app.core.db import with_tenant
    from app.modules.v1.render import overlay_service

    with with_tenant(tenant_id) as session:
        jobs = overlay_service.list_caption_jobs(session, tenant_id, id)
        return [schemas.CaptionJobOut.model_validate(job) for job in jobs]


@router.get("/captions/jobs/{task_id}", response_model=schemas.CaptionJobOut)
def get_caption_job(
    task_id: uuid.UUID,
    tenant_id: uuid.UUID = Depends(get_tenant_id),
) -> schemas.CaptionJobOut:
    from app.core.db import with_tenant
    from app.modules.v1.render import overlay_service

    with with_tenant(tenant_id) as session:
        job = overlay_service.get_caption_job(session, tenant_id, task_id)
        return schemas.CaptionJobOut.model_validate(job)
