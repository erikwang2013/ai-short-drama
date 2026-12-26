# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Media moderation guard: provider route when configured, else content-type default."""

from __future__ import annotations

import json
import uuid
from typing import Any, Literal

from sqlalchemy.orm import Session

from app.core import storage as storage_service
from app.core.errors import AppError
from app.core.file_validation import ALLOWED_MEDIA_TYPES
from app.modules.v1.moderation import service as moderation_service
from app.modules.v1.moderation.models import ModerationRecord

__all__ = ["MODERATION_MEDIA_PURPOSE", "guard_media"]

# Media routes use this purpose first and fall back to a text moderation route.
MODERATION_MEDIA_PURPOSE = "moderation_media"


def guard_media(
    session: Session,
    *,
    tenant_id: uuid.UUID,
    project_id: uuid.UUID | None,
    target_type: str,
    target_id: uuid.UUID,
    data: bytes,
    content_type: str,
    direction: Literal["input", "output"] = "output",
) -> ModerationRecord:
    """Moderate media bytes, persist a moderation_record and raw result blob."""
    if target_type not in moderation_service.MODERATION_TARGET_TYPES:
        raise AppError("VALIDATION_ERROR", "Invalid moderation target_type", 422)
    if direction not in ("input", "output"):
        raise AppError("VALIDATION_ERROR", "Invalid moderation direction", 422)
    normalized_type = content_type.strip().lower()
    kind = "image" if normalized_type.startswith("image/") else "document"
    decision = moderation_service._provider_decision(
        session,
        tenant_id,
        kind=kind,
        content=data,
        purposes=(MODERATION_MEDIA_PURPOSE, moderation_service.MODERATION_PURPOSE),
    )
    if decision is None:
        passed = normalized_type in ALLOWED_MEDIA_TYPES
        status = "passed" if passed else "blocked"
        provider = "local"
        categories: list[Any] = [] if passed else [{"category": "unsupported_media_type"}]
        raw: dict[str, Any] = {
            "source": "local",
            "content_type": normalized_type,
            "kind": kind,
            "passed": passed,
            "category_count": len(categories),
        }
        raw_result: dict[str, Any] = {
            "source": "local",
            "content_type": normalized_type,
            "kind": kind,
        }
    else:
        status, provider, categories, raw, raw_result = decision
        passed = status == "passed"
        raw = {**raw, "content_type": normalized_type, "kind": kind}
    raw_key = f"tenants/{tenant_id}/moderation/{uuid.uuid4().hex}.json"
    blob = {
        "content_type": normalized_type,
        "kind": kind,
        "provider": provider,
        "passed": passed,
        "categories": categories,
        "raw": raw_result,
    }
    storage_service.get_storage().put(
        raw_key,
        json.dumps(blob, ensure_ascii=False, sort_keys=True).encode("utf-8"),
        "application/json",
    )
    record = ModerationRecord(
        tenant_id=uuid.UUID(str(tenant_id)),
        project_id=project_id,
        target_type=target_type,
        target_id=uuid.UUID(str(target_id)),
        direction=direction,
        provider=provider,
        policy_version=moderation_service._policy_version(),
        status=status,
        categories=categories,
        raw=raw,
        raw_key=raw_key,
    )
    session.add(record)
    session.flush()
    return record
