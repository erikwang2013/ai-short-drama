# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Script structuring endpoints: request, structured edit, confirm (/api/v1)."""

import uuid

from fastapi import APIRouter, Depends, Header

from app.core.errors import AppError
from app.core.permissions import TenantContext
from app.modules.v1.project.episode_router import require_episode_permission
from app.modules.v1.script import schemas
from app.modules.v1.storyboard import schemas as storyboard_schemas

router = APIRouter(tags=["script"])


@router.post(
    "/episodes/{id}/script/structure",
    response_model=schemas.StructureAcceptedOut,
    status_code=202,
    summary="Request async script structuring",
    response_description="Structuring task accepted",
    responses={
        202: {
            "description": (
                "Structuring task accepted; replaying the same Idempotency-Key with "
                "the same payload returns the original task_id."
            )
        },
        409: {
            "description": (
                "STATE_CONFLICT when the script is not ready, NO_ROUTE when no LLM "
                "route exists, or IDEMPOTENCY_CONFLICT when the key is reused with "
                "a different payload."
            )
        },
    },
)
def structure_script(
    id: uuid.UUID,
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
) -> schemas.StructureAcceptedOut:
    from app.core.db import with_tenant
    from app.modules.v1.script import _service
    from app.workers.celery_app import celery_app

    key: str | None = None
    if idempotency_key is not None:
        key = idempotency_key.strip()
        if not key:
            raise AppError("VALIDATION_ERROR", "Idempotency-Key must not be empty", 422)
    with with_tenant(ctx.tenant_id) as session:
        task_id, created = _service.request_structure(
            session,
            tenant_id=ctx.tenant_id,
            episode_id=id,
            actor_id=ctx.user_id,
            idempotency_key=key,
        )
    if created:
        try:
            celery_app.send_task(
                "script.structure_episode", args=[str(task_id)], queue="llm"
            )
        except Exception:
            _service.compensate_enqueue_failure(ctx.tenant_id, task_id)
            raise AppError(
                "STRUCTURE_ENQUEUE_FAILED",
                "Failed to enqueue script structuring",
                503,
            ) from None
    return schemas.StructureAcceptedOut(task_id=task_id)


@router.patch(
    "/episodes/{id}/script/structured", response_model=schemas.StructuredScriptOut
)
def update_structured_script(
    id: uuid.UUID,
    payload: schemas.StructuredScript,
    ctx: TenantContext = Depends(require_episode_permission("project:write")),
) -> schemas.StructuredScriptOut:
    from app.core.db import with_tenant
    from app.modules.v1.script import _service

    with with_tenant(ctx.tenant_id) as session:
        script_status = _service.update_structured_script(
            session,
            tenant_id=ctx.tenant_id,
            episode_id=id,
            payload=payload,
            actor_id=ctx.user_id,
        )
    return schemas.StructuredScriptOut(
        structured_script=payload, script_status=script_status
    )


@router.post(
    "/episodes/{id}/script/confirm", response_model=list[storyboard_schemas.SceneOut]
)
def confirm_script(
    id: uuid.UUID,
    ctx: TenantContext = Depends(require_episode_permission("project:write")),
) -> list[storyboard_schemas.SceneOut]:
    from app.core.db import with_tenant
    from app.modules.v1.script import _service

    with with_tenant(ctx.tenant_id) as session:
        scenes = _service.confirm_script(
            session, tenant_id=ctx.tenant_id, episode_id=id, actor_id=ctx.user_id
        )
        return [storyboard_schemas.SceneOut.model_validate(scene) for scene in scenes]
