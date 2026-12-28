# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Tenant lifecycle, member management, invites and plan catalog."""

import math
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from html import escape
from typing import Any

from sqlalchemy import delete, func, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import ratelimit, switches
from app.core.audit import audit
from app.core.config import get_settings
from app.core.db import SessionLocal, with_tenant
from app.core.entitlements import (
    Entitlements,
    build_entitlements,
    invalidate_entitlements,
    plan_defaults,
    resolve_entitlements,
)
from app.core.errors import AppError
from app.core.mail import get_mailer
from app.core.security import hash_token
from app.modules.v1.auth.models import AppUser, UserSession
from app.modules.v1.tenant.models import (
    BillingAccount,
    Plan,
    Tenant,
    TenantInvite,
    TenantMember,
)
from app.modules.v1.tenant.schemas import (
    InviteAcceptOut,
    MemberInviteOut,
    MemberOut,
    PlanOut,
    TenantOut,
)

PLAN_BY_TYPE = {"team": "team_studio", "enterprise": "enterprise"}
INVITE_TTL_S = 7 * 24 * 60 * 60
INVITE_RATE_LIMIT = 60
INVITE_RATE_WINDOW_S = 5 * 60
ROLE_RANK = {"viewer": 0, "reviewer": 1, "editor": 2, "producer": 3, "admin": 4, "owner": 5}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _enforce_rate_limit(key: str, limit: int, window_s: int, message: str) -> None:
    result = ratelimit.hit(
        key, limit, window_s, fail_closed=get_settings().RATE_LIMIT_FAIL_CLOSED
    )
    if not result.allowed:
        retry_after = max(1, math.ceil(result.retry_after_s))
        raise AppError(
            "RATE_LIMITED", message, 429, headers={"Retry-After": str(retry_after)}
        )


def _tenant_out(tenant: Tenant, ent: Entitlements) -> TenantOut:
    return TenantOut(
        id=tenant.id,
        name=tenant.name,
        type=tenant.type,
        plan_code=tenant.plan_code,
        status=tenant.status,
        features=ent.features,
        limits=ent.limits,
        settings=ent.settings,
        flow=ent.flow,
        created_at=tenant.created_at,
    )


def _plan_or_404(session: Session, code: str) -> Plan:
    plan = session.get(Plan, code)
    if plan is None:
        raise AppError("NOT_FOUND", "Plan not found", 404)
    return plan


def create_tenant(user_id: uuid.UUID, name: str, tenant_type: str) -> TenantOut:
    plan_code = PLAN_BY_TYPE[tenant_type]
    with SessionLocal() as session:
        switches.assert_enabled(session, "tenant_creation")
        tenant_id = uuid.UUID(str(session.scalar(text("SELECT uuidv7()"))))
    now = _now()
    with with_tenant(tenant_id) as session:
        tenant = Tenant(
            id=tenant_id,
            name=name,
            type=tenant_type,
            plan_code=plan_code,
            created_at=now,
            updated_at=now,
        )
        session.add(tenant)
        session.flush()
        session.add(
            TenantMember(tenant_id=tenant_id, user_id=user_id, role="owner", created_at=now)
        )
        session.add(BillingAccount(tenant_id=tenant_id, credit_balance=0, updated_at=now))
        audit(
            session,
            tenant_id=tenant_id,
            actor_id=user_id,
            action="tenant.create",
            target_type="tenant",
            target_id=tenant_id,
            meta={"type": tenant_type, "plan_code": plan_code},
        )
        ent = build_entitlements(_plan_or_404(session, plan_code), tenant_type, {})
    return _tenant_out(tenant, ent)


def get_current_tenant(tenant_id: uuid.UUID) -> TenantOut:
    with with_tenant(tenant_id) as session:
        tenant = session.get(Tenant, tenant_id)
        if tenant is None:
            raise AppError("NOT_FOUND", "Tenant not found", 404)
        ent = resolve_entitlements(session, tenant_id)
    return _tenant_out(tenant, ent)


def _merge_settings(
    current: dict[str, Any], patch: dict[str, Any]
) -> dict[str, Any]:
    """Field-level merge: omitted sections/keys keep their stored overrides."""
    merged = dict(current)
    for key, value in patch.items():
        existing = merged.get(key)
        if isinstance(existing, dict) and isinstance(value, dict):
            merged[key] = {**existing, **value}
        else:
            merged[key] = value
    return merged


