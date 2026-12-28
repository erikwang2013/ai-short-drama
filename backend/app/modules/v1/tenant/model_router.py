# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Tenant BYOK provider credential endpoints (secret write-only)."""

import uuid

from fastapi import APIRouter, Depends, Response

from app.core.permissions import TenantContext, get_tenant_id, require_permission
from app.modules.v1.generation import schemas

router = APIRouter(tags=["tenant"])


@router.get(
    "/tenants/current/provider-credentials",
    response_model=list[schemas.CredentialMasked],
)
def list_provider_credentials(
    tenant_id: uuid.UUID = Depends(get_tenant_id),
) -> list[schemas.CredentialMasked]:
    from app.modules.v1.generation import credential_service

    return [
        schemas.CredentialMasked.model_validate(item)
        for item in credential_service.list_tenant_credentials(tenant_id)
    ]


@router.post(
    "/tenants/current/provider-credentials",
    response_model=schemas.CredentialMasked,
    status_code=201,
)
def create_provider_credential(
    payload: schemas.CredentialCreate,
    ctx: TenantContext = Depends(require_permission("tenant:admin")),
) -> schemas.CredentialMasked:
    from app.modules.v1.generation import credential_service

    return schemas.CredentialMasked.model_validate(
        credential_service.create_tenant_credential(
            ctx.tenant_id, ctx.user_id, payload
        )
    )


@router.delete("/tenants/current/provider-credentials/{credential_id}", status_code=204)
def revoke_provider_credential(
    credential_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission("tenant:admin")),
) -> Response:
    from app.modules.v1.generation import credential_service

    credential_service.revoke_tenant_credential(
        ctx.tenant_id, ctx.user_id, credential_id
    )
    return Response(status_code=204)
