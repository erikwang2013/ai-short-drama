# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Auth HTTP endpoints mounted under /api/v1."""

import uuid

from fastapi import APIRouter, Depends, Request, Response

from app.core.deps import UserClaims, get_current_user
from app.core.middleware import client_ip
from app.modules.v1.auth import schemas

router = APIRouter(tags=["auth"])


@router.post("/auth/register", response_model=schemas.UserOut, status_code=201)
def register(payload: schemas.RegisterRequest, request: Request) -> schemas.UserOut:
    from app.modules.v1.auth import service

    return schemas.UserOut.model_validate(
        service.register(
            payload.email,
            payload.password,
            payload.display_name,
            admin_bootstrap_token=request.headers.get("x-admin-bootstrap-token"),
            ip=client_ip(request),
        )
    )


@router.post("/auth/login", response_model=schemas.TokenOut)
def login(payload: schemas.LoginRequest, request: Request) -> schemas.TokenOut:
    from app.modules.v1.auth import service

    return service.login(
        payload.email,
        payload.password,
        ip=client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )


@router.post("/auth/refresh", response_model=schemas.TokenOut)
def refresh(payload: schemas.RefreshRequest, request: Request) -> schemas.TokenOut:
    from app.modules.v1.auth import service

    return service.refresh(
        payload.refresh_token,
        ip=client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )


@router.post("/auth/logout", status_code=204)
def logout(
    payload: schemas.LogoutRequest,
    request: Request,
    claims: UserClaims = Depends(get_current_user),
) -> Response:
    from app.modules.v1.auth import service

    tenant_id = claims.tenant_id
    header = request.headers.get("x-tenant-id")
    if header is not None:
        try:
            tenant_id = uuid.UUID(header.strip())
        except ValueError:
            pass  # Logout must revoke the session even with a bad tenant header.
    service.logout(claims.user_id, payload.refresh_token, tenant_id=tenant_id)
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

    service.revoke_all_sessions(claims.user_id, claims.tenant_id)
    return Response(status_code=204)


@router.delete("/auth/sessions/{session_id}", status_code=204)
def revoke_session(
    session_id: uuid.UUID, claims: UserClaims = Depends(get_current_user)
) -> Response:
    from app.modules.v1.auth import service

    service.revoke_session(claims.user_id, session_id, claims.tenant_id)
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


@router.post("/auth/verify-email", response_model=schemas.MessageOut)
def verify_email(
    payload: schemas.VerifyEmailRequest, request: Request
) -> schemas.MessageOut:
    from app.modules.v1.auth import email_flows

    email_flows.verify_email(payload.token, ip=client_ip(request))
    return schemas.MessageOut(message="Email verified")


@router.post("/auth/verify-email/resend", response_model=schemas.MessageOut)
def resend_verification(
    request: Request, claims: UserClaims = Depends(get_current_user)
) -> schemas.MessageOut:
    from app.modules.v1.auth import email_flows

    email_flows.resend_verification(
        claims.user_id, claims.tenant_id, ip=client_ip(request)
    )
    return schemas.MessageOut(message="Verification email sent")


@router.post("/auth/verify-email/bootstrap", response_model=schemas.MessageOut)
def bootstrap_verify_admin(
    request: Request, claims: UserClaims = Depends(get_current_user)
) -> schemas.MessageOut:
    from app.modules.v1.auth import service

    service.verify_admin_bootstrap(
        claims.user_id,
        claims.tenant_id,
        request.headers.get("x-admin-bootstrap-token"),
    )
    return schemas.MessageOut(message="Email verified")


@router.post("/auth/forgot-password", response_model=schemas.MessageOut)
def forgot_password(
    payload: schemas.ForgotPasswordRequest, request: Request
) -> schemas.MessageOut:
    from app.modules.v1.auth import email_flows

    email_flows.forgot_password(payload.email, ip=client_ip(request))
    return schemas.MessageOut(
        message="If the email is registered, a password reset link has been sent"
    )


@router.post("/auth/reset-password", response_model=schemas.MessageOut)
def reset_password(
    payload: schemas.ResetPasswordRequest, request: Request
) -> schemas.MessageOut:
    from app.modules.v1.auth import email_flows

    email_flows.reset_password(payload.token, payload.new_password, ip=client_ip(request))
    return schemas.MessageOut(message="Password has been reset")


@router.post("/me/password", response_model=schemas.MessageOut)
def change_password(
    payload: schemas.ChangePasswordRequest,
    claims: UserClaims = Depends(get_current_user),
) -> schemas.MessageOut:
    from app.modules.v1.auth import email_flows

    email_flows.change_password(
        claims.user_id, claims.tenant_id, payload.current_password, payload.new_password
    )
    return schemas.MessageOut(message="Password changed")


@router.post("/me/email-change", response_model=schemas.MessageOut)
def request_email_change(
    payload: schemas.EmailChangeRequest,
    claims: UserClaims = Depends(get_current_user),
) -> schemas.MessageOut:
    from app.modules.v1.auth import email_flows

    email_flows.request_email_change(
        claims.user_id,
        claims.tenant_id,
        payload.current_password,
        payload.new_email,
    )
    return schemas.MessageOut(message="Confirmation email sent to new address")


@router.post("/me/email-change/confirm", response_model=schemas.MessageOut)
def confirm_email_change(
    payload: schemas.EmailChangeConfirmRequest, request: Request
) -> schemas.MessageOut:
    from app.modules.v1.auth import email_flows

    email_flows.confirm_email_change(payload.token, ip=client_ip(request))
    return schemas.MessageOut(message="Email changed")
