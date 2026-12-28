# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Scene storyboard generation: API request helpers and synchronous worker."""

from __future__ import annotations

import json
import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core import switches
from app.core.audit import audit
from app.core.db import SessionLocal, with_tenant
from app.core.entitlements import resolve_entitlements
from app.core.errors import AppError
from app.core.events import publish_event
from app.modules.v1.generation import task_service, text_call
from app.modules.v1.generation.route_resolver import RouteCandidate, resolve_candidates
from app.modules.v1.moderation import service as moderation_service
from app.modules.v1.storyboard import _common as common
from app.modules.v1.storyboard import service as storyboard_service
from app.modules.v1.storyboard.models import Scene, Shot
from app.modules.v1.storyboard.schemas import DraftShot, StoryboardDraft  # noqa: F401

logger = logging.getLogger(__name__)

STORYBOARD_PURPOSE = "storyboard"
_INVALID_ERROR = "Invalid storyboard response"
_BLOCKED_ERROR = "Storyboard blocked by moderation"
_QUOTA_ERROR = "QUOTA_EXCEEDED"
_SCENE_HAS_SHOTS_ERROR = "SCENE_HAS_SHOTS"
_TASK_ACTIVE_ERROR = "An active storyboard task already exists for this scene"
_PROMPT_PREFIX = (
    'Return only JSON shaped as storyboard_draft: {"shots":[{"shot_size":"...",'
    '"camera_angle":"...","camera_move":"...","action_desc":"...","dialogue":"...",'
    '"emotion":"...","duration_sec":3,"character_names":["..."]}]}\n\nSCENE:\n'
)


@dataclass
class _PreparedScene:
    scene: Scene
    project_id: uuid.UUID
    scene_text: str
    characters: list[str]
    has_shots: bool
    shot_ids: list[uuid.UUID]


def _scene_text(scene: Scene) -> str:
    parts = (scene.title, scene.location_desc, scene.time_of_day, scene.summary)
    return "\n".join(part for part in parts if isinstance(part, str) and part.strip())


def _characters(structured: Any) -> list[str]:
    items = structured.get("scenes") if isinstance(structured, dict) else None
    if not isinstance(items, list):
        return []
    names: list[str] = []
    for item in items:
        chars = item.get("characters") if isinstance(item, dict) else None
        for name in chars if isinstance(chars, list) else []:
            cleaned = name.strip() if isinstance(name, str) else ""
            if cleaned and cleaned not in names:
                names.append(cleaned)
    return names[:100]


def build_prompt(scene_text: str, characters: list[str]) -> str:
    names = ", ".join(characters) if characters else "(none)"
    return f"{_PROMPT_PREFIX}{scene_text}\n\nCHARACTERS: {names}"


def _scene_context(
    session: Session, tenant_id: uuid.UUID, scene: Scene
) -> tuple[uuid.UUID, str, list[str]]:
    row = session.execute(
        text(
            "SELECT e.project_id, e.structured_script FROM erik_episode e "
            "JOIN erik_project p ON p.id = e.project_id "
            "WHERE e.id = :eid AND e.tenant_id = :tid AND e.deleted_at IS NULL "
            "AND p.tenant_id = :tid AND p.deleted_at IS NULL"
        ),
        {"eid": scene.episode_id, "tid": tenant_id},
    ).mappings().first()
    if row is None:
        raise AppError("NOT_FOUND", "Episode not found", 404)
    project_id = uuid.UUID(str(row["project_id"]))
    return project_id, _scene_text(scene), _characters(row["structured_script"])


def _lock_episode(session: Session, episode_id: uuid.UUID) -> None:
    common.lock_episode(session, episode_id)


def _active_scene_task_exists(
    session: Session, tenant_id: uuid.UUID, scene_id: uuid.UUID
) -> bool:
    found = session.scalar(
        text(
            "SELECT 1 FROM erik_generation_task WHERE tenant_id = :tid AND kind = 'storyboard' "
            "AND status IN ('queued', 'running') "
            "AND input_snapshot->>'scene_id' = :sid LIMIT 1"
        ),
        {"tid": tenant_id, "sid": str(scene_id)},
    )
    return found is not None


