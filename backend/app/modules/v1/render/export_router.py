# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Video export platform/preset and render job endpoints (mounted under /api/v1)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from fastapi.responses import RedirectResponse

from app.core.errors import AppError
from app.core.permissions import (
    TenantContext,
    get_tenant_context,
    get_tenant_id,
)
from app.modules.v1.project.episode_router import require_episode_permission
from app.modules.v1.render import presets
from app.modules.v1.render.export_schemas import (
    ExportCreate,
    PlatformCategory,
    PlatformOut,
    PresetsOut,
    Region,
    RenderJobOut,
)

router = APIRouter(tags=["render"])


@router.get("/render/platforms", response_model=list[PlatformOut])
def list_platforms(
    region: Region | None = None,
    category: PlatformCategory | None = None,
    tenant_id: uuid.UUID = Depends(get_tenant_id),
) -> list[PlatformOut]:
    platforms = presets.list_platforms(region=region, category=category)
    return [PlatformOut.model_validate(item) for item in platforms]


@router.get("/render/presets", response_model=PresetsOut)
def get_presets(
    tenant_id: uuid.UUID = Depends(get_tenant_id),
) -> PresetsOut:
    return PresetsOut.model_validate(presets.options_payload())


@router.post("/episodes/{id}/exports", response_model=RenderJobOut, status_code=202)
def create_export(
    id: uuid.UUID,
    payload: ExportCreate,
    ctx: TenantContext = Depends(require_episode_permission("project:write")),
) -> RenderJobOut:
    from app.core.db import with_tenant
    from app.modules.v1.render import export_service
    from app.workers.celery_app import celery_app

    with with_tenant(ctx.tenant_id) as session:
        job = export_service.create_export(
            session,
            tenant_id=ctx.tenant_id,
            actor_id=ctx.user_id,
            episode_id=id,
            payload=payload,
        )
        out = RenderJobOut.model_validate(job)
    try:
        celery_app.send_task("render.export", args=[str(out.id)], queue="render")
    except Exception:
        export_service.compensate_enqueue_failure(ctx.tenant_id, out.id, ctx.user_id)
        raise AppError("RENDER_ENQUEUE_FAILED", "Failed to enqueue render job", 503) from None
    return out


@router.get("/episodes/{id}/export-jobs", response_model=list[RenderJobOut])
def list_export_jobs(
    id: uuid.UUID,
    tenant_id: uuid.UUID = Depends(get_tenant_id),
) -> list[RenderJobOut]:
    from app.core.db import with_tenant
    from app.modules.v1.render import export_service

    with with_tenant(tenant_id) as session:
        jobs = export_service.list_export_jobs(session, tenant_id, id)
        return [RenderJobOut.model_validate(job) for job in jobs]


@router.get("/render-jobs/{id}", response_model=RenderJobOut)
def get_render_job(
    id: uuid.UUID,
    tenant_id: uuid.UUID = Depends(get_tenant_id),
) -> RenderJobOut:
    from app.core.db import with_tenant
    from app.modules.v1.render import export_service

    with with_tenant(tenant_id) as session:
        job = export_service.get_export_job(session, tenant_id, id)
        return RenderJobOut.model_validate(job)


@router.get("/render-jobs/{id}/download")
def download_render_job(
    id: uuid.UUID,
    ctx: TenantContext = Depends(get_tenant_context),
) -> RedirectResponse:
    from app.core.audit import audit
    from app.core.db import with_tenant
    from app.core.storage import get_storage
    from app.modules.v1.render import export_service

    with with_tenant(ctx.tenant_id) as session:
        job = export_service.get_export_job(session, ctx.tenant_id, id)
        if job.status != "succeeded" or not job.output_url:
            raise AppError("RENDER_NOT_READY", "Render job output is not ready", 409)
        url = get_storage().presign_get(job.output_url, expires_s=600)
        audit(
            session,
            tenant_id=ctx.tenant_id,
            actor_id=ctx.user_id,
            action="render.download",
            target_type="render_job",
            target_id=job.id,
            meta={"job_id": str(job.id), "episode_id": str(job.episode_id)},
        )
    return RedirectResponse(
        url=url, status_code=302, headers={"Cache-Control": "no-store"}
    )