def update_current_tenant(
    tenant_id: uuid.UUID,
    actor_id: uuid.UUID,
    *,
    name: str | None,
    settings: dict[str, Any] | None,
) -> TenantOut:
    if name is None and settings is None:
        raise AppError("VALIDATION_ERROR", "No fields to update", 422)
    changed: list[str] = []
    ent: Entitlements | None = None
    with with_tenant(tenant_id) as session:
        # Row lock serializes concurrent settings updates so the merge reads the
        # latest committed overrides.
        tenant = session.scalar(
            select(Tenant).where(Tenant.id == tenant_id).with_for_update()
        )
        if tenant is None:
            raise AppError("NOT_FOUND", "Tenant not found", 404)
        if name is not None:
            tenant.name = name
            changed.append("name")
        if settings is not None:
            # Validate before persisting so a bad override never reaches the row.
            merged = _merge_settings(tenant.settings or {}, settings)
            ent = build_entitlements(
                _plan_or_404(session, tenant.plan_code), tenant.type, merged
            )
            tenant.settings = merged
            changed.append("settings")
        tenant.updated_at = _now()
        audit(
            session,
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="tenant.update",
            target_type="tenant",
            target_id=tenant_id,
            meta={"fields": changed},
        )
        if ent is None:
            ent = resolve_entitlements(session, tenant_id)
    if "settings" in changed:
        invalidate_entitlements(tenant_id)
    return _tenant_out(tenant, ent)


def list_members(tenant_id: uuid.UUID) -> list[MemberOut]:
    with with_tenant(tenant_id) as session:
        rows = session.execute(
            select(TenantMember, AppUser)
            .join(AppUser, AppUser.id == TenantMember.user_id)
            .where(TenantMember.tenant_id == tenant_id)
            .order_by(TenantMember.created_at, TenantMember.user_id)
        ).all()
        return [
            MemberOut(
                user_id=member.user_id,
                email=user.email,
                display_name=user.display_name,
                role=member.role,
                joined_at=member.created_at,
            )
            for member, user in rows
        ]


def _render_invite_email(tenant_name: str, role: str, token: str) -> tuple[str, str]:
    base = get_settings().APP_BASE_URL.rstrip("/")
    link = f"{base}/invites/{token}"
    anchor = f'<a href="{escape(link, quote=True)}">{escape(link)}</a>'
    html = (
        f"<p>You have been invited to join {escape(tenant_name)} as {escape(role)}.</p>"
        f"<p>Open {anchor} to accept the invitation.</p>"
        "<p>This invitation expires in 7 days.</p>"
    )
    return f"Invite to {tenant_name}", html


def _delete_pending_invites(
    session: Session, tenant_id: uuid.UUID, email: str
) -> None:
    session.execute(
        delete(TenantInvite).where(
            TenantInvite.tenant_id == tenant_id,
            func.lower(TenantInvite.email) == email.strip().lower(),
            TenantInvite.accepted_at.is_(None),
        )
    )


def invite_member(
    tenant_id: uuid.UUID, actor_id: uuid.UUID, email: str, role: str
) -> MemberInviteOut:
    _enforce_rate_limit(
        f"invite:{actor_id}",
        INVITE_RATE_LIMIT,
        INVITE_RATE_WINDOW_S,
        "Too many invitations",
    )
    email = email.strip().lower()
    now = _now()
    raw_token = secrets.token_urlsafe(32)
    expires_at = now + timedelta(seconds=INVITE_TTL_S)
    with with_tenant(tenant_id) as session:
        switches.assert_enabled(session, "member_invite")
        tenant = session.get(Tenant, tenant_id)
        if tenant is None:
            raise AppError("NOT_FOUND", "Tenant not found", 404)
        existing_user_id = session.scalar(select(AppUser.id).where(AppUser.email == email))
        if existing_user_id is not None and session.get(
            TenantMember, (tenant_id, existing_user_id)
        ) is not None:
            raise AppError("ALREADY_MEMBER", "User is already a member", 409)
        # Supersede any earlier pending invite for this email in this tenant so
        # only one token stays acceptable.
        _delete_pending_invites(session, tenant_id, email)
        invite = TenantInvite(
            tenant_id=tenant_id,
            email=email,
            role=role,
            token_hash=hash_token(raw_token),
            expires_at=expires_at,
            created_by=actor_id,
        )
        session.add(invite)
        session.flush()
        audit(
            session,
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="tenant.invite.create",
            target_type="tenant_invite",
            target_id=invite.id,
            meta={"invite_id": str(invite.id), "role": role},
        )
        invite_id = invite.id
        tenant_name = tenant.name
    subject, html = _render_invite_email(tenant_name, role, raw_token)
    try:
        get_mailer().send(email, subject, html)
    except Exception as exc:
        # Compensate the committed invite so a failed send leaves no live token
        # and a retry mints a fresh usable invite.
        with with_tenant(tenant_id) as session:
            session.execute(delete(TenantInvite).where(TenantInvite.id == invite_id))
        raise AppError("EMAIL_SEND_FAILED", "Failed to send invitation email", 502) from exc
    return MemberInviteOut(id=invite_id, email=email, role=role, expires_at=expires_at)


