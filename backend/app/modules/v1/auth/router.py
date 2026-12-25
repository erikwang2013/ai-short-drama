"""Auth HTTP endpoints mounted under /api/v1."""

import ipaddress
import uuid

from fastapi import APIRouter, Depends, Request, Response

from app.core.deps import UserClaims, get_current_user
from app.modules.v1.auth import schemas

router = APIRouter(tags=["auth"])


def _client_ip(request: Request) -> str | None:
    # F10 replaces this with a trusted-proxy aware client_ip(request) helper.
    if request.client is None:
        return None
    try:
        return str(ipaddress.ip_address(request.client.host))
    except ValueError:
        return None


@router.post("/auth/register", response_model=schemas.UserOut, status_code=201)
def register(payload: schemas.RegisterRequest) -> schemas.UserOut:
    from app.modules.v1.auth import service

    return schemas.UserOut.model_validate(
        service.register(payload.email, payload.password, payload.display_name)
    )


@router.post("/auth/login", response_model=schemas.TokenOut)
def login(payload: schemas.LoginRequest, request: Request) -> schemas.TokenOut:
    from app.modules.v1.auth import service

    return service.login(
        payload.email,
        payload.password,
        ip=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )


@router.post("/auth/refresh", response_model=schemas.TokenOut)
def refresh(payload: schemas.RefreshRequest, request: Request) -> schemas.TokenOut:
    from app.modules.v1.auth import service

    return service.refresh(
        payload.refresh_token,
        ip=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )


@router.post("/auth/logout", status_code=204)
def logout(
    payload: schemas.LogoutRequest, claims: UserClaims = Depends(get_current_user)
) -> Response:
    from app.modules.v1.auth import service

    service.logout(claims.user_id, payload.refresh_token)
    return Response(status_code=204)


@router.get("/auth/sessions", response_model=list[schemas.SessionOut])
def list_sessions(
    claims: UserClaims = Depends(get_current_user),
) -> list[schemas.SessionOut]:
    from app.modules.v1.auth import service

    return service.list_sessions(claims.user_id)


@router.delete("/auth/sessions", status_code=204)
def revoke_all_sessions(claims: UserClaims = Depends(get_current_user)) -> Response:
    from app.modules.v1.auth import service

    service.revoke_all_sessions(claims.user_id)
    return Response(status_code=204)


@router.delete("/auth/sessions/{session_id}", status_code=204)
def revoke_session(
    session_id: uuid.UUID, claims: UserClaims = Depends(get_current_user)
) -> Response:
    from app.modules.v1.auth import service

    service.revoke_session(claims.user_id, session_id)
    return Response(status_code=204)


@router.get("/me", response_model=schemas.UserOut)
def me(claims: UserClaims = Depends(get_current_user)) -> schemas.UserOut:
    from app.modules.v1.auth import service

    return service.get_me(claims.user_id)


@router.patch("/me", response_model=schemas.UserOut)
def update_me(
    payload: schemas.UpdateMeRequest, claims: UserClaims = Depends(get_current_user)
) -> schemas.UserOut:
    from app.modules.v1.auth import service

    return service.update_me(claims.user_id, claims.tenant_id, payload.display_name)
