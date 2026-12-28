# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Scene/shot endpoints: CRUD, lock, reorder, duplicate, batch, dialogues (/api/v1)."""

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
from app.modules.v1.storyboard import schemas

router = APIRouter(tags=["storyboard"])


def require_resource_permission(
    kind: str, action: str, *, deleted: bool = False
) -> Callable[..., TenantContext]:
    """Permission dependency for `/scenes/{id}` and `/shots/{id}` (no project in path)."""
    label = "Scene" if kind == "scene" else "Shot"

    def dependency(
        id: uuid.UUID, ctx: TenantContext = Depends(get_tenant_context)
    ) -> TenantContext:
        if has_permission(action, tenant_role=ctx.role):
            return ctx
        from app.core.db import with_tenant
        from app.modules.v1.storyboard import service

        with with_tenant(ctx.tenant_id) as session:
            project_id = service.project_id_for_resource(
                session, ctx.tenant_id, kind, id, deleted=deleted
            )
            if project_id is None:
                raise AppError("NOT_FOUND", f"{label} not found", 404)
            roles = service.project_roles(session, project_id, ctx.user_id)
        if not has_permission(action, tenant_role=ctx.role, project_roles=roles):
            raise AppError("FORBIDDEN", "Forbidden", 403)
        return ctx

    return dependency


def _parse_if_match(value: str | None) -> int:
    if value is None:
        raise AppError("PRECONDITION_REQUIRED", "If-Match header is required", 428)
    raw = value.strip()
    if len(raw) >= 2 and raw[0] == '"' and raw[-1] == '"':
        raw = raw[1:-1].strip()
    if not (raw.isascii() and raw.isdigit()) or int(raw) < 1:
        raise AppError("VALIDATION_ERROR", "If-Match must be a positive integer rev", 400)
    return int(raw)


@router.get("/episodes/{id}/scenes", response_model=list[schemas.SceneOut])
def list_scenes(
    id: uuid.UUID, tenant_id: uuid.UUID = Depends(get_tenant_id)
) -> list[schemas.SceneOut]:
    from app.core.db import with_tenant
    from app.modules.v1.storyboard import service

    with with_tenant(tenant_id) as session:
        items = service.list_scenes(session, tenant_id, id)
        return [schemas.SceneOut.model_validate(item) for item in items]


@router.patch("/scenes/{id}", response_model=schemas.SceneOut)
def update_scene(
    id: uuid.UUID,
    payload: schemas.SceneUpdateRequest,
    ctx: TenantContext = Depends(require_resource_permission("scene", "project:write")),
) -> schemas.SceneOut:
    from app.core.db import with_tenant
    from app.modules.v1.storyboard import service

    fields = payload.model_dump(exclude_unset=True)
    with with_tenant(ctx.tenant_id) as session:
        scene = service.update_scene(session, ctx.tenant_id, id, fields, ctx.user_id)
        return schemas.SceneOut.model_validate(scene)


@router.delete("/scenes/{id}", status_code=204)
def delete_scene(
    id: uuid.UUID,
    ctx: TenantContext = Depends(require_resource_permission("scene", "project:write")),
) -> Response:
    from app.core.db import with_tenant
    from app.modules.v1.storyboard import service

    with with_tenant(ctx.tenant_id) as session:
        service.soft_delete_scene(session, ctx.tenant_id, id, ctx.user_id)
    return Response(status_code=204)


@router.post("/scenes/{id}/restore", response_model=schemas.SceneOut)
def restore_scene(
    id: uuid.UUID,
    ctx: TenantContext = Depends(
        require_resource_permission("scene", "project:write", deleted=True)
    ),
) -> schemas.SceneOut:
    from app.core.db import with_tenant
    from app.modules.v1.storyboard import service

    with with_tenant(ctx.tenant_id) as session:
        scene = service.restore_scene(session, ctx.tenant_id, id, ctx.user_id)
        return schemas.SceneOut.model_validate(scene)


@router.get("/scenes/{id}/shots", response_model=list[schemas.ShotOut])
def list_shots(
    id: uuid.UUID, tenant_id: uuid.UUID = Depends(get_tenant_id)
) -> list[schemas.ShotOut]:
    from app.core.db import with_tenant
    from app.modules.v1.storyboard import service

    with with_tenant(tenant_id) as session:
        items = service.list_shots(session, tenant_id, id)
        return [schemas.ShotOut.model_validate(item) for item in items]


@router.post("/scenes/{id}/shots", response_model=schemas.ShotOut, status_code=201)
def create_shot(
    id: uuid.UUID,
    payload: schemas.ShotCreateRequest,
    ctx: TenantContext = Depends(require_resource_permission("scene", "project:write")),
) -> schemas.ShotOut:
    from app.core.db import with_tenant
    from app.modules.v1.storyboard import service

    fields = payload.model_dump(exclude_unset=True)
    order_no = fields.pop("order_no", None)
    with with_tenant(ctx.tenant_id) as session:
        scene = service.get_scene(session, ctx.tenant_id, id)
        shot = service.create_shot(
            session,
            ctx.tenant_id,
            scene.episode_id,
            id,
            order_no=order_no,
            actor_id=ctx.user_id,
            **fields,
        )
        return schemas.ShotOut.model_validate(shot)


