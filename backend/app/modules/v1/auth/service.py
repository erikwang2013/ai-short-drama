# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Auth service: registration, login, session refresh rotation and logout."""

import hmac
import ipaddress
import logging
import math
import uuid
from datetime import datetime, timedelta, timezone
from time import sleep
from typing import Any

from sqlalchemy import select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import ratelimit, switches
from app.core.audit import audit
from app.core.config import get_settings
from app.core.db import SessionLocal, with_tenant
from app.core.errors import AppError
from app.core.mail import MailDeliveryError, get_mailer
from app.core.security import (
    REFRESH_TOKEN_TTL_S,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.modules.v1.auth.emails import render_verify_email
from app.modules.v1.auth.models import AppUser, UserSession
from app.modules.v1.auth.schemas import SessionOut, TokenOut, UserOut
from app.modules.v1.auth.tokens import issue_token
from app.modules.v1.tenant.models import BillingAccount, Tenant, TenantMember

logger = logging.getLogger(__name__)

PERSONAL_PLAN_CODE = "personal_free"
LOGIN_MAX_FAILURES = 5
LOGIN_WINDOW_S = 15 * 60
REGISTER_MAX_ATTEMPTS = 20
REGISTER_WINDOW_S = 15 * 60
_dummy_password_hash: str | None = None


def _dummy_hash() -> str:
    # Cached Argon2id hash so unknown-email logins do comparable verification work.
    global _dummy_password_hash
    if _dummy_password_hash is None:
        _dummy_password_hash = hash_password("timing-equalization-dummy")
    return _dummy_password_hash


def _verify_login_password(password: str, user: AppUser | None) -> bool:
    password_hash = user.password_hash if user is not None else _dummy_hash()
    return verify_password(password, password_hash)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _normalize_email(email: str) -> str:
    return email.strip().lower()


def _session_ip(ip: str | None) -> str | None:
    """user_session.ip is INET; client_ip may fall back to a non-IP marker."""
    if not ip:
        return None
    try:
        return str(ipaddress.ip_address(ip))
    except ValueError:
        return None


def _invalid_token() -> AppError:
    return AppError("INVALID_TOKEN", "Invalid or expired token", 401)


def _enforce_rate_limit(
    key: str, limit: int, window_s: int, message: str
) -> ratelimit.RateLimitResult:
    result = ratelimit.hit(
        key, limit, window_s, fail_closed=get_settings().RATE_LIMIT_FAIL_CLOSED
    )
    if not result.allowed:
        retry_after = max(1, math.ceil(result.retry_after_s))
        raise AppError(
            "RATE_LIMITED", message, 429, headers={"Retry-After": str(retry_after)}
        )
    return result


def _primary_tenant_id(session: Session, user_id: uuid.UUID) -> uuid.UUID | None:
    # Login/refresh resolve the tenant before a tenant-scoped RLS transaction exists;
    # SessionLocal connects as the owner role, which bypasses RLS for this lookup.
    return session.scalar(
        select(Tenant.id)
        .join(TenantMember, TenantMember.tenant_id == Tenant.id)
        .where(TenantMember.user_id == user_id)
        .order_by(Tenant.created_at)
        .limit(1)
    )


def _write_audit(
    tenant_id: uuid.UUID,
    *,
    actor_id: uuid.UUID | None,
    action: str,
    target_type: str,
    target_id: uuid.UUID | None = None,
    meta: dict[str, Any] | None = None,
) -> None:
    try:
        with with_tenant(tenant_id) as session:
            audit(
                session,
                tenant_id=tenant_id,
                actor_id=actor_id,
                action=action,
                target_type=target_type,
                target_id=target_id,
                meta=meta,
            )
    except Exception:
        # Best-effort: an audit sink failure must not turn an invalid login into a 500.
        logger.exception("audit write failed", extra={"audit_action": action})


def _issue_tokens(
    session: Session,
    user: AppUser,
    tenant_id: uuid.UUID,
    *,
    ip: str | None,
    user_agent: str | None,
) -> tuple[UserSession, str, str]:
    now = _now()
    created = UserSession(
        user_id=user.id,
        refresh_token_hash="",
        user_agent=user_agent,
        ip=_session_ip(ip),
        expires_at=now + timedelta(seconds=REFRESH_TOKEN_TTL_S),
    )
    session.add(created)
    session.flush()
    refresh_token = create_refresh_token(user.id, created.id)
    created.refresh_token_hash = hash_token(refresh_token)
    access_token = create_access_token(user.id, tenant_id, auth_version=user.auth_version)
    return created, access_token, refresh_token


def _admin_allowlist() -> set[str]:
    return {
        item.strip().lower()
        for item in get_settings().PLATFORM_ADMIN_EMAILS.split(",")
        if item.strip()
    }


def register(
    email: str,
    password: str,
    display_name: str,
    *,
    admin_bootstrap_token: str | None = None,
    ip: str | None = None,
) -> AppUser:
    _enforce_rate_limit(
        f"register:{ip or 'unknown'}",
        REGISTER_MAX_ATTEMPTS,
        REGISTER_WINDOW_S,
        "Too many registration attempts",
    )
    email = _normalize_email(email)
    admin_emails = _admin_allowlist()
    bootstrap = get_settings().PLATFORM_ADMIN_BOOTSTRAP_TOKEN.strip()
    bootstrap_admin = email in admin_emails
    if bootstrap_admin:
        supplied = (admin_bootstrap_token or "").strip()
        if not bootstrap or not supplied or not hmac.compare_digest(supplied, bootstrap):
            raise AppError(
                "INVALID_ADMIN_BOOTSTRAP_TOKEN",
                "A valid X-Admin-Bootstrap-Token header is required for this admin email",
                403,
            )
    with SessionLocal() as session:
        switches.assert_enabled(session, "registration")
        if session.scalar(select(AppUser.id).where(AppUser.email == email)) is not None:
            raise AppError("EMAIL_TAKEN", "Email is already registered", 409)
        tenant_id = uuid.UUID(str(session.scalar(text("SELECT uuidv7()"))))
    try:
        with with_tenant(tenant_id) as session:
            user = AppUser(
                email=email,
                password_hash=hash_password(password),
                display_name=display_name,
                email_verified_at=_now() if bootstrap_admin else None,
            )
            session.add(user)
            session.add(
                Tenant(
                    id=tenant_id,
                    name=f"{display_name} 的个人空间",
                    type="personal",
                    plan_code=PERSONAL_PLAN_CODE,
                )
            )
            session.flush()
            session.add(TenantMember(tenant_id=tenant_id, user_id=user.id, role="owner"))
            session.add(BillingAccount(tenant_id=tenant_id, credit_balance=0))
            verify_token = issue_token(user.id, "verify_email", session)
            audit(
                session,
                tenant_id=tenant_id,
                actor_id=user.id,
                action="auth.register",
                target_type="user",
                target_id=user.id,
            )
    except IntegrityError as exc:
        raise AppError("EMAIL_TAKEN", "Email is already registered", 409) from exc
    subject, html = render_verify_email(user.display_name, verify_token)
    try:
        get_mailer().send(user.email, subject, html)
    except MailDeliveryError as exc:
        raise AppError(
            "EMAIL_SEND_FAILED",
            "Account created but verification email could not be sent",
            502,
        ) from exc
    return user


def verify_admin_bootstrap(
    user_id: uuid.UUID, tenant_id: uuid.UUID, admin_bootstrap_token: str | None
) -> None:
    """Recover an existing allowlisted admin whose email was never verified."""
    admin_emails = _admin_allowlist()
    bootstrap = get_settings().PLATFORM_ADMIN_BOOTSTRAP_TOKEN.strip()
    with SessionLocal() as session:
        row = session.execute(
            select(AppUser.email, AppUser.email_verified_at).where(AppUser.id == user_id)
        ).one_or_none()
    if row is None or _normalize_email(row.email) not in admin_emails:
        raise AppError("FORBIDDEN", "Forbidden", 403)
    supplied = (admin_bootstrap_token or "").strip()
    if not bootstrap or not supplied or not hmac.compare_digest(supplied, bootstrap):
        raise AppError(
            "INVALID_ADMIN_BOOTSTRAP_TOKEN",
            "A valid X-Admin-Bootstrap-Token header is required for this admin email",
            403,
        )
    if row.email_verified_at is not None:
        return
    with with_tenant(tenant_id) as session:
        user = session.get(AppUser, user_id)
        if user is None or user.status != "active":
            raise AppError("FORBIDDEN", "Forbidden", 403)
        now = _now()
        user.email_verified_at = now
        user.updated_at = now
        audit(
            session,
            tenant_id=tenant_id,
            actor_id=user_id,
            action="auth.admin_bootstrap_verified",
            target_type="user",
            target_id=user_id,
        )


def login(
    email: str,
    password: str,
    *,
    ip: str | None = None,
    user_agent: str | None = None,
) -> TokenOut:
    email = _normalize_email(email)
    limit_key = f"login:{email}:{ip or 'unknown'}"
    limit = _enforce_rate_limit(
        limit_key, LOGIN_MAX_FAILURES, LOGIN_WINDOW_S, "Too many login attempts"
    )

    with SessionLocal() as session:
        user = session.scalar(select(AppUser).where(AppUser.email == email))
        tenant_id = _primary_tenant_id(session, user.id) if user is not None else None

    if user is None or not _verify_login_password(password, user):
        failures = max(1, LOGIN_MAX_FAILURES - limit.remaining)
        sleep(ratelimit.progressive_delay(failures))
        if user is not None and tenant_id is not None:
            _write_audit(
                tenant_id,
                actor_id=user.id,
                action="auth.failed",
                target_type="user",
                target_id=user.id,
                meta={"reason": "invalid_credentials"},
            )
        raise AppError("INVALID_CREDENTIALS", "Invalid email or password", 401)

    if user.status != "active" or tenant_id is None:
        raise AppError("ACCOUNT_DISABLED", "Account is disabled", 403)

    ratelimit.reset(limit_key)
    with with_tenant(tenant_id) as session:
        created, access_token, refresh_token = _issue_tokens(
            session, user, tenant_id, ip=ip, user_agent=user_agent
        )
        audit(
            session,
            tenant_id=tenant_id,
            actor_id=user.id,
            action="auth.login",
            target_type="user",
            target_id=user.id,
            meta={"session_id": str(created.id)},
        )
    return TokenOut(access_token=access_token, refresh_token=refresh_token)


def refresh(
    refresh_token: str,
    *,
    ip: str | None = None,
    user_agent: str | None = None,
) -> TokenOut:
    # Captured before any DB work so a revocation caused by a concurrent rotation
    # of the same token can be told apart from a token already used earlier.
    request_started = _now()
    payload = decode_token(refresh_token, "refresh")
    if payload.sid is None:
        raise _invalid_token()

    with SessionLocal() as session:
        user = session.get(AppUser, payload.sub)
        tenant_id = _primary_tenant_id(session, payload.sub) if user is not None else None
    if user is None or tenant_id is None:
        raise _invalid_token()

    offered_hash = hash_token(refresh_token)
    now = _now()
    reused = False
    access_token = ""
    new_refresh_token = ""
    with with_tenant(tenant_id) as session:
        # Row lock serializes concurrent refreshes of the same session; the loser
        # re-reads the rotated row instead of minting a second live session.
        current = session.scalar(
            select(UserSession).where(UserSession.id == payload.sid).with_for_update()
        )
        if (
            current is None
            or current.user_id != payload.sub
            or not hmac.compare_digest(current.refresh_token_hash, offered_hash)
        ):
            raise _invalid_token()
        if current.revoked_at is not None:
            if current.revoked_at >= request_started:
                raise _invalid_token()
            session.execute(
                update(UserSession)
                .where(UserSession.user_id == payload.sub, UserSession.revoked_at.is_(None))
                .values(revoked_at=now)
            )
            audit(
                session,
                tenant_id=tenant_id,
                actor_id=payload.sub,
                action="auth.token_reused",
                target_type="user",
                target_id=payload.sub,
                meta={"session_id": str(current.id)},
            )
            reused = True
        else:
            if current.expires_at <= now or user.status != "active":
                raise _invalid_token()
            created = UserSession(
                user_id=payload.sub,
                refresh_token_hash="",
                user_agent=user_agent or current.user_agent,
                ip=_session_ip(ip)
                or (str(current.ip) if current.ip is not None else None),
                expires_at=now + timedelta(seconds=REFRESH_TOKEN_TTL_S),
            )
            session.add(created)
            session.flush()
            new_refresh_token = create_refresh_token(payload.sub, created.id)
            created.refresh_token_hash = hash_token(new_refresh_token)
            current.replaced_by = created.id
            access_token = create_access_token(
                payload.sub, tenant_id, auth_version=user.auth_version
            )
            audit(
                session,
                tenant_id=tenant_id,
                actor_id=payload.sub,
                action="auth.refresh",
                target_type="user",
                target_id=payload.sub,
                meta={"session_id": str(created.id)},
            )
            # Stamp the revocation as late as possible so a concurrent request
            # that started earlier can be told apart from an older replay.
            current.revoked_at = _now()
    if reused:
        raise AppError("TOKEN_REUSED", "Refresh token reuse detected", 401)
    return TokenOut(access_token=access_token, refresh_token=new_refresh_token)


def logout(
    user_id: uuid.UUID, refresh_token: str, *, tenant_id: uuid.UUID | None = None
) -> None:
    payload = decode_token(refresh_token, "refresh")
    if payload.sid is None or payload.sub != user_id:
        raise _invalid_token()
    now = _now()
    with SessionLocal() as session:
        # Audit under the caller's tenant context when it is a real membership;
        # session revocation itself never depends on tenant context.
        member = (
            tenant_id is not None
            and session.get(TenantMember, (tenant_id, user_id)) is not None
        )
        audit_tenant_id = (
            tenant_id if member else _primary_tenant_id(session, user_id)
        )
        if audit_tenant_id is None:
            current = session.get(UserSession, payload.sid)
            if current is not None and current.user_id == user_id and current.revoked_at is None:
                current.revoked_at = now
                session.commit()
            return
    with with_tenant(audit_tenant_id) as session:
        current = session.get(UserSession, payload.sid)
        if current is not None and current.user_id == user_id and current.revoked_at is None:
            current.revoked_at = now
            audit(
                session,
                tenant_id=audit_tenant_id,
                actor_id=user_id,
                action="auth.logout",
                target_type="user",
                target_id=user_id,
                meta={"session_id": str(current.id)},
            )


def list_sessions(user_id: uuid.UUID) -> list[SessionOut]:
    # user_session has no RLS; a direct session needs no tenant context.
    now = _now()
    with SessionLocal() as session:
        rows = session.scalars(
            select(UserSession)
            .where(
                UserSession.user_id == user_id,
                UserSession.revoked_at.is_(None),
                UserSession.expires_at > now,
            )
            .order_by(UserSession.created_at.desc())
        ).all()
    return [SessionOut.model_validate(row) for row in rows]


def revoke_session(
    user_id: uuid.UUID, session_id: uuid.UUID, tenant_id: uuid.UUID | None = None
) -> None:
    with SessionLocal() as session:
        tenant_id = tenant_id or _primary_tenant_id(session, user_id)
        if tenant_id is None:
            raise _invalid_token()
        updated = session.execute(
            update(UserSession)
            .where(
                UserSession.id == session_id,
                UserSession.user_id == user_id,
                UserSession.revoked_at.is_(None),
            )
            .values(revoked_at=_now())
            .returning(UserSession.id)
        ).first()
        if updated is None:
            raise AppError("SESSION_NOT_FOUND", "Session not found", 404)
        audit(
            session,
            tenant_id=tenant_id,
            actor_id=user_id,
            action="auth.session_revoke",
            target_type="user_session",
            target_id=session_id,
            meta={"status": "revoked"},
        )
        session.commit()


def revoke_all_sessions(user_id: uuid.UUID, tenant_id: uuid.UUID | None = None) -> None:
    with SessionLocal() as session:
        tenant_id = tenant_id or _primary_tenant_id(session, user_id)
        if tenant_id is None:
            raise _invalid_token()
        revoked_ids = session.execute(
            update(UserSession)
            .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
            .values(revoked_at=_now())
            .returning(UserSession.id)
        ).all()
        audit(
            session,
            tenant_id=tenant_id,
            actor_id=user_id,
            action="auth.sessions_revoke_all",
            target_type="user",
            target_id=user_id,
            meta={"status": "revoked", "revoked_count": len(revoked_ids)},
        )
        session.commit()


def get_me(user_id: uuid.UUID) -> UserOut:
    with SessionLocal() as session:
        user = session.get(AppUser, user_id)
    if user is None or user.status != "active":
        raise _invalid_token()
    return UserOut.model_validate(user)


def update_me(user_id: uuid.UUID, tenant_id: uuid.UUID, display_name: str) -> UserOut:
    with with_tenant(tenant_id) as session:
        user = session.get(AppUser, user_id)
        if user is None or user.status != "active":
            raise _invalid_token()
        user.display_name = display_name
        user.updated_at = _now()
        audit(
            session,
            tenant_id=tenant_id,
            actor_id=user.id,
            action="auth.profile_update",
            target_type="user",
            target_id=user.id,
            meta={"user_id": str(user.id)},
        )
        return UserOut.model_validate(user)
