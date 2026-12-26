# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Shared auth dependencies; tenant/permission deps live in core.permissions.

Re-exported lazily here so both `app.core.deps` and `app.core.permissions`
import paths work without a circular import (permissions -> deps -> permissions).
"""

import uuid
from typing import Any

from fastapi import Request
from pydantic import BaseModel

from app.core.errors import AppError
from app.core.security import decode_token

_LAZY_EXPORTS = frozenset({"TenantContext", "get_tenant_id", "require_permission"})


def __getattr__(name: str) -> Any:
    if name in _LAZY_EXPORTS:
        from app.core import permissions

        return getattr(permissions, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


class UserClaims(BaseModel):
    user_id: uuid.UUID
    tenant_id: uuid.UUID
    auth_version: int


def get_current_user(request: Request) -> UserClaims:
    authorization = request.headers.get("authorization", "")
    scheme, _, token = authorization.partition(" ")
    token = token.strip()
    if scheme.lower() != "bearer" or not token:
        raise AppError("UNAUTHORIZED", "Missing bearer token", 401)

    payload = decode_token(token, "access")
    if payload.tid is None or payload.av is None:
        raise AppError("INVALID_TOKEN", "Invalid or expired token", 401)

    # app_user has no RLS, so a direct session lookup needs no tenant context.
    from sqlalchemy import select

    from app.core.db import SessionLocal
    from app.modules.v1.auth.models import AppUser

    with SessionLocal() as session:
        user = session.scalar(select(AppUser).where(AppUser.id == payload.sub))
    if user is None or user.status != "active" or payload.av != user.auth_version:
        raise AppError("INVALID_TOKEN", "Invalid or expired token", 401)
    return UserClaims(user_id=user.id, tenant_id=payload.tid, auth_version=payload.av)
