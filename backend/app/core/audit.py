# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Transactional audit writer and audit meta hygiene checks."""

import re
import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.modules.v1.audit.models import AuditLog

_FORBIDDEN_KEYS = frozenset(
    {
        "token",
        "password",
        "password_hash",
        "passwordhash",
        "secret",
        "access_token",
        "refresh_token",
        "session_token",
        "accesstoken",
        "refreshtoken",
        "sessiontoken",
        "apikey",
        "authorization",
    }
)
_SIGNED_MEDIA_RE = re.compile(r"/media/\S*\?")
_URL_WITH_QUERY_RE = re.compile(r"https?://\S+\?\S+")
_RELATIVE_QUERY_RE = re.compile(r"\?[^\s]*=")
_BEARER_RE = re.compile(r"\bbearer\s+\S+", re.IGNORECASE)
_JWT_RE = re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def _is_empty(value: Any) -> bool:
    return value is None or value == "" or value == {} or value == []


def assert_payload_clean(meta: Any) -> None:
    """Reject audit meta carrying signed URLs, tokens/secrets or obvious PII.

    Audit meta may only hold entity ids and coarse status/role values. Raises
    ValueError so a dirty payload fails the surrounding transaction instead of
    persisting signed media URLs, credentials or PII.
    """
    if isinstance(meta, dict):
        for key, value in meta.items():
            if str(key).lower() in _FORBIDDEN_KEYS and not _is_empty(value):
                raise ValueError(f"audit meta key {key!r} must not carry a value")
            assert_payload_clean(value)
    elif isinstance(meta, (list, tuple)):
        for item in meta:
            assert_payload_clean(item)
    elif isinstance(meta, str):
        for pattern in (
            _SIGNED_MEDIA_RE,
            _URL_WITH_QUERY_RE,
            _RELATIVE_QUERY_RE,
            _BEARER_RE,
            _JWT_RE,
            _EMAIL_RE,
        ):
            if pattern.search(meta):
                raise ValueError("audit meta string looks like a URL/token/PII")


def audit(
    session: Session,
    *,
    tenant_id: uuid.UUID,
    actor_id: uuid.UUID | None,
    action: str,
    target_type: str,
    target_id: uuid.UUID | None = None,
    meta: dict[str, Any] | None = None,
) -> None:
    """Insert an audit row in the caller's session/transaction (no commit).

    audit_fail_if_missing convention: the row is flushed immediately, so an
    audit write failure aborts the caller's transaction and a rollback removes
    the row together with the business mutation.
    """
    payload: dict[str, Any] = meta or {}
    assert_payload_clean(payload)
    session.add(
        AuditLog(
            tenant_id=tenant_id,
            actor_id=actor_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            meta=payload,
        )
    )
    session.flush()
