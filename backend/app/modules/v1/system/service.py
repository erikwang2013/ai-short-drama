# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Platform feature switch admin and tenant-read service."""

import uuid
from typing import Any

from app.core import switches
from app.core.audit import audit
from app.core.db import SessionLocal, with_tenant


def list_switches() -> list[dict[str, Any]]:
    with SessionLocal() as session:
        return switches.list_states(session)


def update_switch(
    *,
    key: str,
    enabled: bool,
    reason: str | None,
    tenant_id: uuid.UUID,
    actor_id: uuid.UUID,
) -> dict[str, Any]:
    with SessionLocal() as session:
        state = switches.set_state(
            session, key, enabled=enabled, reason=reason, actor_id=actor_id
        )
        audit(
            session,
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="system.switch.update",
            target_type="feature_switch",
            target_id=None,
            meta={"key": key, "enabled": enabled},
        )
        session.commit()
        return state


def tenant_switches(tenant_id: uuid.UUID) -> dict[str, bool]:
    with with_tenant(tenant_id) as session:
        return {
            state["key"]: bool(state["enabled"])
            for state in switches.list_states(session)
        }