@router.post("/scenes/{id}/shots/reorder", response_model=list[schemas.ShotOut])
def reorder_shots(
    id: uuid.UUID,
    payload: schemas.ReorderRequest,
    ctx: TenantContext = Depends(require_resource_permission("scene", "project:write")),
) -> list[schemas.ShotOut]:
    from app.core.db import with_tenant
    from app.modules.v1.storyboard import service

    with with_tenant(ctx.tenant_id) as session:
        shots = service.reorder_shots(
            session, ctx.tenant_id, id, payload.shot_ids, ctx.user_id
        )
        return [schemas.ShotOut.model_validate(item) for item in shots]


@router.get("/shots/{id}", response_model=schemas.ShotOut)
def get_shot(
    id: uuid.UUID, tenant_id: uuid.UUID = Depends(get_tenant_id)
) -> schemas.ShotOut:
    from app.core.db import with_tenant
    from app.modules.v1.storyboard import service

    with with_tenant(tenant_id) as session:
        return schemas.ShotOut.model_validate(service.get_shot(session, tenant_id, id))


@router.get("/shots/{id}/dialogues", response_model=list[schemas.DialogueOut])
def list_dialogues(
    id: uuid.UUID, tenant_id: uuid.UUID = Depends(get_tenant_id)
) -> list[schemas.DialogueOut]:
    from app.core.db import with_tenant
    from app.modules.v1.storyboard import dialogue_service

    with with_tenant(tenant_id) as session:
        items = dialogue_service.list_dialogues(session, tenant_id, id)
        return [schemas.DialogueOut.model_validate(item) for item in items]


@router.put("/shots/{id}/dialogues", response_model=list[schemas.DialogueOut])
def replace_dialogues(
    id: uuid.UUID,
    payload: schemas.DialoguesReplaceRequest,
    ctx: TenantContext = Depends(require_resource_permission("shot", "project:write")),
) -> list[schemas.DialogueOut]:
    from app.core.db import with_tenant
    from app.modules.v1.storyboard import dialogue_service

    items = [item.model_dump() for item in payload.items]
    with with_tenant(ctx.tenant_id) as session:
        rows = dialogue_service.replace_dialogues(
            session, ctx.tenant_id, id, items, ctx.user_id
        )
        return [schemas.DialogueOut.model_validate(row) for row in rows]


@router.patch("/shots/{id}", response_model=schemas.ShotOut)
def update_shot(
    id: uuid.UUID,
    payload: schemas.ShotUpdateRequest,
    if_match: str | None = Header(default=None, alias="If-Match"),
    ctx: TenantContext = Depends(require_resource_permission("shot", "project:write")),
) -> schemas.ShotOut:
    from app.core.db import with_tenant
    from app.modules.v1.storyboard import service

    rev = _parse_if_match(if_match)
    fields = payload.model_dump(exclude_unset=True)
    with with_tenant(ctx.tenant_id) as session:
        shot = service.update_shot(
            session, ctx.tenant_id, id, rev, fields, ctx.user_id
        )
        return schemas.ShotOut.model_validate(shot)


@router.delete("/shots/{id}", status_code=204)
def delete_shot(
    id: uuid.UUID,
    ctx: TenantContext = Depends(require_resource_permission("shot", "project:write")),
) -> Response:
    from app.core.db import with_tenant
    from app.modules.v1.storyboard import service

    with with_tenant(ctx.tenant_id) as session:
        service.soft_delete_shot(session, ctx.tenant_id, id, ctx.user_id)
    return Response(status_code=204)


@router.post("/shots/{id}/restore", response_model=schemas.ShotOut)
def restore_shot(
    id: uuid.UUID,
    ctx: TenantContext = Depends(
        require_resource_permission("shot", "project:write", deleted=True)
    ),
) -> schemas.ShotOut:
    from app.core.db import with_tenant
    from app.modules.v1.storyboard import service

    with with_tenant(ctx.tenant_id) as session:
        shot = service.restore_shot(session, ctx.tenant_id, id, ctx.user_id)
        return schemas.ShotOut.model_validate(shot)


@router.post("/shots/{id}/duplicate", response_model=schemas.ShotOut, status_code=201)
def duplicate_shot(
    id: uuid.UUID,
    ctx: TenantContext = Depends(require_resource_permission("shot", "project:write")),
) -> schemas.ShotOut:
    from app.core.db import with_tenant
    from app.modules.v1.storyboard import service

    with with_tenant(ctx.tenant_id) as session:
        shot = service.duplicate_shot(session, ctx.tenant_id, id, ctx.user_id)
        return schemas.ShotOut.model_validate(shot)