def _active_scene_ids(
    session: Session, tenant_id: uuid.UUID, episode_id: uuid.UUID
) -> set[uuid.UUID]:
    rows = session.scalars(
        text(
            "SELECT input_snapshot->>'scene_id' FROM erik_generation_task "
            "WHERE tenant_id = :tid AND episode_id = :eid AND kind = 'storyboard' "
            "AND status IN ('queued', 'running')"
        ),
        {"tid": tenant_id, "eid": episode_id},
    ).all()
    scene_ids: set[uuid.UUID] = set()
    for raw in rows:
        try:
            scene_ids.add(uuid.UUID(str(raw)))
        except (ValueError, TypeError):
            continue
    return scene_ids


def _replace_requested(task: Any) -> bool:
    snapshot = task.input_snapshot or {}
    return isinstance(snapshot, dict) and bool(snapshot.get("replace"))


def _create_scene_task(
    session: Session,
    *,
    tenant_id: uuid.UUID,
    project_id: uuid.UUID,
    scene: Scene,
    scene_text: str,
    characters: list[str],
    candidates: list[RouteCandidate],
    actor_id: uuid.UUID | None,
    replace: bool,
    replace_shot_ids: list[uuid.UUID] | None = None,
) -> Any:
    task, _ = task_service.create_task(
        session,
        tenant_id=tenant_id,
        project_id=project_id,
        episode_id=scene.episode_id,
        kind="storyboard",
        purpose=STORYBOARD_PURPOSE,
        prompt=build_prompt(scene_text, characters),
        params={},
        input_snapshot={
            "scene_id": str(scene.id), "episode_id": str(scene.episode_id),
            "scene_order_no": scene.order_no, "replace": replace,
            "replace_shot_ids": [str(i) for i in (replace_shot_ids or [])],
        },
        candidates=candidates,
        created_by=actor_id,
    )
    return task


def _audit_requested(
    session: Session,
    tenant_id: uuid.UUID,
    actor_id: uuid.UUID,
    scene: Scene,
    task: Any,
    replace: bool,
) -> None:
    audit(
        session, tenant_id=tenant_id, actor_id=actor_id,
        action="storyboard.generate_requested", target_type="scene", target_id=scene.id,
        meta={"scene_id": str(scene.id), "task_id": str(task.id), "replace": replace},
    )


def request_scene_generation(
    session: Session,
    *,
    tenant_id: uuid.UUID,
    scene_id: uuid.UUID,
    actor_id: uuid.UUID,
    replace: bool,
) -> uuid.UUID | None:
    """Create one storyboard task; None means skipped (existing shots, no replace)."""
    switches.assert_enabled(session, "llm_generation")
    scene = storyboard_service.get_scene(session, tenant_id, scene_id)
    _lock_episode(session, scene.episode_id)
    alive_shots = storyboard_service.list_shots(session, tenant_id, scene_id)
    if alive_shots and not replace:
        return None
    if _active_scene_task_exists(session, tenant_id, scene.id):
        raise AppError("TASK_ALREADY_ACTIVE", _TASK_ACTIVE_ERROR, 409)
    project_id, scene_text, characters = _scene_context(session, tenant_id, scene)
    record = moderation_service.guard_text(
        session,
        tenant_id=tenant_id,
        project_id=project_id,
        target_type="storyboard",
        target_id=scene.id,
        text=scene_text,
        direction="input",
    )
    try:
        moderation_service.assert_passed(record)
    except AppError:
        # Persist the blocked moderation record even though the 422 rolls the request back.
        session.commit()
        raise
    candidates = resolve_candidates(session, tenant_id, "llm", STORYBOARD_PURPOSE, {})
    exclude = {scene.id} if replace else set()
    common.assert_shot_quota(session, tenant_id, scene.episode_id, 1, exclude_scene_ids=exclude)
    task = _create_scene_task(
        session,
        tenant_id=tenant_id,
        project_id=project_id,
        scene=scene,
        scene_text=scene_text,
        characters=characters,
        candidates=candidates,
        actor_id=actor_id,
        replace=replace,
        replace_shot_ids=[shot.id for shot in alive_shots] if replace else [],
    )
    if replace:
        # Old shots are soft-deleted before enqueue; enqueue failure restores them
        # from the task snapshot, while a worker failure keeps them deleted.
        for shot in alive_shots:
            storyboard_service.soft_delete_shot(session, tenant_id, shot.id, actor_id)
    _audit_requested(session, tenant_id, actor_id, scene, task, replace)
    return uuid.UUID(str(task.id))


