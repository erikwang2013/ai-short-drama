# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Single-use auth tokens for email verification, password reset and email change."""

import secrets
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.core.db import SessionLocal
from app.core.errors import AppError
from app.core.security import hash_token
from app.modules.v1.auth.models import AuthToken

TOKEN_TTL_S = 30 * 60
PURPOSES = frozenset({"verify_email", "reset_password", "change_email"})


def _now() -> datetime:
    return datetime.now(timezone.utc)


def invalidate_tokens(
    session: Session, user_id: uuid.UUID, purpose: str, now: datetime | None = None
) -> None:
    """Mark every unused token of this purpose as used (no commit)."""
    session.execute(
        update(AuthToken)
        .where(
            AuthToken.user_id == user_id,
            AuthToken.purpose == purpose,
            AuthToken.used_at.is_(None),
        )
        .values(used_at=now or _now())
    )


def _insert_token(
    session: Session, user_id: uuid.UUID, purpose: str, raw_token: str, now: datetime
) -> None:
    # Issuing a new token supersedes any earlier unused token of the same purpose.
    invalidate_tokens(session, user_id, purpose, now)
    session.add(
        AuthToken(
            user_id=user_id,
            purpose=purpose,
            token_hash=hash_token(raw_token),
            expires_at=now + timedelta(seconds=TOKEN_TTL_S),
        )
    )


def issue_token(user_id: uuid.UUID, purpose: str, session: Session | None = None) -> str:
    """Create a 256-bit random token; only its SHA-256 hash is stored (30 min TTL)."""
    if purpose not in PURPOSES:
        raise ValueError(f"unsupported token purpose: {purpose!r}")
    raw_token = secrets.token_urlsafe(32)
    now = _now()
    if session is not None:
        _insert_token(session, user_id, purpose, raw_token, now)
        return raw_token
    with SessionLocal() as own:
        _insert_token(own, user_id, purpose, raw_token, now)
        own.commit()
    return raw_token


def _consume(session: Session, raw: str, purpose: str) -> AuthToken:
    now = _now()
    token: AuthToken | None = session.scalars(
        update(AuthToken)
        .where(
            AuthToken.token_hash == hash_token(raw),
            AuthToken.purpose == purpose,
            AuthToken.used_at.is_(None),
            AuthToken.expires_at > now,
        )
        .values(used_at=now)
        .returning(AuthToken)
        .execution_options(synchronize_session=False)
    ).one_or_none()
    if token is None:
        raise AppError("INVALID_TOKEN", "Invalid or expired token", 400)
    return token


def consume_token(raw: str, purpose: str, session: Session | None = None) -> AuthToken:
    """Atomically consume a single-use token; reject used, expired or wrong-purpose."""
    if session is not None:
        return _consume(session, raw, purpose)
    with SessionLocal() as own:
        token = _consume(own, raw, purpose)
        own.commit()
    return token
