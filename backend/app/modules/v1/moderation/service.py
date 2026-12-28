# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Moderation guard service: local blocklist, provider route, records, review queue."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Literal, NamedTuple

from sqlalchemy import select
from sqlalchemy import text as sa_text
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.config import get_settings
from app.core.errors import AppError
from app.modules.v1.generation import credential_service
from app.modules.v1.generation.route_resolver import RouteCandidate, resolve_candidates
from app.modules.v1.moderation.models import ModerationRecord
from app.providers.base import ProviderError
from app.providers.registry import build_adapter, build_runtime

__all__ = [
    "MODERATION_PURPOSE",
    "MODERATION_TARGET_TYPES",
    "assert_passed",
    "guard_media",
    "guard_text",
    "list_queue",
    "policy_version",
    "provider_decision",
    "review_record",
]

MODERATION_PURPOSE = "moderation_text"
MODERATION_TARGET_TYPES = frozenset(
    {"script", "storyboard", "asset_image", "shot_output", "render"}
)
_DIRECTIONS = frozenset({"input", "output"})
_MAX_CATEGORIES = 20
_CATEGORY_KEYS = frozenset({"category", "confidence"})
_MAX_STRING = 128


def policy_version() -> str:
    return get_settings().MODERATION_POLICY_VERSION.strip() or "v1"


def _blocklist() -> list[str]:
    raw = get_settings().MODERATION_BLOCKLIST
    return [item.strip().lower() for item in raw.split(",") if item.strip()]


def _local_blocked(value: str) -> bool:
    lowered = value.lower()
    return any(term in lowered for term in _blocklist())