def request_episode_generation(
    session: Session,
    *,
    tenant_id: uuid.UUID,
    episode_id: uuid.UUID,
    actor_id: uuid.UUID,
    replace: bool,
) -> tuple[list[tuple[uuid.UUID, uuid.UUID]], list[uuid.UUID]]:
    """Create one storyboard task per alive scene that needs generation."""
    switches.assert_enabled(session, "llm_generation")
    _lock_episode(session, episode_id)
    scenes = storyboard_service.list_scenes(session, tenant_id, episode_id)
    active = _active_scene_ids(session, tenant_id, episode_id)
    prepared: list[_PreparedScene] = []
    skipped: list[uuid.UUID] = []
    for scene in scenes:
        if scene.id in active:
            skipped.append(scene.id)
            continue
        shots = storyboard_service.list_shots(session, tenant_id, scene.id)
        if shots and not replace:
            skipped.append(scene.id)
            continue
        project_id, scene_text, characters = _scene_context(session, tenant_id, scene)
        prepared.append(
            _PreparedScene(
                scene,
                project_id,
                scene_text,
                characters,
                bool(shots),
                [shot.id for shot in shots],
            )
        )
    if not prepared:
        return [], skipped
    # Guard every input before any task or soft-delete is written.
    blocked: list[Any] = []
    for item in prepared:
        record = moderation_service.guard_text(
            session,
            tenant_id=tenant_id,
            project_id=item.project_id,
            target_type="storyboard",
            target_id=item.scene.id,
            text=item.scene_text,
            direction="input",
        )
        if record.status != "passed":
            blocked.append(record)
    if blocked:
        session.commit()
        moderation_service.assert_passed(blocked[0])
    candidates = resolve_candidates(session, tenant_id, "llm", STORYBOARD_PURPOSE, {})
    replaced_scenes = (
        {item.scene.id for item in prepared if item.has_shots} if replace else set()
    )
    common.assert_shot_quota(
        session, tenant_id, episode_id, len(prepared), exclude_scene_ids=replaced_scenes
    )
    results: list[tuple[uuid.UUID, uuid.UUID]] = []
    for item in prepared:
        task = _create_scene_task(
            session,
            tenant_id=tenant_id,
            project_id=item.project_id,
            scene=item.scene,
            scene_text=item.scene_text,
            characters=item.characters,
            candidates=candidates,
            actor_id=actor_id,
            replace=replace,
            replace_shot_ids=item.shot_ids if replace else [],
        )
        if replace:
            for shot in storyboard_service.list_shots(session, tenant_id, item.scene.id):
                storyboard_service.soft_delete_shot(session, tenant_id, shot.id, actor_id)
        _audit_requested(session, tenant_id, actor_id, item.scene, task, replace)
        results.append((item.scene.id, task.id))
    return results, skipped


