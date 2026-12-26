# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Project, project member and trash endpoints (mounted under /api/v1)."""

import uuid

from fastapi import APIRouter, Depends, Query, Response

from app.core.permissions import TenantContext, get_tenant_id, require_permission
from app.modules.v1.project import schemas

router = APIRouter(tags=["project"])


@router.get("/projects", response_model=schemas.ProjectListOut)
def list_projects(
    q: str | None = None,
    status: schemas.ProjectStatus | None = None,
    cursor: str | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    tenant_id: uuid.UUID = Depends(get_tenant_id),
) -> schemas.ProjectListOut:
    from app.core.db import with_tenant
    from app.modules.v1.project import _service

    with with_tenant(tenant_id) as session:
        items, next_cursor = _service.list_projects(
            session, tenant_id, q=q, status=status, cursor=cursor, limit=limit
        )
        return schemas.ProjectListOut(
            items=[schemas.ProjectOut.model_validate(item) for item in items],
            next_cursor=next_cursor,
        )


@router.post("/projects", response_model=schemas.ProjectOut, status_code=201)
def create_project(
    payload: schemas.ProjectCreateRequest,
    ctx: TenantContext = Depends(require_permission("project:manage")),
) -> schemas.ProjectOut:
    from app.core.db import with_tenant
    from app.modules.v1.project import _service

    with with_tenant(ctx.tenant_id) as session:
        created = _service.create_project(
            session,
            ctx.tenant_id,
            name=payload.name,
            description=payload.description,
            cover_url=payload.cover_url,
            default_style_id=payload.default_style_id,
            budget_credits=payload.budget_credits,
            created_by=ctx.user_id,
        )
        return schemas.ProjectOut.model_validate(created)


@router.get("/projects/{id}", response_model=schemas.ProjectOut)
def get_project(
    id: uuid.UUID,
    tenant_id: uuid.UUID = Depends(get_tenant_id),
) -> schemas.ProjectOut:
    from app.core.db import with_tenant
    from app.modules.v1.project import _service

    with with_tenant(tenant_id) as session:
        found = _service.get_project(session, tenant_id, id)
        return schemas.ProjectOut.model_validate(found)


@router.patch("/projects/{id}", response_model=schemas.ProjectOut)
def update_project(
    id: uuid.UUID,
    payload: schemas.ProjectUpdateRequest,
    ctx: TenantContext = Depends(require_permission("project:write", project_param="id")),
) -> schemas.ProjectOut:
    # If-Match is accepted and ignored: projects carry no rev (API spec).
    from app.core.db import with_tenant
    from app.modules.v1.project import _service

    fields = payload.model_dump(exclude_unset=True)
    with with_tenant(ctx.tenant_id) as session:
        updated = _service.update_project(session, ctx.tenant_id, id, fields, ctx.user_id)
        return schemas.ProjectOut.model_validate(updated)


@router.delete("/projects/{id}", status_code=204)
def delete_project(
    id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission("project:manage", project_param="id")),
) -> Response:
    from app.core.db import with_tenant
    from app.modules.v1.project import _service

    with with_tenant(ctx.tenant_id) as session:
        _service.soft_delete_project(session, ctx.tenant_id, id, ctx.user_id)
    return Response(status_code=204)


@router.get("/projects/{id}/members", response_model=list[schemas.ProjectMemberOut])
def list_project_members(
    id: uuid.UUID,
    tenant_id: uuid.UUID = Depends(get_tenant_id),
) -> list[schemas.ProjectMemberOut]:
    from app.core.db import with_tenant
    from app.modules.v1.project import _service

    with with_tenant(tenant_id) as session:
        return _service.list_members(session, tenant_id, id)


@router.post(
    "/projects/{id}/members", response_model=schemas.ProjectMemberOut, status_code=201
)
def add_project_member(
    id: uuid.UUID,
    payload: schemas.ProjectMemberAddRequest,
    ctx: TenantContext = Depends(require_permission("project:manage", project_param="id")),
) -> schemas.ProjectMemberOut:
    from app.core.db import with_tenant
    from app.modules.v1.project import _service

    with with_tenant(ctx.tenant_id) as session:
        return _service.add_member(
            session, ctx.tenant_id, id, payload.user_id, payload.role, ctx.user_id
        )


@router.patch(
    "/projects/{id}/members/{user_id}", response_model=schemas.ProjectMemberOut
)
def update_project_member_role(
    id: uuid.UUID,
    user_id: uuid.UUID,
    payload: schemas.ProjectMemberRoleUpdateRequest,
    ctx: TenantContext = Depends(require_permission("project:manage", project_param="id")),
) -> schemas.ProjectMemberOut:
    from app.core.db import with_tenant
    from app.modules.v1.project import _service

    with with_tenant(ctx.tenant_id) as session:
        return _service.update_member_role(
            session, ctx.tenant_id, id, user_id, payload.role, ctx.user_id
        )


@router.delete("/projects/{id}/members/{user_id}", status_code=204)
def remove_project_member(
    id: uuid.UUID,
    user_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission("project:manage", project_param="id")),
) -> Response:
    from app.core.db import with_tenant
    from app.modules.v1.project import _service

    with with_tenant(ctx.tenant_id) as session:
        _service.remove_member(session, ctx.tenant_id, id, user_id, ctx.user_id)
    return Response(status_code=204)


@router.get("/trash", response_model=list[schemas.TrashItemOut])
def list_trash(
    project_id: uuid.UUID | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    tenant_id: uuid.UUID = Depends(get_tenant_id),
) -> list[schemas.TrashItemOut]:
    from app.core.db import with_tenant
    from app.modules.v1.project import _service

    with with_tenant(tenant_id) as session:
        return _service.list_trash(
            session, tenant_id, project_id=project_id, limit=limit, offset=offset
        )


@router.post("/projects/{id}/restore", response_model=schemas.ProjectOut)
def restore_project(
    id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission("project:manage", project_param="id")),
) -> schemas.ProjectOut:
    from app.core.db import with_tenant
    from app.modules.v1.project import _service

    with with_tenant(ctx.tenant_id) as session:
        restored = _service.restore_project(session, ctx.tenant_id, id, ctx.user_id)
        return schemas.ProjectOut.model_validate(restored)
