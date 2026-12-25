"""Minimal transactional audit writer (placeholder until F11 expands it)."""

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.modules.v1.audit.models import AuditLog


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
    """Insert an audit row in the caller's session/transaction (no commit)."""
    session.add(
        AuditLog(
            tenant_id=tenant_id,
            actor_id=actor_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            meta=meta or {},
        )
    )
