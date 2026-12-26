# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Script structuring API service: request, structured edit and confirm (tenant scoped)."""

from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any

from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.errors import AppError
from app.modules.v1.generation import task_service
from app.modules.v1.generation.route_resolver import resolve_candidates
from app.modules.v1.moderation import service as moderation_service
from app.modules.v1.script.schemas import StructuredScript
from app.modules.v1.storyboard import service as storyboard_service

STRUCTURE_PURPOSE = "script_structure"
_STRUCTURE_PROMPT_PREFIX = (
    "Return only a JSON object shaped as structured_script: "
    '{"scenes":[{"title":"...","location":"...","time_of_day":"...","summary":"...",'
    '"characters":["..."],"actions":["..."],"dialogues":[{"character":"...","text":"..."}]}]}'
    "\n\nSCRIPT:\n"
)


def build_structure_prompt(script_raw: str) -> str:
    return f"{_STRUCTURE_PROMPT_PREFIX}{script_raw}"


def find_alive_episode(
    session: Session, tenant_id: uuid.UUID, episode_id: uuid.UUID
) -> dict[str, Any] | None:
    row = session.execute(
        text(
            "SELECT e.id, e.project_id, e.script_status, e.script_raw, e.structured_script "
            "FROM episode e JOIN project p ON p.id = e.project_id "
            "WHERE e.id = :id AND e.tenant_id = :tid AND e.deleted_at IS NULL "
            "AND p.tenant_id = :tid AND p.deleted_at IS NULL"
        ),
        {"id": episode_id, "tid": tenant_id},
    ).mappings().first()
    return dict(row) if row is not None else None


def _alive_episode(
    session: Session, tenant_id: uuid.UUID, episode_id: uuid.UUID
) -> dict[str, Any]:
    row = find_alive_episode(session, tenant_id, episode_id)
    if row is None:
        raise AppError("NOT_FOUND", "Episode not found", 404)
    return row


def _episode_status(session: Session, tenant_id: uuid.UUID, episode_id: uuid.UUID) -> str:
    status: str | None = session.scalar(
        text("SELECT script_status FROM episode WHERE id = :id AND tenant_id = :tid"),
        {"id": episode_id, "tid": tenant_id},
    )
    return status or "empty"


def request_structure(
    session: Session,
    *,
    tenant_id: uuid.UUID,
    episode_id: uuid.UUID,
    actor_id: uuid.UUID,
    idempotency_key: str | None = None,
) -> uuid.UUID:
    row = _alive_episode(session, tenant_id, episode_id)
    if row["script_status"] not in ("imported", "structured"):
        raise AppError("STATE_CONFLICT", "Episode script is not ready for structuring", 409)
    script_raw = row["script_raw"]
    if not isinstance(script_raw, str) or not script_raw.strip():
        raise AppError("STATE_CONFLICT", "Episode has no script text", 409)
    record = moderation_service.guard_text(
        session,
        tenant_id=tenant_id,
        project_id=row["project_id"],
        target_type="script",
        target_id=episode_id,
        text=script_raw,
        direction="input",
    )
    try:
        moderation_service.assert_passed(record)
    except AppError:
        # Persist the blocked moderation record even though the 422 rolls the request back.
        session.commit()
        raise
    candidates = resolve_candidates(session, tenant_id, "llm", STRUCTURE_PURPOSE, {})
    script_hash = hashlib.sha256(script_raw.encode("utf-8")).hexdigest()
    task, created = task_service.create_task(
        session,
        tenant_id=tenant_id,
        project_id=row["project_id"],
        episode_id=episode_id,
        shot_id=None,
        kind="script_structure",
        purpose=STRUCTURE_PURPOSE,
        prompt=build_structure_prompt(script_raw),
        params={},
        input_snapshot={"script_hash": script_hash, "episode_id": str(episode_id)},
        candidates=candidates,
        idempotency_key=idempotency_key,
        created_by=actor_id,
    )
    if created:
        session.execute(
            text(
                "UPDATE episode SET script_status = 'structuring', updated_at = now() "
                "WHERE id = :id AND tenant_id = :tid"
            ),
            {"id": episode_id, "tid": tenant_id},
        )
    audit(
        session,
        tenant_id=tenant_id,
        actor_id=actor_id,
        action="script.structure_requested",
        target_type="episode",
        target_id=episode_id,
        meta={
            "episode_id": str(episode_id),
            "task_id": str(task.id),
            "status": _episode_status(session, tenant_id, episode_id),
        },
    )
    return task.id


def update_structured_script(
    session: Session,
    *,
    tenant_id: uuid.UUID,
    episode_id: uuid.UUID,
    payload: StructuredScript,
    actor_id: uuid.UUID,
) -> str:
    row = _alive_episode(session, tenant_id, episode_id)
    if row["script_status"] != "structured":
        raise AppError("STATE_CONFLICT", "Episode script is not structured", 409)
    data = json.dumps(payload.model_dump(mode="json"), ensure_ascii=False)
    session.execute(
        text(
            "UPDATE episode SET structured_script = CAST(:data AS jsonb), updated_at = now() "
            "WHERE id = :id AND tenant_id = :tid"
        ),
        {"data": data, "id": episode_id, "tid": tenant_id},
    )
    audit(
        session,
        tenant_id=tenant_id,
        actor_id=actor_id,
        action="script.structured_edit",
        target_type="episode",
        target_id=episode_id,
        meta={"episode_id": str(episode_id), "status": "structured"},
    )
    return "structured"


def confirm_script(
    session: Session,
    *,
    tenant_id: uuid.UUID,
    episode_id: uuid.UUID,
    actor_id: uuid.UUID,
) -> list[Any]:
    row = _alive_episode(session, tenant_id, episode_id)
    has_scenes = session.scalar(
        text(
            "SELECT 1 FROM scene WHERE episode_id = :eid AND tenant_id = :tid "
            "AND deleted_at IS NULL LIMIT 1"
        ),
        {"eid": episode_id, "tid": tenant_id},
    )
    if has_scenes is not None:
        raise AppError("SCENES_EXIST", "Episode already has scenes", 409)
    if row["script_status"] != "structured":
        raise AppError("STATE_CONFLICT", "Episode script is not structured", 409)
    try:
        structured = StructuredScript.model_validate(row["structured_script"])
    except ValidationError as exc:
        raise AppError("STATE_CONFLICT", "Structured script is invalid", 409) from exc
    scenes: list[Any] = []
    for index, spec in enumerate(structured.scenes, start=1):
        created = storyboard_service.create_scene(
            session,
            tenant_id,
            episode_id,
            order_no=index,
            title=spec.title,
            location_desc=spec.location,
            time_of_day=spec.time_of_day,
            summary=spec.summary,
            actor_id=actor_id,
        )
        scenes.append(created)
    session.execute(
        text(
            "UPDATE episode SET script_status = 'confirmed', updated_at = now() "
            "WHERE id = :id AND tenant_id = :tid"
        ),
        {"id": episode_id, "tid": tenant_id},
    )
    audit(
        session,
        tenant_id=tenant_id,
        actor_id=actor_id,
        action="script.confirm",
        target_type="episode",
        target_id=episode_id,
        meta={
            "episode_id": str(episode_id),
            "scene_count": len(scenes),
            "status": "confirmed",
        },
    )
    return scenes