@router.post("/shots/{id}/lock", response_model=schemas.ShotOut)
def lock_shot(
    id: uuid.UUID,
    ctx: TenantContext = Depends(require_resource_permission("shot", "project:write")),
) -> schemas.ShotOut:
    from app.core.db import with_tenant
    from app.modules.v1.storyboard import service

    with with_tenant(ctx.tenant_id) as session:
        shot = service.set_shot_locked(session, ctx.tenant_id, id, True, ctx.user_id)
        return schemas.ShotOut.model_validate(shot)


@router.post("/shots/{id}/unlock", response_model=schemas.ShotOut)
def unlock_shot(
    id: uuid.UUID,
    ctx: TenantContext = Depends(require_resource_permission("shot", "project:write")),
) -> schemas.ShotOut:
    from app.core.db import with_tenant
    from app.modules.v1.storyboard import service

    with with_tenant(ctx.tenant_id) as session:
        shot = service.set_shot_locked(session, ctx.tenant_id, id, False, ctx.user_id)
        return schemas.ShotOut.model_validate(shot)


@router.post("/episodes/{id}/shots/batch-update", response_model=list[schemas.ShotOut])
def batch_update_shots(
    id: uuid.UUID,
    payload: schemas.BatchUpdateRequest,
    ctx: TenantContext = Depends(require_episode_permission("project:write")),
) -> list[schemas.ShotOut]:
    from app.core.db import with_tenant
    from app.modules.v1.storyboard import service

    items = [
        {
            "shot_id": item.shot_id,
            "rev": item.rev,
            "fields": item.fields.model_dump(exclude_unset=True),
        }
        for item in payload.items
    ]
    with with_tenant(ctx.tenant_id) as session:
        shots = service.batch_update_shots(session, ctx.tenant_id, id, items, ctx.user_id)
        return [schemas.ShotOut.model_validate(item) for item in shots]


@router.post(
    "/scenes/{id}/storyboard/generate",
    response_model=schemas.StoryboardGenerateOut,
    response_model_exclude_defaults=True,
    responses={
        200: {"description": "Generation skipped because the scene already has shots"},
        202: {
            "model": schemas.StoryboardGenerateOut,
            "description": "Storyboard generation task accepted",
        },
    },
)
def generate_scene_storyboard(
    id: uuid.UUID,
    response: Response,
    payload: schemas.StoryboardGenerateRequest | None = None,
    ctx: TenantContext = Depends(require_resource_permission("scene", "project:write")),
) -> schemas.StoryboardGenerateOut:
    from app.core.db import with_tenant
    from app.modules.v1.storyboard import storyboard_gen
    from app.workers.celery_app import celery_app

    replace = payload.replace if payload is not None else False
    with with_tenant(ctx.tenant_id) as session:
        task_id = storyboard_gen.request_scene_generation(
            session,
            tenant_id=ctx.tenant_id,
            scene_id=id,
            actor_id=ctx.user_id,
            replace=replace,
        )
    if task_id is None:
        return schemas.StoryboardGenerateOut(skipped=True)
    try:
        celery_app.send_task(
            "storyboard.generate_scene", args=[str(task_id)], queue="llm"
        )
    except Exception:
        storyboard_gen.compensate_enqueue_failure(ctx.tenant_id, task_id)
        raise AppError(
            "STORYBOARD_ENQUEUE_FAILED",
            "Failed to enqueue storyboard generation",
            503,
        ) from None
    response.status_code = 202
    return schemas.StoryboardGenerateOut(task_id=task_id)


@router.post(
    "/episodes/{id}/storyboard/generate",
    response_model=schemas.EpisodeStoryboardGenerateOut,
    responses={
        200: {
            "description": (
                "Per-scene storyboard tasks created; scenes with existing shots or "
                "an active task are skipped"
            )
        }
    },
)
def generate_episode_storyboard(
    id: uuid.UUID,
    payload: schemas.StoryboardGenerateRequest | None = None,
    ctx: TenantContext = Depends(require_episode_permission("project:write")),
) -> schemas.EpisodeStoryboardGenerateOut:
    from app.core.db import with_tenant
    from app.modules.v1.storyboard import storyboard_gen
    from app.workers.celery_app import celery_app

    replace = payload.replace if payload is not None else False
    with with_tenant(ctx.tenant_id) as session:
        tasks, skipped = storyboard_gen.request_episode_generation(
            session,
            tenant_id=ctx.tenant_id,
            episode_id=id,
            actor_id=ctx.user_id,
            replace=replace,
        )
    for index, (_scene_id, task_id) in enumerate(tasks):
        try:
            celery_app.send_task(
                "storyboard.generate_scene", args=[str(task_id)], queue="llm"
            )
        except Exception:
            for _remaining_scene, remaining_id in tasks[index:]:
                storyboard_gen.compensate_enqueue_failure(ctx.tenant_id, remaining_id)
            raise AppError(
                "STORYBOARD_ENQUEUE_FAILED",
                "Failed to enqueue storyboard generation",
                503,
            ) from None
    return schemas.EpisodeStoryboardGenerateOut(
        tasks=[
            schemas.SceneStoryboardTaskOut(scene_id=scene_id, task_id=task_id)
            for scene_id, task_id in tasks
        ],
        skipped=skipped,
    )