def accept_invite(
    token: str, user_id: uuid.UUID, *, ip: str | None = None
) -> InviteAcceptOut:
    _enforce_rate_limit(
        f"invite_accept:{ip or 'unknown'}",
        INVITE_RATE_LIMIT,
        INVITE_RATE_WINDOW_S,
        "Too many invite attempts",
    )
    now = _now()
    token_hash = hash_token(token)
    # Invites are cross-tenant, so the tenant is unknown until lookup. Run the
    # lookup as app_rls through the SECURITY DEFINER function (migration 0002) so
    # FORCE RLS on tenant_invite is honored without a privileged bypass read.
    with SessionLocal() as session:
        session.execute(text("SET LOCAL ROLE app_rls"))
        row = session.execute(
            text(
                "SELECT id, tenant_id, email, role, expires_at, accepted_at "
                "FROM lookup_invite_by_hash(:token_hash)"
            ),
            {"token_hash": token_hash},
        ).one_or_none()
        user = session.get(AppUser, user_id)
    if row is None:
        raise AppError("INVITE_NOT_FOUND", "Invite not found", 404)
    invite_id: uuid.UUID = row.id
    tenant_id: uuid.UUID = row.tenant_id
    invite_email: str = row.email
    role: str = row.role
    expires_at: datetime = row.expires_at
    accepted_at: datetime | None = row.accepted_at
    if user is None or user.status != "active":
        raise AppError("INVALID_TOKEN", "Invalid or expired token", 401)
    if accepted_at is not None:
        raise AppError("INVITE_ALREADY_ACCEPTED", "Invite has already been used", 409)
    if expires_at <= now:
        raise AppError("INVITE_EXPIRED", "Invite has expired", 400)
    if invite_email.strip().lower() != user.email.strip().lower():
        raise AppError(
            "INVITE_EMAIL_MISMATCH", "Invite was issued to a different email address", 403
        )
    try:
        with with_tenant(tenant_id) as session:
            if session.get(TenantMember, (tenant_id, user_id)) is not None:
                raise AppError("ALREADY_MEMBER", "User is already a member", 409)
            accepted_id = session.scalar(
                update(TenantInvite)
                .where(
                    TenantInvite.id == invite_id,
                    TenantInvite.accepted_at.is_(None),
                    TenantInvite.expires_at > now,
                )
                .values(accepted_at=now)
                .returning(TenantInvite.id)
                .execution_options(synchronize_session=False)
            )
            if accepted_id is None:
                current = session.get(TenantInvite, invite_id)
                if current is not None and current.accepted_at is not None:
                    raise AppError(
                        "INVITE_ALREADY_ACCEPTED", "Invite has already been used", 409
                    )
                raise AppError("INVITE_EXPIRED", "Invite has expired", 400)
            session.add(
                TenantMember(tenant_id=tenant_id, user_id=user_id, role=role, created_at=now)
            )
            audit(
                session,
                tenant_id=tenant_id,
                actor_id=user_id,
                action="tenant.invite.accept",
                target_type="tenant_invite",
                target_id=invite_id,
                meta={"invite_id": str(invite_id), "role": role, "user_id": str(user_id)},
            )
    except IntegrityError as exc:
        raise AppError("ALREADY_MEMBER", "User is already a member", 409) from exc
    return InviteAcceptOut(tenant_id=tenant_id, role=role)