def compensate_enqueue_failure(tenant_id: uuid.UUID, task_id: uuid.UUID) -> None:
    """Fail an un-enqueued storyboard task and restore shots soft-deleted for replace."""
    with with_tenant(tenant_id) as session:
        task = task_service.claim_task(session, task_id)
        if task is None:
            return
        snapshot = task.input_snapshot if isinstance(task.input_snapshot, dict) else {}
        scene_id = _scene_id_of(task)
        task_service.fail_task(
            session,
            task,
            error_code="enqueue_failed",
            error="Failed to enqueue storyboard generation",
        )
        restored = False
        raw_ids = snapshot.get("replace_shot_ids")
        if isinstance(raw_ids, list):
            for raw in raw_ids:
                try:
                    shot_id = uuid.UUID(str(raw))
                except (ValueError, TypeError):
                    continue
                updated_id = session.scalar(
                    text(
                        "UPDATE erik_shot SET deleted_at = NULL, updated_at = now() "
                        "WHERE id = :id AND tenant_id = :tid AND deleted_at IS NOT NULL "
                        "RETURNING id"
                    ),
                    {"id": shot_id, "tid": tenant_id},
                )
                restored = restored or updated_id is not None
        if restored and scene_id is not None:
            storyboard_service._relink_scene(session, scene_id)
        _audit_failed(session, tenant_id, task, scene_id, "enqueue_failed")


def _task_tenant(task_id: uuid.UUID) -> uuid.UUID | None:
    with SessionLocal() as session:
        tenant_id: uuid.UUID | None = session.scalar(
            text("SELECT tenant_id FROM erik_generation_task WHERE id = :id"), {"id": task_id}
        )
    return tenant_id


def _scene_id_of(task: Any) -> uuid.UUID | None:
    snapshot = task.input_snapshot or {}
    raw = snapshot.get("scene_id") if isinstance(snapshot, dict) else None
    if not isinstance(raw, str):
        return None
    try:
        return uuid.UUID(raw)
    except ValueError:
        return None


def _audit_failed(
    session: Session,
    tenant_id: uuid.UUID,
    task: Any,
    scene_id: uuid.UUID | None,
    error_code: str,
) -> None:
    meta: dict[str, Any] = {"task_id": str(task.id), "status": "failed", "error_code": error_code}
    if scene_id is not None:
        meta["scene_id"] = str(scene_id)
    audit(
        session, tenant_id=tenant_id, actor_id=task.created_by,
        action="storyboard.generate_failed", target_type="scene",
        target_id=scene_id, meta=meta,
    )


def _create_draft_shots(
    session: Session, tenant_id: uuid.UUID, task: Any, scene: Scene, draft: StoryboardDraft
) -> list[Shot]:
    shots: list[Shot] = []
    for item in draft.shots:
        # character_names has no shot column yet; asset binding arrives with A6.
        fields = item.model_dump(exclude={"character_names"})
        shots.append(
            storyboard_service.create_shot(
                session, tenant_id=tenant_id, episode_id=scene.episode_id, scene_id=scene.id,
                order_no=None, status="storyboard_ready", actor_id=task.created_by, **fields,
            )
        )
    scene.status = "storyboard_ready"
    scene.updated_at = datetime.now(timezone.utc)
    session.flush()
    audit(
        session, tenant_id=tenant_id, actor_id=task.created_by,
        action="storyboard.generated", target_type="scene", target_id=scene.id,
        meta={"scene_id": str(scene.id), "shot_count": len(shots), "task_id": str(task.id)},
    )
    return shots


def _output_hook(
    session: Session,
    tenant_id: uuid.UUID,
    task: Any,
    scene: Scene,
) -> text_call.OutputHook:
    invalid_retried = False

    def _fail(error_code: str, error: str) -> text_call.OutputDecision:
        return text_call.OutputDecision(action="fail", error_code=error_code, error=error)

    def _check(content: str) -> text_call.OutputDecision:
        nonlocal invalid_retried
        try:
            draft = StoryboardDraft.model_validate(json.loads(content))
        except (json.JSONDecodeError, ValidationError, TypeError):
            if invalid_retried:
                return _fail("invalid", _INVALID_ERROR)
            invalid_retried = True
            return text_call.OutputDecision(
                action="retry", error_code="invalid", error=_INVALID_ERROR
            )
        record = moderation_service.guard_text(
            session,
            tenant_id=tenant_id,
            project_id=task.project_id,
            target_type="storyboard",
            target_id=scene.id,
            text=content,
            direction="output",
        )
        if record.status != "passed":
            return _fail("moderation_blocked", _BLOCKED_ERROR)
        _lock_episode(session, scene.episode_id)
        if not _replace_requested(task) and storyboard_service.list_shots(
            session, tenant_id, scene.id
        ):
            return _fail("invalid", _SCENE_HAS_SHOTS_ERROR)
        limit = resolve_entitlements(session, tenant_id).limits.max_shots_per_episode
        existing = common.episode_alive_shots(session, tenant_id, scene.episode_id)
        if common.quota_exceeded(existing, len(draft.shots), limit):
            return _fail("invalid", _QUOTA_ERROR)
        _create_draft_shots(session, tenant_id, task, scene, draft)
        return text_call.OutputDecision()

    return _check


