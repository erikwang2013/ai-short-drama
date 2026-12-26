# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Tenant custom model-route chain endpoints."""

import uuid

from fastapi import APIRouter, Depends

from app.core.deps import UserClaims, get_current_user
from app.core.permissions import TenantContext, get_tenant_id, require_permission
from app.modules.v1.generation import schemas

router = APIRouter(tags=["tenant"])


@router.get("/models/catalog", response_model=list[schemas.ModelCatalogItem])
def list_models_catalog(
    kind: schemas.ModelKind | None = None,
    _claims: UserClaims = Depends(get_current_user),
) -> list[schemas.ModelCatalogItem]:
    from app.modules.v1.generation import route_admin

    return route_admin.list_model_catalog(kind)


@router.get("/tenants/current/model-routes", response_model=list[schemas.ModelRouteOut])
def list_tenant_model_routes(
    tenant_id: uuid.UUID = Depends(get_tenant_id),
) -> list[schemas.ModelRouteOut]:
    from app.modules.v1.generation import route_admin

    return route_admin.list_tenant_routes(tenant_id)


@router.put("/tenants/current/model-routes", response_model=list[schemas.ModelRouteOut])
def put_tenant_model_routes(
    payload: schemas.ModelRouteChainPut,
    ctx: TenantContext = Depends(require_permission("tenant:admin")),
) -> list[schemas.ModelRouteOut]:
    from app.modules.v1.generation import route_admin

    return route_admin.set_tenant_routes(ctx.tenant_id, ctx.user_id, payload)
