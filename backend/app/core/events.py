# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Best-effort project event publishing (Redis pub/sub placeholder until G8 SSE)."""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from redis import Redis

from app.core.config import get_settings

logger = logging.getLogger(__name__)


def publish_event(project_id: str | uuid.UUID, event: dict[str, Any]) -> None:
    """Publish one event to ``project:{id}:events``; failures never break callers.

    shortcut: pub/sub only (no SSE subscription, ticket auth or notifications);
    G8 replaces the transport while keeping this signature.
    """
    payload = dict(event)
    payload.setdefault("project_id", str(project_id))
    payload.setdefault("ts", datetime.now(timezone.utc).isoformat())
    try:
        client = Redis.from_url(
            get_settings().REDIS_URL,
            decode_responses=True,
            socket_connect_timeout=0.5,
            socket_timeout=0.5,
        )
        try:
            client.publish(
                f"project:{uuid.UUID(str(project_id))}:events",
                json.dumps(payload, ensure_ascii=False, default=str),
            )
        finally:
            client.close()
    except Exception:
        logger.warning(
            "event publish failed",
            extra={"project_id": str(project_id), "type": payload.get("type")},
        )
