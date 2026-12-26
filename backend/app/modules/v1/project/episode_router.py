# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Episode CRUD, script import and restore endpoints (mounted under /api/v1)."""

import uuid
from collections.abc import Callable

from fastapi import APIRouter, Depends, Response

from app.core.errors import AppError
from app.core.permissions import (
    TenantContext,
    get_tenant_context,
    get_tenant_id,
    has_permission,
    require_permission,
)
from app.modules.v1.project import preflight, schemas

router = APIRouter(tags=["episode"])


def require_episode_permission(
    action: str, *, deleted: bool = False
) -> Callable[..., TenantContext]:
    """Permission dependency for `/episodes/{id}` (no project id in path).

    Tenant roles grant directly; otherwise the episode is resolved to its project
    and the caller's project role is unioned in. Missing, cross-tenant or
    soft-deleted rows (and episodes of a soft-deleted project) respond 404.
    """

    def dependency(
        id: uuid.UUID,
        ctx: TenantContext = Depends(get_tenant_context),
    ) -> TenantContext:
        if has_permission(action, tenant_role=ctx.role):
            return ctx
        from app.core.db import with_tenant
        from app.modules.v1.project import _episode_service

        with with_tenant(ctx.tenant_id) as session:
            roles = _episode_service.project_roles_for_episode(
                session, ctx.tenant_id, ctx.user_id, id, deleted=deleted
            )
        if roles is None:
            raise AppError("NOT_FOUND", "Episode not found", 404)
        if not has_permission(action, tenant_role=ctx.role, project_roles=roles):
            raise AppError("FORBIDDEN", "Forbidden", 403)
        return ctx

    return dependency


@router.get("/projects/{id}/episodes", response_model=list[schemas.EpisodeOut])
def list_episodes(
    id: uuid.UUID,
    tenant_id: uuid.UUID = Depends(get_tenant_id),
) -> list[schemas.EpisodeOut]:
    from app.core.db import with_tenant
    from app.modules.v1.project import _episode_service

    with with_tenant(tenant_id) as session:
        items = _episode_service.list_episodes(session, tenant_id, id)
        return [schemas.EpisodeOut.model_validate(item) for item in items]


@router.post(
    "/projects/{id}/episodes", response_model=schemas.EpisodeOut, status_code=201
)
def create_episode(
    id: uuid.UUID,
    payload: schemas.EpisodeCreateRequest,
    ctx: TenantContext = Depends(require_permission("project:write", project_param="id")),
) -> schemas.EpisodeOut:
    from app.core.db import with_tenant
    from app.modules.v1.project import _episode_service

    with with_tenant(ctx.tenant_id) as session:
        created = _episode_service.create_episode(
            session,
            ctx.tenant_id,
            id,
            order_no=payload.order_no,
            title=payload.title,
            summary=payload.summary,
            budget_credits=payload.budget_credits,
            actor_id=ctx.user_id,
        )
        return schemas.EpisodeOut.model_validate(created)


@router.get("/episodes/{id}", response_model=schemas.EpisodeOut)
def get_episode(
    id: uuid.UUID,
    tenant_id: uuid.UUID = Depends(get_tenant_id),
) -> schemas.EpisodeOut:
    from app.core.db import with_tenant
    from app.modules.v1.project import _episode_service

    with with_tenant(tenant_id) as session:
        episode = _episode_service.get_episode(session, tenant_id, id)
        return schemas.EpisodeOut.model_validate(episode)


@router.patch("/episodes/{id}", response_model=schemas.EpisodeOut)
def update_episode(
    id: uuid.UUID,
    payload: schemas.EpisodeUpdateRequest,
    ctx: TenantContext = Depends(require_episode_permission("project:write")),
) -> schemas.EpisodeOut:
    from app.core.db import with_tenant
    from app.modules.v1.project import _episode_service

    fields = payload.model_dump(exclude_unset=True)
    with with_tenant(ctx.tenant_id) as session:
        updated = _episode_service.update_episode(
            session, ctx.tenant_id, id, fields, ctx.user_id
        )
        return schemas.EpisodeOut.model_validate(updated)


@router.delete("/episodes/{id}", status_code=204)
def delete_episode(
    id: uuid.UUID,
    ctx: TenantContext = Depends(require_episode_permission("project:write")),
) -> Response:
    from app.core.db import with_tenant
    from app.modules.v1.project import _episode_service

    with with_tenant(ctx.tenant_id) as session:
        _episode_service.soft_delete_episode(session, ctx.tenant_id, id, ctx.user_id)
    return Response(status_code=204)


@router.post("/episodes/{id}/restore", response_model=schemas.EpisodeOut)
def restore_episode(
    id: uuid.UUID,
    ctx: TenantContext = Depends(require_episode_permission("project:write", deleted=True)),
) -> schemas.EpisodeOut:
    from app.core.db import with_tenant
    from app.modules.v1.project import _episode_service

    with with_tenant(ctx.tenant_id) as session:
        restored = _episode_service.restore_episode(session, ctx.tenant_id, id, ctx.user_id)
        return schemas.EpisodeOut.model_validate(restored)


@router.post("/episodes/{id}/script", response_model=schemas.EpisodeScriptOut)
def import_script(
    id: uuid.UUID,
    payload: schemas.EpisodeScriptImportRequest,
    ctx: TenantContext = Depends(require_episode_permission("project:write")),
) -> schemas.EpisodeScriptOut:
    from app.core.db import with_tenant
    from app.modules.v1.project import _episode_service

    with with_tenant(ctx.tenant_id) as session:
        episode = _episode_service.import_script(
            session, ctx.tenant_id, id, payload.text, ctx.user_id
        )
        return schemas.EpisodeScriptOut.model_validate(episode)


@router.get("/episodes/{id}/script", response_model=schemas.EpisodeScriptOut)
def get_script(
    id: uuid.UUID,
    tenant_id: uuid.UUID = Depends(get_tenant_id),
) -> schemas.EpisodeScriptOut:
    from app.core.db import with_tenant
    from app.modules.v1.project import _episode_service

    with with_tenant(tenant_id) as session:
        episode = _episode_service.get_script(session, tenant_id, id)
        return schemas.EpisodeScriptOut.model_validate(episode)


@router.post("/episodes/{id}/preflight", response_model=preflight.PreflightResult)
def preflight_episode(
    id: uuid.UUID,
    payload: schemas.PreflightRequest,
    tenant_id: uuid.UUID = Depends(get_tenant_id),
) -> preflight.PreflightResult:
    from app.core.db import with_tenant

    with with_tenant(tenant_id) as session:
        return preflight.validate_episode(session, tenant_id, id, payload.action)
