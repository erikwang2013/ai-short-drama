# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""RBAC permission matrix and tenant/permission FastAPI dependencies."""

import uuid
from collections.abc import Callable, Iterable

from fastapi import Depends, Request
from pydantic import BaseModel

from app.core.deps import UserClaims, get_current_user
from app.core.errors import AppError

# Platform-wide roles (`model:admin`) are resolved separately via
# PLATFORM_ADMIN_EMAILS and are intentionally not part of the tenant role sets.
PERMISSIONS: dict[str, set[str]] = {
    "tenant:admin": {"owner", "admin"},
    "project:manage": {"owner", "admin", "producer"},
    "project:write": {"owner", "admin", "producer", "editor"},
    "project:review": {"owner", "admin", "producer", "editor", "reviewer"},
    "billing:manage": {"owner", "admin"},
    "model:admin": set(),
}

# A tenant role always applies; project-level membership can additionally grant
# project actions inside that project.
PROJECT_ROLE_PERMISSIONS: dict[str, set[str]] = {
    "project:manage": {"manager"},
    "project:write": {"manager", "editor"},
    "project:review": {"manager", "editor", "reviewer"},
}


def has_permission(
    action: str,
    *,
    tenant_role: str | None = None,
    project_roles: Iterable[str] = (),
) -> bool:
    """Deny by default; unknown actions are never granted."""
    allowed = PERMISSIONS.get(action)
    if allowed is None:
        return False
    if tenant_role is not None and tenant_role in allowed:
        return True
    project_allowed = PROJECT_ROLE_PERMISSIONS.get(action, set())
    return any(role in project_allowed for role in project_roles)


class TenantContext(UserClaims):
    role: str


class _Membership(BaseModel):
    tenant_id: uuid.UUID
    user_id: uuid.UUID
    role: str


def _load_membership(
    request: Request, claims: UserClaims = Depends(get_current_user)
) -> _Membership:
    # Imported lazily so importing app.main stays env-free (db engine builds on import).
    from app.core.db import with_tenant
    from app.modules.v1.tenant.models import TenantMember

    header = request.headers.get("x-tenant-id")
    if header is None:
        tenant_id = claims.tenant_id
    else:
        try:
            tenant_id = uuid.UUID(header.strip())
        except ValueError as exc:
            raise AppError("NOT_FOUND", "Tenant not found", 404) from exc
    with with_tenant(tenant_id) as session:
        member = session.get(TenantMember, (tenant_id, claims.user_id))
        if member is None:
            raise AppError("NOT_FOUND", "Tenant not found", 404)
        role = member.role
    return _Membership(tenant_id=tenant_id, user_id=claims.user_id, role=role)


def get_tenant_id(membership: _Membership = Depends(_load_membership)) -> uuid.UUID:
    """Effective tenant from X-Tenant-Id or the token; non-members get 404."""
    return membership.tenant_id


def get_tenant_context(
    membership: _Membership = Depends(_load_membership),
    claims: UserClaims = Depends(get_current_user),
) -> TenantContext:
    """Tenant member context for resources resolved by id (no path project id)."""
    return TenantContext(
        user_id=membership.user_id,
        tenant_id=membership.tenant_id,
        auth_version=claims.auth_version,
        role=membership.role,
    )


def _project_roles(
    request: Request, tenant_id: uuid.UUID, user_id: uuid.UUID, param: str
) -> tuple[bool, uuid.UUID | None, set[str]]:
    """Return (scoped, project_id, roles) for the path param named `param`."""
    raw = request.path_params.get(param)
    if raw is None:
        return False, None, set()
    try:
        project_id = uuid.UUID(str(raw))
    except ValueError:
        return True, None, set()
    from sqlalchemy import select

    from app.core.db import with_tenant
    from app.modules.v1.project.models import ProjectMember

    with with_tenant(tenant_id) as session:
        roles = session.scalars(
            select(ProjectMember.role).where(
                ProjectMember.project_id == project_id,
                ProjectMember.user_id == user_id,
            )
        ).all()
    return True, project_id, set(roles)


def _project_exists(tenant_id: uuid.UUID, project_id: uuid.UUID) -> bool:
    """Tenant-scoped existence check (soft-deleted rows count as existing)."""
    from sqlalchemy import select

    from app.core.db import with_tenant
    from app.modules.v1.project.models import Project

    with with_tenant(tenant_id) as session:
        found = session.scalar(
            select(Project.id).where(
                Project.id == project_id, Project.tenant_id == tenant_id
            )
        )
    return found is not None


def require_platform_admin(claims: UserClaims = Depends(get_current_user)) -> UserClaims:
    """Dependency: 403 FORBIDDEN unless the user's email is in PLATFORM_ADMIN_EMAILS."""
    from sqlalchemy import select

    from app.core.config import get_settings
    from app.core.db import SessionLocal
    from app.modules.v1.auth.models import AppUser

    configured = get_settings().PLATFORM_ADMIN_EMAILS
    allowed = {email.strip().lower() for email in configured.split(",") if email.strip()}
    if not allowed:
        raise AppError("FORBIDDEN", "Forbidden", 403)
    with SessionLocal() as session:
        row = session.execute(
            select(AppUser.email, AppUser.email_verified_at).where(
                AppUser.id == claims.user_id
            )
        ).one_or_none()
    if (
        row is None
        or row.email.strip().lower() not in allowed
        or row.email_verified_at is None
    ):
        raise AppError("FORBIDDEN", "Forbidden", 403)
    return claims


def require_permission(
    action: str, *, project_param: str | None = None
) -> Callable[..., TenantContext]:
    """Dependency factory: 403 FORBIDDEN unless the matrix allows the action.

    Project-level roles are looked up by `project_param` (default `project_id`).
    When the caller lacks the action but the referenced project is missing or
    belongs to another tenant, respond 404 NOT_FOUND instead of 403.
    """

    def dependency(
        request: Request,
        membership: _Membership = Depends(_load_membership),
        claims: UserClaims = Depends(get_current_user),
    ) -> TenantContext:
        scoped, project_id, project_roles = _project_roles(
            request, membership.tenant_id, membership.user_id, project_param or "project_id"
        )
        if not has_permission(
            action, tenant_role=membership.role, project_roles=project_roles
        ):
            if scoped and (
                project_id is None or not _project_exists(membership.tenant_id, project_id)
            ):
                raise AppError("NOT_FOUND", "Project not found", 404)
            raise AppError("FORBIDDEN", "Forbidden", 403)
        return TenantContext(
            user_id=membership.user_id,
            tenant_id=membership.tenant_id,
            auth_version=claims.auth_version,
            role=membership.role,
        )

    return dependency
