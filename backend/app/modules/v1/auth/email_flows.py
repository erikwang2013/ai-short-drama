# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Email verification, password reset and email change flows."""

import secrets
import uuid

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.db import SessionLocal, with_tenant
from app.core.errors import AppError
from app.core.mail import MailDeliveryError, get_mailer
from app.core.security import hash_password, hash_token, verify_password
from app.modules.v1.auth.emails import (
    render_email_change_confirm,
    render_email_change_notice,
    render_reset_password,
    render_verify_email,
)
from app.modules.v1.auth.models import AppUser, AuthToken, UserSession
from app.modules.v1.auth.service import (
    _enforce_rate_limit,
    _invalid_token,
    _normalize_email,
    _now,
    _primary_tenant_id,
)
from app.modules.v1.auth.tokens import consume_token, invalidate_tokens, issue_token

TOKEN_RATE_LIMIT = 20
TOKEN_RATE_WINDOW_S = 5 * 60
PW_CHECK_MAX_ATTEMPTS = 10
PW_CHECK_WINDOW_S = 15 * 60


def _invalid_email_token() -> AppError:
    return AppError("INVALID_TOKEN", "Invalid or expired token", 400)


def _token_tenant_id(raw_token: str, purpose: str) -> uuid.UUID:
    """Resolve the user's primary tenant for an unused token before with_tenant."""
    with SessionLocal() as session:
        user_id = session.scalar(
            select(AuthToken.user_id).where(
                AuthToken.token_hash == hash_token(raw_token),
                AuthToken.purpose == purpose,
                AuthToken.used_at.is_(None),
                AuthToken.expires_at > _now(),
            )
        )
        if user_id is None:
            raise _invalid_email_token()
        tenant_id = _primary_tenant_id(session, user_id)
    if tenant_id is None:
        raise _invalid_email_token()
    return tenant_id


def _write_audit_in_session(
    session: Session,
    *,
    tenant_id: uuid.UUID,
    user: AppUser,
    action: str,
) -> None:
    audit(
        session,
        tenant_id=tenant_id,
        actor_id=user.id,
        action=action,
        target_type="user",
        target_id=user.id,
        meta={"user_id": str(user.id)},
    )


def _send_mail(to: str, subject: str, html: str) -> None:
    try:
        get_mailer().send(to, subject, html)
    except MailDeliveryError as exc:
        raise AppError("EMAIL_SEND_FAILED", "Failed to send email", 502) from exc


def verify_email(raw_token: str, *, ip: str | None = None) -> None:
    _enforce_rate_limit(
        f"token:verify_email:{ip or 'unknown'}",
        TOKEN_RATE_LIMIT,
        TOKEN_RATE_WINDOW_S,
        "Too many verification attempts",
    )
    tenant_id = _token_tenant_id(raw_token, "verify_email")
    now = _now()
    with with_tenant(tenant_id) as session:
        token = consume_token(raw_token, "verify_email", session)
        user = session.get(AppUser, token.user_id)
        if user is None or user.status != "active":
            raise _invalid_email_token()
        if user.email_verified_at is None:
            user.email_verified_at = now
        user.updated_at = now
        _write_audit_in_session(
            session, tenant_id=tenant_id, user=user, action="auth.email_verified"
        )


def resend_verification(
    user_id: uuid.UUID, tenant_id: uuid.UUID, *, ip: str | None = None
) -> None:
    _enforce_rate_limit(
        f"token:verify_email:{ip or 'unknown'}",
        TOKEN_RATE_LIMIT,
        TOKEN_RATE_WINDOW_S,
        "Too many verification attempts",
    )
    raw_token: str
    email: str
    display_name: str
    with with_tenant(tenant_id) as session:
        user = session.get(AppUser, user_id)
        if user is None or user.status != "active":
            raise _invalid_token()
        if user.email_verified_at is not None:
            raise AppError("EMAIL_ALREADY_VERIFIED", "Email is already verified", 409)
        raw_token = issue_token(user.id, "verify_email", session)
        email = user.email
        display_name = user.display_name
        _write_audit_in_session(
            session, tenant_id=tenant_id, user=user, action="auth.verify_email_resent"
        )
    subject, html = render_verify_email(display_name, raw_token)
    _send_mail(email, subject, html)


def forgot_password(email: str, *, ip: str | None = None) -> None:
    _enforce_rate_limit(
        f"token:reset_password:{ip or 'unknown'}",
        TOKEN_RATE_LIMIT,
        TOKEN_RATE_WINDOW_S,
        "Too many password reset requests",
    )
    email = _normalize_email(email)
    with SessionLocal() as session:
        user = session.scalar(select(AppUser).where(AppUser.email == email))
        tenant_id = _primary_tenant_id(session, user.id) if user is not None else None
    # Unknown or inactive accounts get the same response as registered ones and
    # do the same token generation, hashing and template rendering work so the
    # response time does not reveal whether the account exists. Nothing is
    # persisted and no email is sent on this path.
    if user is None or user.status != "active" or tenant_id is None:
        decoy_token = secrets.token_urlsafe(32)
        hash_token(decoy_token)
        render_reset_password("there", decoy_token)
        return
    raw_token: str
    display_name: str
    with with_tenant(tenant_id) as session:
        raw_token = issue_token(user.id, "reset_password", session)
        display_name = user.display_name
        _write_audit_in_session(
            session, tenant_id=tenant_id, user=user, action="auth.password_reset_requested"
        )
    subject, html = render_reset_password(display_name, raw_token)
    _send_mail(user.email, subject, html)


