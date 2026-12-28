# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Password hashing (Argon2id), JWT issuance and verification."""

import hashlib
import time
import uuid
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from pydantic import BaseModel, ValidationError

from app.core.config import get_settings
from app.core.errors import AppError

ACCESS_TOKEN_TTL_S = 15 * 60
REFRESH_TOKEN_TTL_S = 30 * 24 * 60 * 60
ALLOWED_ALGORITHMS = frozenset({"HS256", "EdDSA"})
REQUIRED_CLAIMS = ["exp", "iat", "sub", "typ", "iss", "aud"]

_hasher = PasswordHasher()


class TokenPayload(BaseModel):
    sub: uuid.UUID
    typ: str
    iss: str
    aud: str
    iat: int
    exp: int
    tid: uuid.UUID | None = None
    av: int | None = None
    sid: uuid.UUID | None = None


def _invalid_token() -> AppError:
    return AppError("INVALID_TOKEN", "Invalid or expired token", 401)


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _current_auth_version(user_id: uuid.UUID) -> int:
    from sqlalchemy import select

    from app.core.db import SessionLocal
    from app.modules.v1.auth.models import AppUser

    with SessionLocal() as session:
        version = session.scalar(select(AppUser.auth_version).where(AppUser.id == user_id))
    return version if version is not None else 1


def _encode(payload: dict[str, Any]) -> str:
    settings = get_settings()
    return jwt.encode(
        payload,
        settings.JWT_SECRET,
        algorithm="HS256",
        headers={"kid": settings.JWT_KID},
    )


def create_access_token(
    user_id: str | uuid.UUID,
    tenant_id: str | uuid.UUID,
    *,
    auth_version: int | None = None,
) -> str:
    """Create a 15-minute access token; auth_version defaults to the current DB value."""
    uid = uuid.UUID(str(user_id))
    tid = uuid.UUID(str(tenant_id))
    if auth_version is None:
        auth_version = _current_auth_version(uid)
    settings = get_settings()
    now = int(time.time())
    return _encode(
        {
            "sub": str(uid),
            "tid": str(tid),
            "typ": "access",
            "av": auth_version,
            "iss": settings.JWT_ISSUER,
            "aud": settings.JWT_AUDIENCE,
            "iat": now,
            "exp": now + ACCESS_TOKEN_TTL_S,
        }
    )


def create_refresh_token(user_id: str | uuid.UUID, session_id: str | uuid.UUID) -> str:
    uid = uuid.UUID(str(user_id))
    sid = uuid.UUID(str(session_id))
    settings = get_settings()
    now = int(time.time())
    return _encode(
        {
            "sub": str(uid),
            "sid": str(sid),
            "typ": "refresh",
            "iss": settings.JWT_ISSUER,
            "aud": settings.JWT_AUDIENCE,
            "iat": now,
            "exp": now + REFRESH_TOKEN_TTL_S,
        }
    )


def decode_token(token: str, expected_type: str) -> TokenPayload:
    settings = get_settings()
    try:
        header = jwt.get_unverified_header(token)
    except jwt.InvalidTokenError as exc:
        raise _invalid_token() from exc

    alg = header.get("alg")
    kid = header.get("kid")
    if not isinstance(alg, str) or alg not in ALLOWED_ALGORITHMS:
        raise _invalid_token()
    if not isinstance(kid, str) or not kid:
        raise _invalid_token()
    if alg == "HS256":
        if kid != settings.JWT_KID:
            raise _invalid_token()
        key: str | bytes = settings.JWT_SECRET
    else:
        # EdDSA keys are optional: only accept EdDSA tokens when a key is configured.
        if not settings.JWT_EDDSA_PUBLIC_KEY:
            raise _invalid_token()
        key = settings.JWT_EDDSA_PUBLIC_KEY

    try:
        raw = jwt.decode(
            token,
            key,
            algorithms=[alg],
            audience=settings.JWT_AUDIENCE,
            issuer=settings.JWT_ISSUER,
            options={"require": REQUIRED_CLAIMS},
        )
    except jwt.InvalidTokenError as exc:
        raise _invalid_token() from exc

    try:
        payload = TokenPayload.model_validate(raw)
    except ValidationError as exc:
        raise _invalid_token() from exc

    if payload.typ != expected_type:
        raise _invalid_token()
    if expected_type == "access" and (payload.tid is None or payload.av is None):
        raise _invalid_token()
    if expected_type == "refresh" and payload.sid is None:
        raise _invalid_token()
    return payload