def _owner_count(session: Session, tenant_id: uuid.UUID) -> int:
    # FOR UPDATE serializes concurrent demote/remove so two owners cannot both
    # pass the "more than one owner" check and leave the tenant ownerless.
    owners = session.scalars(
        select(TenantMember.user_id)
        .where(TenantMember.tenant_id == tenant_id, TenantMember.role == "owner")
        .with_for_update()
    ).all()
    return len(owners)


def _revoke_user_sessions(session: Session, user_id: uuid.UUID, now: datetime) -> None:
    user = session.get(AppUser, user_id)
    if user is not None:
        user.auth_version += 1
        user.updated_at = now
    session.execute(
        update(UserSession)
        .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )


def update_member_role(
    tenant_id: uuid.UUID,
    actor_id: uuid.UUID,
    actor_role: str,
    target_user_id: uuid.UUID,
    new_role: str,
) -> MemberOut:
    now = _now()
    with with_tenant(tenant_id) as session:
        target = session.get(TenantMember, (tenant_id, target_user_id))
        if target is None:
            raise AppError("NOT_FOUND", "Member not found", 404)
        user = session.get(AppUser, target_user_id)
        if user is None:
            raise AppError("NOT_FOUND", "Member not found", 404)
        old_role = target.role
        if old_role == new_role:
            return MemberOut(
                user_id=target_user_id,
                email=user.email,
                display_name=user.display_name,
                role=new_role,
                joined_at=target.created_at,
            )
        if target_user_id == actor_id and ROLE_RANK[new_role] > ROLE_RANK[actor_role]:
            raise AppError("FORBIDDEN", "Cannot escalate your own role", 403)
        if actor_role != "owner" and (old_role == "owner" or new_role == "owner"):
            raise AppError("FORBIDDEN", "Only an owner can manage owner roles", 403)
        if old_role == "owner" and new_role != "owner" and _owner_count(session, tenant_id) <= 1:
            raise AppError("LAST_OWNER", "Cannot remove or demote the last owner", 409)
        target.role = new_role
        _revoke_user_sessions(session, target_user_id, now)
        audit(
            session,
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="tenant.member.role_update",
            target_type="user",
            target_id=target_user_id,
            meta={"user_id": str(target_user_id), "old_role": old_role, "new_role": new_role},
        )
        return MemberOut(
            user_id=target_user_id,
            email=user.email,
            display_name=user.display_name,
            role=new_role,
            joined_at=target.created_at,
        )


def remove_member(
    tenant_id: uuid.UUID, actor_id: uuid.UUID, actor_role: str, target_user_id: uuid.UUID
) -> None:
    now = _now()
    with with_tenant(tenant_id) as session:
        target = session.get(TenantMember, (tenant_id, target_user_id))
        if target is None:
            raise AppError("NOT_FOUND", "Member not found", 404)
        target_user = session.get(AppUser, target_user_id)
        if target_user is None:
            raise AppError("NOT_FOUND", "Member not found", 404)
        old_role = target.role
        if old_role == "owner":
            if actor_role != "owner":
                raise AppError("FORBIDDEN", "Only an owner can remove an owner", 403)
            if _owner_count(session, tenant_id) <= 1:
                raise AppError("LAST_OWNER", "Cannot remove or demote the last owner", 409)
        _delete_pending_invites(session, tenant_id, target_user.email)
        session.delete(target)
        _revoke_user_sessions(session, target_user_id, now)
        audit(
            session,
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="tenant.member.remove",
            target_type="user",
            target_id=target_user_id,
            meta={"user_id": str(target_user_id), "role": old_role},
        )


def list_plans() -> list[PlanOut]:
    with SessionLocal() as session:
        plans = session.scalars(select(Plan).order_by(Plan.code)).all()
    out: list[PlanOut] = []
    for plan in plans:
        features, limits = plan_defaults(plan)
        out.append(
            PlanOut(
                code=plan.code,
                name=plan.name,
                tenant_type=plan.tenant_type,
                price_monthly_cents=plan.price_monthly_cents,
                monthly_credits=plan.monthly_credits,
                features=features,
                limits=limits,
            )
        )
    return out