def reset_password(
    raw_token: str, new_password: str, *, ip: str | None = None
) -> None:
    _enforce_rate_limit(
        f"token:reset_password:{ip or 'unknown'}",
        TOKEN_RATE_LIMIT,
        TOKEN_RATE_WINDOW_S,
        "Too many password reset attempts",
    )
    tenant_id = _token_tenant_id(raw_token, "reset_password")
    now = _now()
    with with_tenant(tenant_id) as session:
        token = consume_token(raw_token, "reset_password", session)
        user = session.get(AppUser, token.user_id)
        if user is None or user.status != "active":
            raise _invalid_email_token()
        user.password_hash = hash_password(new_password)
        user.password_changed_at = now
        user.auth_version += 1
        user.pending_email = None
        user.updated_at = now
        invalidate_tokens(session, user.id, "change_email", now)
        session.execute(
            update(UserSession)
            .where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        _write_audit_in_session(
            session, tenant_id=tenant_id, user=user, action="auth.password_reset"
        )


def change_password(
    user_id: uuid.UUID,
    tenant_id: uuid.UUID,
    current_password: str | None,
    new_password: str,
) -> None:
    now = _now()
    with with_tenant(tenant_id) as session:
        user = session.get(AppUser, user_id)
        if user is None or user.status != "active":
            raise _invalid_token()
        _enforce_rate_limit(
            f"pwcheck:{user_id}",
            PW_CHECK_MAX_ATTEMPTS,
            PW_CHECK_WINDOW_S,
            "Too many password attempts",
        )
        if not current_password or not verify_password(current_password, user.password_hash):
            raise AppError("INVALID_PASSWORD", "Current password is incorrect", 403)
        user.password_hash = hash_password(new_password)
        user.password_changed_at = now
        user.auth_version += 1
        user.pending_email = None
        user.updated_at = now
        invalidate_tokens(session, user.id, "reset_password", now)
        invalidate_tokens(session, user.id, "change_email", now)
        session.execute(
            update(UserSession)
            .where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        _write_audit_in_session(
            session, tenant_id=tenant_id, user=user, action="auth.password_changed"
        )


def request_email_change(
    user_id: uuid.UUID,
    tenant_id: uuid.UUID,
    current_password: str | None,
    new_email: str,
) -> None:
    new_email = _normalize_email(new_email)
    now = _now()
    raw_token: str
    display_name: str
    old_email: str
    with with_tenant(tenant_id) as session:
        user = session.get(AppUser, user_id)
        if user is None or user.status != "active":
            raise _invalid_token()
        _enforce_rate_limit(
            f"pwcheck:{user_id}",
            PW_CHECK_MAX_ATTEMPTS,
            PW_CHECK_WINDOW_S,
            "Too many password attempts",
        )
        if not current_password or not verify_password(
            current_password, user.password_hash
        ):
            raise AppError("INVALID_PASSWORD", "Current password is incorrect", 403)
        if new_email == user.email:
            raise AppError(
                "EMAIL_UNCHANGED", "New email must differ from current email", 400
            )
        taken = session.scalar(select(AppUser.id).where(AppUser.email == new_email))
        if taken is not None:
            raise AppError("EMAIL_TAKEN", "Email is already registered", 409)
        user.pending_email = new_email
        user.updated_at = now
        raw_token = issue_token(user.id, "change_email", session)
        display_name = user.display_name
        old_email = user.email
        _write_audit_in_session(
            session, tenant_id=tenant_id, user=user, action="auth.email_change_requested"
        )
    subject, html = render_email_change_notice(display_name, new_email)
    try:
        get_mailer().send(old_email, subject, html)
        subject, html = render_email_change_confirm(display_name, raw_token)
        get_mailer().send(new_email, subject, html)
    except MailDeliveryError as exc:
        raise AppError("EMAIL_SEND_FAILED", "Failed to send email", 502) from exc


def confirm_email_change(raw_token: str, *, ip: str | None = None) -> None:
    _enforce_rate_limit(
        f"token:change_email:{ip or 'unknown'}",
        TOKEN_RATE_LIMIT,
        TOKEN_RATE_WINDOW_S,
        "Too many email change attempts",
    )
    tenant_id = _token_tenant_id(raw_token, "change_email")
    now = _now()
    try:
        with with_tenant(tenant_id) as session:
            token = consume_token(raw_token, "change_email", session)
            user = session.get(AppUser, token.user_id)
            if user is None or user.status != "active" or user.pending_email is None:
                raise _invalid_email_token()
            new_email = user.pending_email
            taken = session.scalar(
                select(AppUser.id).where(
                    AppUser.email == new_email, AppUser.id != user.id
                )
            )
            if taken is not None:
                raise AppError("EMAIL_TAKEN", "Email is already registered", 409)
            user.email = new_email
            user.pending_email = None
            user.email_verified_at = now
            user.auth_version += 1
            user.updated_at = now
            session.execute(
                update(UserSession)
                .where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
                .values(revoked_at=now)
            )
            _write_audit_in_session(
                session,
                tenant_id=tenant_id,
                user=user,
                action="auth.email_change_confirmed",
            )
    except IntegrityError as exc:
        raise AppError("EMAIL_TAKEN", "Email is already registered", 409) from exc
