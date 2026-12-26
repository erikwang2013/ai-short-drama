# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Structured shot dialogue lines: full-replacement replace and ordered read."""

import uuid
from typing import Any

from sqlalchemy import delete, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.errors import AppError
from app.modules.v1.storyboard import _common as common
from app.modules.v1.storyboard.models import ShotDialogue


def _ordered_dialogues(
    session: Session, tenant_id: uuid.UUID, shot_id: uuid.UUID
) -> list[ShotDialogue]:
    return list(
        session.scalars(
            select(ShotDialogue)
            .where(
                ShotDialogue.shot_id == shot_id,
                ShotDialogue.tenant_id == tenant_id,
            )
            .order_by(ShotDialogue.order_no, ShotDialogue.id)
        ).all()
    )


def list_dialogues(
    session: Session, tenant_id: uuid.UUID, shot_id: uuid.UUID
) -> list[ShotDialogue]:
    shot = common.alive_shot(session, tenant_id, shot_id)
    return _ordered_dialogues(session, tenant_id, shot.id)


def _assert_character(
    session: Session, tenant_id: uuid.UUID, asset_id: uuid.UUID
) -> None:
    found = session.scalar(
        text(
            "SELECT 1 FROM asset WHERE id = :id AND tenant_id = :tenant_id "
            "AND deleted_at IS NULL AND asset_type = 'character'"
        ),
        {"id": asset_id, "tenant_id": tenant_id},
    )
    if found is None:
        raise AppError(
            "INVALID_CHARACTER", "character_id must reference a character asset", 422
        )


def _normalize_order(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Order items 1..n: explicit order_no ascending first, ties/absent keep input order."""
    return sorted(
        items, key=lambda item: (item.get("order_no") is None, item.get("order_no") or 0)
    )


def replace_dialogues(
    session: Session,
    tenant_id: uuid.UUID,
    shot_id: uuid.UUID,
    items: list[dict[str, Any]],
    actor_id: uuid.UUID | None,
) -> list[ShotDialogue]:
    """Replace all dialogue lines for a shot and sync shot.dialogue (no rev bump)."""
    shot = common.alive_shot(session, tenant_id, shot_id)
    if shot.locked:
        raise AppError("SHOT_LOCKED", "Shot is locked", 409)
    for item in items:
        if item.get("character_id") is not None:
            _assert_character(session, tenant_id, item["character_id"])
    ordered = _normalize_order(items)
    session.execute(
        delete(ShotDialogue).where(
            ShotDialogue.shot_id == shot.id,
            ShotDialogue.tenant_id == tenant_id,
        )
    )
    rows = [
        ShotDialogue(
            tenant_id=tenant_id,
            shot_id=shot.id,
            order_no=index,
            character_id=item.get("character_id"),
            voice_id=item.get("voice_id"),
            text=item["text"],
            emotion=item.get("emotion"),
        )
        for index, item in enumerate(ordered, start=1)
    ]
    session.add_all(rows)
    shot.dialogue = "".join(item["text"] for item in ordered)
    shot.updated_at = common.now()
    try:
        session.flush()
    except IntegrityError as exc:
        raise AppError("CONFLICT", "Dialogue lines could not be replaced", 409) from exc
    audit(
        session,
        tenant_id=tenant_id,
        actor_id=actor_id,
        action="shot.dialogues_update",
        target_type="shot",
        target_id=shot.id,
        meta={"shot_id": str(shot.id), "count": len(rows)},
    )
    return _ordered_dialogues(session, tenant_id, shot.id)
