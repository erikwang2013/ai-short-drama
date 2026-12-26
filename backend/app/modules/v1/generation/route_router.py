"""Tenant custom model-route chain endpoints."""

import uuid

from fastapi import APIRouter, Depends

from app.core.permissions import TenantContext, get_tenant_id, require_permission
from app.modules.v1.generation import schemas

router = APIRouter(tags=["tenant"])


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
