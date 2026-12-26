# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Platform feature switch admin and tenant read endpoints (mounted under /api/v1)."""

import uuid

from fastapi import APIRouter, Depends

from app.core.deps import UserClaims
from app.core.permissions import get_tenant_id, require_platform_admin
from app.modules.v1.system import schemas

router = APIRouter(tags=["system"])


@router.get("/admin/switches", response_model=list[schemas.SwitchOut])
def list_feature_switches(
    _claims: UserClaims = Depends(require_platform_admin),
) -> list[schemas.SwitchOut]:
    from app.modules.v1.system import service

    return [schemas.SwitchOut.model_validate(item) for item in service.list_switches()]


@router.patch("/admin/switches/{key}", response_model=schemas.SwitchOut)
def update_feature_switch(
    key: str,
    payload: schemas.SwitchUpdate,
    claims: UserClaims = Depends(require_platform_admin),
) -> schemas.SwitchOut:
    from app.modules.v1.system import service

    state = service.update_switch(
        key=key,
        enabled=payload.enabled,
        reason=payload.reason,
        tenant_id=claims.tenant_id,
        actor_id=claims.user_id,
    )
    return schemas.SwitchOut.model_validate(state)


@router.get("/system/switches", response_model=schemas.TenantSwitchesOut)
def get_tenant_switches(
    tenant_id: uuid.UUID = Depends(get_tenant_id),
) -> schemas.TenantSwitchesOut:
    from app.modules.v1.system import service

    return schemas.TenantSwitchesOut(switches=service.tenant_switches(tenant_id))
