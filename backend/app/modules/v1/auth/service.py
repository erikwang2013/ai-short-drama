"""Auth service: registration, login, session refresh rotation and logout."""

import hmac
import logging
import math
import uuid
from datetime import datetime, timedelta, timezone
from time import sleep
from typing import Any

from sqlalchemy import select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import ratelimit
from app.core.audit import audit
from app.core.db import SessionLocal, with_tenant
from app.core.errors import AppError
from app.core.mail import get_mailer
from app.core.security import (
    REFRESH_TOKEN_TTL_S,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.modules.v1.auth.emails import (
    render_email_change_confirm,
    render_email_change_notice,
    render_reset_password,
    render_verify_email,
)
from app.modules.v1.auth.models import AppUser, AuthToken, UserSession
from app.modules.v1.auth.schemas import SessionOut, TokenOut, UserOut
from app.modules.v1.auth.tokens import consume_token, invalidate_tokens, issue_token
from app.modules.v1.tenant.models import BillingAccount, Tenant, TenantMember

logger = logging.getLogger(__name__)

PERSONAL_PLAN_CODE = "personal_free"
LOGIN_MAX_FAILURES = 5
LOGIN_WINDOW_S = 15 * 60
TOKEN_RATE_LIMIT = 20
TOKEN_RATE_WINDOW_S = 5 * 60


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _normalize_email(email: str) -> str:
    return email.strip().lower()


def _invalid_token() -> AppError:
    return AppError("INVALID_TOKEN", "Invalid or expired token", 401)


def _invalid_email_token() -> AppError:
    return AppError("INVALID_TOKEN", "Invalid or expired token", 400)


def _enforce_rate_limit(
    key: str, limit: int, window_s: int, message: str
) -> ratelimit.RateLimitResult:
    result = ratelimit.hit(key, limit, window_s)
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
        ip=ip,
        expires_at=now + timedelta(seconds=REFRESH_TOKEN_TTL_S),
    )
    session.add(created)
    session.flush()
    refresh_token = create_refresh_token(user.id, created.id)
    created.refresh_token_hash = hash_token(refresh_token)
    access_token = create_access_token(user.id, tenant_id, auth_version=user.auth_version)
    return created, access_token, refresh_token


def register(email: str, password: str, display_name: str) -> AppUser:
    email = _normalize_email(email)
    with SessionLocal() as session:
        if session.scalar(select(AppUser.id).where(AppUser.email == email)) is not None:
            raise AppError("EMAIL_TAKEN", "Email is already registered", 409)
        tenant_id = uuid.UUID(str(session.scalar(text("SELECT uuidv7()"))))
    try:
        with with_tenant(tenant_id) as session:
            user = AppUser(
                email=email,
                password_hash=hash_password(password),
                display_name=display_name,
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
    get_mailer().send(user.email, subject, html)
    return user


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

    if user is None or not verify_password(password, user.password_hash):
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
        current = session.get(UserSession, payload.sid)
        if (
            current is None
            or current.user_id != payload.sub
            or not hmac.compare_digest(current.refresh_token_hash, offered_hash)
        ):
            raise _invalid_token()
        if current.revoked_at is not None:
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
            current.revoked_at = now
            created = UserSession(
                user_id=payload.sub,
                refresh_token_hash="",
                user_agent=user_agent or current.user_agent,
                ip=ip if ip is not None else (str(current.ip) if current.ip is not None else None),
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
    if reused:
        raise AppError("TOKEN_REUSED", "Refresh token reuse detected", 401)
    return TokenOut(access_token=access_token, refresh_token=new_refresh_token)


def logout(user_id: uuid.UUID, refresh_token: str) -> None:
    payload = decode_token(refresh_token, "refresh")
    if payload.sid is None or payload.sub != user_id:
        raise _invalid_token()
    with SessionLocal() as session:
        tenant_id = _primary_tenant_id(session, user_id)
    if tenant_id is None:
        raise _invalid_token()
    now = _now()
    with with_tenant(tenant_id) as session:
        current = session.get(UserSession, payload.sid)
        if current is not None and current.user_id == user_id and current.revoked_at is None:
            current.revoked_at = now
            audit(
                session,
                tenant_id=tenant_id,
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


def revoke_session(user_id: uuid.UUID, session_id: uuid.UUID) -> None:
    with SessionLocal() as session:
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
        session.commit()


def revoke_all_sessions(user_id: uuid.UUID) -> None:
    with SessionLocal() as session:
        session.execute(
            update(UserSession)
            .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
            .values(revoked_at=_now())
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
    get_mailer().send(email, subject, html)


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
    # Unknown or inactive accounts get the same response as registered ones.
    if user is None or user.status != "active" or tenant_id is None:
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
    get_mailer().send(user.email, subject, html)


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
        user.updated_at = now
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
        if not current_password or not verify_password(current_password, user.password_hash):
            raise AppError("INVALID_PASSWORD", "Current password is incorrect", 403)
        user.password_hash = hash_password(new_password)
        user.password_changed_at = now
        user.auth_version += 1
        user.updated_at = now
        invalidate_tokens(session, user.id, "reset_password", now)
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
    get_mailer().send(old_email, subject, html)
    subject, html = render_email_change_confirm(display_name, raw_token)
    get_mailer().send(new_email, subject, html)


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
