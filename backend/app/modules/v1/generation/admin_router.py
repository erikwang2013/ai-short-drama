# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Platform-admin CRUD endpoints for providers, provider models and prices."""

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query, Response

from app.core.deps import UserClaims
from app.core.permissions import require_platform_admin
from app.modules.v1.generation import schemas

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/provider-presets", response_model=list[schemas.ProviderPresetOut])
def list_provider_presets(
    _claims: UserClaims = Depends(require_platform_admin),
) -> list[schemas.ProviderPresetOut]:
    from app.providers.adapters.presets import PROVIDER_PRESETS

    return [schemas.ProviderPresetOut.model_validate(item) for item in PROVIDER_PRESETS]


@router.get("/providers", response_model=list[schemas.ProviderOut])
def list_providers(
    _claims: UserClaims = Depends(require_platform_admin),
) -> list[schemas.ProviderOut]:
    from app.modules.v1.generation import service

    return service.list_providers()


@router.post("/providers", response_model=schemas.ProviderOut, status_code=201)
def create_provider(
    payload: schemas.ProviderCreate,
    claims: UserClaims = Depends(require_platform_admin),
) -> schemas.ProviderOut:
    from app.modules.v1.generation import service

    return service.create_provider(claims.tenant_id, claims.user_id, payload)


@router.patch("/providers/{provider_id}", response_model=schemas.ProviderOut)
def update_provider(
    provider_id: uuid.UUID,
    payload: schemas.ProviderUpdate,
    claims: UserClaims = Depends(require_platform_admin),
) -> schemas.ProviderOut:
    from app.modules.v1.generation import service

    return service.update_provider(
        claims.tenant_id, claims.user_id, provider_id, payload
    )


@router.post("/providers/{provider_id}/test")
def test_provider(
    provider_id: uuid.UUID,
    claims: UserClaims = Depends(require_platform_admin),
) -> dict[str, Any]:
    from app.modules.v1.generation import service

    return service.test_provider(claims.tenant_id, claims.user_id, provider_id)


@router.get(
    "/providers/{provider_id}/models",
    response_model=list[schemas.ProviderModelOut],
)
def list_provider_models(
    provider_id: uuid.UUID,
    _claims: UserClaims = Depends(require_platform_admin),
) -> list[schemas.ProviderModelOut]:
    from app.modules.v1.generation import service

    return service.list_provider_models(provider_id)


@router.post(
    "/providers/{provider_id}/models",
    response_model=schemas.ProviderModelOut,
    status_code=201,
)
def create_provider_model(
    provider_id: uuid.UUID,
    payload: schemas.ProviderModelCreate,
    claims: UserClaims = Depends(require_platform_admin),
) -> schemas.ProviderModelOut:
    from app.modules.v1.generation import service

    return service.create_provider_model(
        claims.tenant_id, claims.user_id, provider_id, payload
    )


@router.patch("/provider-models/{model_id}", response_model=schemas.ProviderModelOut)
def update_provider_model(
    model_id: uuid.UUID,
    payload: schemas.ProviderModelUpdate,
    claims: UserClaims = Depends(require_platform_admin),
) -> schemas.ProviderModelOut:
    from app.modules.v1.generation import service

    return service.update_provider_model(
        claims.tenant_id, claims.user_id, model_id, payload
    )


@router.get("/model-prices", response_model=list[schemas.ModelPriceOut])
def list_model_prices(
    provider_model_id: uuid.UUID | None = None,
    _claims: UserClaims = Depends(require_platform_admin),
) -> list[schemas.ModelPriceOut]:
    from app.modules.v1.generation import service

    return service.list_model_prices(provider_model_id)


@router.post("/model-prices", response_model=schemas.ModelPriceOut, status_code=201)
def create_model_price(
    payload: schemas.ModelPriceCreate,
    claims: UserClaims = Depends(require_platform_admin),
) -> schemas.ModelPriceOut:
    from app.modules.v1.generation import service

    return service.create_model_price(claims.tenant_id, claims.user_id, payload)


@router.patch("/model-prices/{price_id}", response_model=schemas.ModelPriceOut)
def update_model_price(
    price_id: uuid.UUID,
    payload: schemas.ModelPriceUpdate,
    claims: UserClaims = Depends(require_platform_admin),
) -> schemas.ModelPriceOut:
    from app.modules.v1.generation import service

    return service.update_model_price(claims.tenant_id, claims.user_id, price_id, payload)


@router.get("/credentials", response_model=list[schemas.CredentialMasked])
def list_platform_credentials(
    _claims: UserClaims = Depends(require_platform_admin),
) -> list[schemas.CredentialMasked]:
    from app.modules.v1.generation import credential_service

    return [
        schemas.CredentialMasked.model_validate(item)
        for item in credential_service.list_platform_credentials()
    ]


@router.post("/credentials", response_model=schemas.CredentialMasked, status_code=201)
def create_platform_credential(
    payload: schemas.CredentialCreate,
    claims: UserClaims = Depends(require_platform_admin),
) -> schemas.CredentialMasked:
    from app.modules.v1.generation import credential_service

    return schemas.CredentialMasked.model_validate(
        credential_service.create_platform_credential(
            claims.tenant_id, claims.user_id, payload
        )
    )


@router.delete("/credentials/{credential_id}", status_code=204)
def revoke_platform_credential(
    credential_id: uuid.UUID,
    claims: UserClaims = Depends(require_platform_admin),
) -> Response:
    from app.modules.v1.generation import credential_service

    credential_service.revoke_platform_credential(
        claims.tenant_id, claims.user_id, credential_id
    )
    return Response(status_code=204)


@router.get("/model-routes", response_model=list[schemas.ModelRouteOut])
def list_model_routes(
    _claims: UserClaims = Depends(require_platform_admin),
) -> list[schemas.ModelRouteOut]:
    from app.modules.v1.generation import route_admin

    return route_admin.list_model_routes()


@router.get("/model-routes/preview")
def preview_model_routes(
    kind: schemas.ModelKind,
    purpose: str = Query(min_length=1, max_length=100),
    tenant_id: uuid.UUID | None = None,
    _claims: UserClaims = Depends(require_platform_admin),
) -> list[dict[str, Any]]:
    from app.core.db import SessionLocal
    from app.modules.v1.generation import route_resolver

    with SessionLocal() as session:
        return route_resolver.preview_route(session, tenant_id, kind, purpose)


@router.post("/model-routes", response_model=schemas.ModelRouteOut, status_code=201)
def create_model_route(
    payload: schemas.ModelRouteCreate,
    claims: UserClaims = Depends(require_platform_admin),
) -> schemas.ModelRouteOut:
    from app.modules.v1.generation import route_admin

    return route_admin.create_model_route(claims.tenant_id, claims.user_id, payload)


@router.patch("/model-routes/{route_id}", response_model=schemas.ModelRouteOut)
def update_model_route(
    route_id: uuid.UUID,
    payload: schemas.ModelRouteUpdate,
    claims: UserClaims = Depends(require_platform_admin),
) -> schemas.ModelRouteOut:
    from app.modules.v1.generation import route_admin

    return route_admin.update_model_route(
        claims.tenant_id, claims.user_id, route_id, payload
    )


@router.delete("/model-routes/{route_id}", status_code=204)
def delete_model_route(
    route_id: uuid.UUID,
    claims: UserClaims = Depends(require_platform_admin),
) -> Response:
    from app.modules.v1.generation import route_admin

    route_admin.delete_model_route(claims.tenant_id, claims.user_id, route_id)
    return Response(status_code=204)