def _execute(
    session: Session, tenant_id: uuid.UUID, task: Any
) -> tuple[uuid.UUID, uuid.UUID] | None:
    scene_id = _scene_id_of(task)

    def _fail_missing(error: str) -> None:
        task_service.fail_task(session, task, error_code="invalid", error=error)
        _audit_failed(session, tenant_id, task, scene_id, "invalid")

    if scene_id is None or task.episode_id is None:
        _fail_missing("Task has no scene")
        return None
    try:
        scene = storyboard_service.get_scene(session, tenant_id, scene_id)
    except AppError:
        _fail_missing("Scene not found")
        return None
    if scene.episode_id != task.episode_id:
        _fail_missing("Scene not found")
        return None
    if not _replace_requested(task) and storyboard_service.list_shots(
        session, tenant_id, scene.id
    ):
        _fail_missing(_SCENE_HAS_SHOTS_ERROR)
        return None
    hook = _output_hook(session, tenant_id, task, scene)
    result = text_call.run_text_task(session, task, on_output=hook, raise_errors=False)
    if result is None:
        _audit_failed(
            session, tenant_id, task, scene.id, task.error_code or "failed"
        )
        return None
    return task.project_id, scene.id


def _containment_error(exc: Exception) -> tuple[str, str]:
    if isinstance(exc, AppError):
        if exc.code == "MODERATION_FAILED":
            return "moderation_failed", exc.message
        if exc.code == "INSUFFICIENT_CREDITS":
            return "insufficient_credits", exc.message
        return exc.code.lower(), exc.message
    return "internal", "Unexpected worker error"


def _contain_failure(tenant_id: uuid.UUID, task_id: uuid.UUID, exc: Exception) -> None:
    error_code, error = _containment_error(exc)
    logger.exception(
        "storyboard generation task failed",
        extra={"task_id": str(task_id), "error_code": error_code},
    )
    with with_tenant(tenant_id) as session:
        task = task_service.claim_task(session, task_id)
        if task is None:
            return
        task_service.fail_task(session, task, error_code=error_code, error=error)
        _audit_failed(session, tenant_id, task, _scene_id_of(task), error_code)


def run_generate_scene(task_id: uuid.UUID) -> None:
    """Claim and run one storyboard task; failures are persisted, not left stuck."""
    tenant_id = _task_tenant(task_id)
    if tenant_id is None:
        logger.warning("storyboard task not found", extra={"task_id": str(task_id)})
        return
    published: tuple[uuid.UUID, uuid.UUID] | None = None
    try:
        with with_tenant(tenant_id) as session:
            task = task_service.claim_task(session, task_id)
            if task is None:
                return
            published = _execute(session, tenant_id, task)
    except Exception as exc:
        # The API request already committed the task row, so a rolled-back claim
        # would leave the task queued; fail it in a fresh transaction instead.
        _contain_failure(tenant_id, task_id, exc)
        return
    if published is not None:
        project_id, scene_id = published
        publish_event(
            project_id,
            {
                "type": "scene.storyboard_ready",
                "project_id": str(project_id),
                "entity_id": str(scene_id),
                "status": "storyboard_ready",
            },
        )
