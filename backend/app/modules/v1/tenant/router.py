# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Tenant, membership, invite and plan endpoints (mounted under /api/v1)."""

import uuid

from fastapi import APIRouter, Depends, Request, Response

from app.core.deps import UserClaims, get_current_user
from app.core.middleware import client_ip
from app.core.permissions import TenantContext, get_tenant_id, require_permission
from app.modules.v1.tenant import schemas

router = APIRouter(tags=["tenant"])


@router.post("/tenants", response_model=schemas.TenantOut, status_code=201)
def create_tenant(
    payload: schemas.TenantCreateRequest,
    claims: UserClaims = Depends(get_current_user),
) -> schemas.TenantOut:
    from app.modules.v1.tenant import service

    return service.create_tenant(claims.user_id, payload.name, payload.type)


@router.get("/tenants/current", response_model=schemas.TenantOut)
def get_current_tenant(tenant_id: uuid.UUID = Depends(get_tenant_id)) -> schemas.TenantOut:
    from app.modules.v1.tenant import service

    return service.get_current_tenant(tenant_id)


@router.patch("/tenants/current", response_model=schemas.TenantOut)
def update_current_tenant(
    payload: schemas.TenantUpdateRequest,
    ctx: TenantContext = Depends(require_permission("tenant:admin")),
) -> schemas.TenantOut:
    from app.modules.v1.tenant import service

    updates = payload.model_dump(exclude_unset=True)
    return service.update_current_tenant(
        ctx.tenant_id,
        ctx.user_id,
        name=updates.get("name"),
        settings=updates.get("settings"),
    )


@router.get("/tenants/current/members", response_model=list[schemas.MemberOut])
def list_members(tenant_id: uuid.UUID = Depends(get_tenant_id)) -> list[schemas.MemberOut]:
    from app.modules.v1.tenant import service

    return service.list_members(tenant_id)


@router.post(
    "/tenants/current/members",
    response_model=schemas.MemberInviteOut,
    status_code=201,
)
def invite_member(
    payload: schemas.MemberInviteRequest,
    ctx: TenantContext = Depends(require_permission("tenant:admin")),
) -> schemas.MemberInviteOut:
    from app.modules.v1.tenant import service

    return service.invite_member(ctx.tenant_id, ctx.user_id, payload.email, payload.role)


@router.patch("/tenants/current/members/{user_id}", response_model=schemas.MemberOut)
def update_member_role(
    user_id: uuid.UUID,
    payload: schemas.MemberRoleUpdateRequest,
    ctx: TenantContext = Depends(require_permission("tenant:admin")),
) -> schemas.MemberOut:
    from app.modules.v1.tenant import service

    return service.update_member_role(
        ctx.tenant_id, ctx.user_id, ctx.role, user_id, payload.role
    )


@router.delete("/tenants/current/members/{user_id}", status_code=204)
def remove_member(
    user_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission("tenant:admin")),
) -> Response:
    from app.modules.v1.tenant import service

    service.remove_member(ctx.tenant_id, ctx.user_id, ctx.role, user_id)
    return Response(status_code=204)


@router.post("/invites/{token}/accept", response_model=schemas.InviteAcceptOut)
def accept_invite(
    token: str,
    request: Request,
    claims: UserClaims = Depends(get_current_user),
) -> schemas.InviteAcceptOut:
    from app.modules.v1.tenant import service

    return service.accept_invite(token, claims.user_id, ip=client_ip(request))


@router.get("/plans", response_model=list[schemas.PlanOut])
def list_plans() -> list[schemas.PlanOut]:
    from app.modules.v1.tenant import service

    return service.list_plans()
