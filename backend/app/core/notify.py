# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Minimal raw-SQL notification writer for cross-module callers."""

from __future__ import annotations

import json
import uuid

from sqlalchemy import text
from sqlalchemy.orm import Session

__all__ = ["notify", "notify_tenant_owners"]


def notify(
    session: Session,
    *,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    kind: str,
    payload: dict[str, object],
) -> None:
    session.execute(
        text(
            "INSERT INTO erik_notification (tenant_id, user_id, kind, payload) "
            "VALUES (:tid, :uid, :kind, CAST(:payload AS jsonb))"
        ),
        {
            "tid": tenant_id,
            "uid": user_id,
            "kind": kind,
            "payload": json.dumps(payload, separators=(",", ":"), sort_keys=True),
        },
    )


def notify_tenant_owners(
    session: Session, *, tenant_id: uuid.UUID, kind: str, payload: dict[str, object]
) -> int:
    """Notify every active owner of a tenant; returns the number of notifications written."""
    rows = session.execute(
        text(
            "SELECT tm.user_id FROM erik_tenant_member tm "
            "JOIN erik_app_user u ON u.id = tm.user_id "
            "WHERE tm.tenant_id = :tid AND tm.role = 'owner' AND u.status = 'active'"
        ),
        {"tid": tenant_id},
    ).all()
    for row in rows:
        notify(session, tenant_id=tenant_id, user_id=row[0], kind=kind, payload=payload)
    return len(rows)