def _clean_value(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return value[:_MAX_STRING]
    return str(value)[:_MAX_STRING]


def _sanitize_categories(categories: list[Any]) -> list[Any]:
    # Provider categories are shown in the review queue; keep whitelisted short fields only.
    cleaned: list[Any] = []
    for item in categories[:_MAX_CATEGORIES]:
        if isinstance(item, dict):
            entry: dict[str, Any] = {}
            for key, value in item.items():
                if isinstance(key, str) and key in _CATEGORY_KEYS:
                    entry[key] = _clean_value(value)
            cleaned.append(entry)
        elif isinstance(item, str):
            cleaned.append(item[:_MAX_STRING])
    return cleaned


class ProviderDecision(NamedTuple):
    status: str
    provider: str
    categories: list[Any]
    raw: dict[str, Any]
    raw_result: dict[str, Any]


def provider_decision(
    session: Session,
    tenant_id: uuid.UUID,
    *,
    kind: str,
    content: bytes | str,
    purposes: tuple[str, ...],
) -> ProviderDecision | None:
    candidate: RouteCandidate | None = None
    for purpose in purposes:
        try:
            candidates = resolve_candidates(
                session, tenant_id, "moderation", purpose, {}
            )
        except AppError as exc:
            if exc.code == "NO_ROUTE":
                continue
            raise
        candidate = candidates[0]
        break
    if candidate is None:
        return None
    # generation.models is off-limits across modules; read provider connection fields via SQL.
    provider_row = session.execute(
        sa_text("SELECT base_url, credential_ref FROM erik_provider WHERE id = :id"),
        {"id": candidate.provider_id},
    ).mappings().first()
    if provider_row is None:
        raise AppError("MODERATION_FAILED", "Moderation provider failed", 502)
    cred = credential_service.get_active_credential(session, tenant_id, candidate.provider_id)
    if cred is not None:
        secret: str | None = credential_service.decrypt_credential(cred)
        cred.last_used_at = datetime.now(timezone.utc)
        session.flush()
    else:
        secret = credential_service.resolve_credential_ref(provider_row["credential_ref"])
    runtime = build_runtime(
        provider_code=candidate.provider_code,
        adapter=candidate.adapter,
        base_url=provider_row["base_url"],
        config=candidate.provider_config,
        model_key=candidate.model_key,
        secret=secret,
    )
    try:
        adapter = build_adapter(runtime)
        result = adapter.moderate(kind, content)
    except ProviderError as exc:
        raise AppError("MODERATION_FAILED", "Moderation provider failed", 502) from exc
    finally:
        runtime.http.close()
    passed = bool(result.passed)
    categories = list(result.categories or [])
    raw = {
        "source": "provider",
        "provider_code": candidate.provider_code,
        "passed": passed,
        "category_count": len(categories),
    }
    return ProviderDecision(
        "passed" if passed else "blocked",
        candidate.provider_code,
        _sanitize_categories(categories),
        raw,
        dict(result.raw or {}),
    )


def guard_text(
    session: Session,
    *,
    tenant_id: uuid.UUID,
    project_id: uuid.UUID | None,
    target_type: str,
    target_id: uuid.UUID,
    text: str,
    direction: Literal["input", "output"],
) -> ModerationRecord:
    """Moderate text locally, then by provider route when configured; caller owns commit."""
    if target_type not in MODERATION_TARGET_TYPES:
        raise AppError("VALIDATION_ERROR", "Invalid moderation target_type", 422)
    if direction not in _DIRECTIONS:
        raise AppError("VALIDATION_ERROR", "Invalid moderation direction", 422)
    if _local_blocked(text):
        status = "blocked"
        provider: str | None = "local_blocklist"
        categories: list[Any] = [{"category": "local_blocklist"}]
        raw: dict[str, Any] = {"source": "local_blocklist", "hit": True}
    else:
        decision = provider_decision(
            session,
            tenant_id,
            kind="text",
            content=text,
            purposes=(MODERATION_PURPOSE,),
        )
        if decision is None:
            status = "passed"
            provider = "local"
            categories = []
            raw = {"source": "local", "hit": False}
        else:
            status, provider, categories, raw = decision[:4]
    record = ModerationRecord(
        tenant_id=uuid.UUID(str(tenant_id)),
        project_id=project_id,
        target_type=target_type,
        target_id=uuid.UUID(str(target_id)),
        direction=direction,
        provider=provider,
        policy_version=policy_version(),
        status=status,
        categories=categories,
        raw=raw,
    )
    session.add(record)
    session.flush()
    return record


def assert_passed(record: ModerationRecord) -> None:
    if record.status != "passed":
        raise AppError("CONTENT_BLOCKED", "Content was blocked by moderation", 422)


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
    """Moderate media bytes via provider route or content-type default (media_guard)."""
    from app.modules.v1.moderation.media_guard import guard_media as _guard_media

    return _guard_media(
        session,
        tenant_id=tenant_id,
        project_id=project_id,
        target_type=target_type,
        target_id=target_id,
        data=data,
        content_type=content_type,
        direction=direction,
    )


def list_queue(
    session: Session, tenant_id: uuid.UUID, status: str
) -> list[ModerationRecord]:
    return list(
        session.scalars(
            select(ModerationRecord)
            .where(
                ModerationRecord.tenant_id == tenant_id,
                ModerationRecord.status == status,
            )
            .order_by(ModerationRecord.created_at.desc(), ModerationRecord.id.desc())
        ).all()
    )


def review_record(
    session: Session,
    tenant_id: uuid.UUID,
    record_id: uuid.UUID,
    *,
    actor_id: uuid.UUID,
    decision: Literal["pass", "block"],
    note: str | None,
) -> ModerationRecord:
    if decision not in ("pass", "block"):
        raise AppError("VALIDATION_ERROR", "Invalid review decision", 422)
    record = session.scalar(
        select(ModerationRecord).where(
            ModerationRecord.id == record_id,
            ModerationRecord.tenant_id == tenant_id,
        )
    )
    if record is None:
        raise AppError("NOT_FOUND", "Moderation record not found", 404)
    if record.status not in ("blocked", "manual_review"):
        raise AppError("STATE_CONFLICT", "Moderation record is not reviewable", 409)
    record.status = "passed" if decision == "pass" else "blocked"
    record.reviewed_by = actor_id
    record.review_note = note
    audit(
        session,
        tenant_id=tenant_id,
        actor_id=actor_id,
        action="moderation.review",
        target_type="moderation_record",
        target_id=record.id,
        meta={"record_id": str(record.id), "status": record.status, "decision": decision},
    )
    session.flush()
    return record
