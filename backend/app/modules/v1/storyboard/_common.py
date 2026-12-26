# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Shared storyboard constants, lookups, validators and ordering helpers."""

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import bindparam, func, select, text
from sqlalchemy.orm import Session

from app.core.entitlements import resolve_entitlements
from app.core.errors import AppError
from app.modules.v1.storyboard.models import Scene, Shot

SHOT_WRITABLE_FIELDS = frozenset(
    {
        "duration_sec", "shot_size", "camera_angle", "camera_move", "action_desc",
        "dialogue", "emotion", "character_ids", "scene_asset_id", "prop_ids",
        "costume_ids", "ref_image_ids", "prompt", "negative_prompt",
        "continuity_anchor", "budget_credits",
    }
)
SCENE_UPDATABLE_FIELDS = frozenset(
    {"title", "location_desc", "time_of_day", "summary", "scene_asset_id"}
)
SCENE_STATUSES = frozenset({"draft", "storyboard_ready"})
SHOT_STATUSES = frozenset(
    {
        "draft", "storyboard_ready", "assets_bound", "keyframe_generating",
        "keyframe_ready", "video_generating", "video_ready", "continuity_checking",
        "review_pending", "approved", "rendered",
    }
)
RESET_STATUSES = frozenset({"approved", "rendered"})
ARRAY_FIELDS = ("character_ids", "prop_ids", "costume_ids", "ref_image_ids")
NON_NULL_FIELDS = ("duration_sec", "continuity_anchor", *ARRAY_FIELDS)


def now() -> datetime:
    return datetime.now(timezone.utc)


def alive_episode_project_id(
    session: Session, tenant_id: uuid.UUID, episode_id: uuid.UUID
) -> uuid.UUID:
    """Project id of an alive episode under an alive project, else 404."""
    project_id: uuid.UUID | None = session.scalar(
        text(
            "SELECT e.project_id FROM erik_episode e JOIN erik_project p ON p.id = e.project_id "
            "WHERE e.id = :id AND e.tenant_id = :tenant_id AND e.deleted_at IS NULL "
            "AND p.tenant_id = :tenant_id AND p.deleted_at IS NULL"
        ),
        {"id": episode_id, "tenant_id": tenant_id},
    )
    if project_id is None:
        raise AppError("NOT_FOUND", "Episode not found", 404)
    return project_id


def alive_scene(session: Session, tenant_id: uuid.UUID, scene_id: uuid.UUID) -> Scene:
    scene: Scene | None = session.scalar(
        select(Scene).where(
            Scene.id == scene_id, Scene.tenant_id == tenant_id, Scene.deleted_at.is_(None)
        )
    )
    if scene is None:
        raise AppError("NOT_FOUND", "Scene not found", 404)
    alive_episode_project_id(session, tenant_id, scene.episode_id)
    return scene


def scene_alive(session: Session, tenant_id: uuid.UUID, scene_id: uuid.UUID) -> bool:
    found = session.scalar(
        text(
            "SELECT 1 FROM erik_scene WHERE id = :id AND tenant_id = :tenant_id "
            "AND deleted_at IS NULL"
        ),
        {"id": scene_id, "tenant_id": tenant_id},
    )
    return found is not None


def alive_shot(session: Session, tenant_id: uuid.UUID, shot_id: uuid.UUID) -> Shot:
    shot: Shot | None = session.scalar(
        select(Shot).where(
            Shot.id == shot_id, Shot.tenant_id == tenant_id, Shot.deleted_at.is_(None)
        )
    )
    if shot is None:
        raise AppError("NOT_FOUND", "Shot not found", 404)
    if not scene_alive(session, tenant_id, shot.scene_id):
        raise AppError("NOT_FOUND", "Shot not found", 404)
    alive_episode_project_id(session, tenant_id, shot.episode_id)
    return shot


def project_id_for_resource(
    session: Session,
    tenant_id: uuid.UUID,
    kind: str,
    resource_id: uuid.UUID,
    *,
    deleted: bool,
) -> uuid.UUID | None:
    """Project id when a scene/shot exists in the expected soft-delete state."""
    state = "IS NOT NULL" if deleted else "IS NULL"
    if kind == "scene":
        sql = (
            "SELECT e.project_id FROM erik_scene s "
            "JOIN erik_episode e ON e.id = s.episode_id "
            "JOIN erik_project p ON p.id = e.project_id "
            "WHERE s.id = :id AND s.tenant_id = :tenant_id "
            "AND e.tenant_id = :tenant_id AND p.tenant_id = :tenant_id "
            "AND e.deleted_at IS NULL AND p.deleted_at IS NULL "
            "AND s.deleted_at " + state
        )
    else:
        sql = (
            "SELECT sh.project_id FROM erik_shot sh "
            "JOIN erik_scene s ON s.id = sh.scene_id "
            "JOIN erik_episode e ON e.id = sh.episode_id "
            "JOIN erik_project p ON p.id = e.project_id "
            "WHERE sh.id = :id AND sh.tenant_id = :tenant_id "
            "AND s.tenant_id = :tenant_id AND e.tenant_id = :tenant_id "
            "AND p.tenant_id = :tenant_id "
            "AND s.deleted_at IS NULL AND e.deleted_at IS NULL "
            "AND p.deleted_at IS NULL AND sh.deleted_at " + state
        )
    project_id: uuid.UUID | None = session.scalar(
        text(sql), {"id": resource_id, "tenant_id": tenant_id}
    )
    return project_id


def project_roles(
    session: Session, project_id: uuid.UUID, user_id: uuid.UUID
) -> set[str]:
    rows = session.scalars(
        text(
            "SELECT role FROM erik_project_member WHERE project_id = :pid AND user_id = :uid"
        ),
        {"pid": project_id, "uid": user_id},
    ).all()
    return set(rows)


def assert_scene_asset(
    session: Session, tenant_id: uuid.UUID, asset_id: uuid.UUID | None
) -> None:
    if asset_id is None:
        return
    found = session.scalar(
        text(
            "SELECT 1 FROM erik_asset WHERE id = :id AND tenant_id = :tenant_id "
            "AND deleted_at IS NULL"
        ),
        {"id": asset_id, "tenant_id": tenant_id},
    )
    if found is None:
        raise AppError("VALIDATION_ERROR", "scene_asset_id not found", 422)


def _assert_assets(
    session: Session, tenant_id: uuid.UUID, ids: list[uuid.UUID], field: str
) -> None:
    unique = set(ids)
    if not unique:
        return
    stmt = text(
        "SELECT count(*) FROM erik_asset WHERE tenant_id = :tenant_id "
        "AND deleted_at IS NULL AND id IN :ids"
    ).bindparams(bindparam("ids", expanding=True))
    count = session.scalar(stmt, {"tenant_id": tenant_id, "ids": list(unique)})
    if count != len(unique):
        raise AppError("VALIDATION_ERROR", f"{field} references unknown asset", 422)


def _assert_asset_versions(
    session: Session, tenant_id: uuid.UUID, ids: list[uuid.UUID]
) -> None:
    unique = set(ids)
    if not unique:
        return
    stmt = text(
        "SELECT count(*) FROM erik_asset_version av JOIN erik_asset a ON a.id = av.asset_id "
        "WHERE av.tenant_id = :tenant_id AND a.deleted_at IS NULL AND av.id IN :ids"
    ).bindparams(bindparam("ids", expanding=True))
    count = session.scalar(stmt, {"tenant_id": tenant_id, "ids": list(unique)})
    if count != len(unique):
        raise AppError(
            "VALIDATION_ERROR", "ref_image_ids references unknown asset_version", 422
        )


def validate_shot_refs(
    session: Session, tenant_id: uuid.UUID, fields: dict[str, Any]
) -> None:
    if "scene_asset_id" in fields:
        assert_scene_asset(session, tenant_id, fields["scene_asset_id"])
    for field in ("character_ids", "prop_ids", "costume_ids"):
        if fields.get(field):
            _assert_assets(session, tenant_id, fields[field], field)
    if fields.get("ref_image_ids"):
        _assert_asset_versions(session, tenant_id, fields["ref_image_ids"])


def validate_shot_non_null(fields: dict[str, Any]) -> None:
    for field in NON_NULL_FIELDS:
        if field in fields and fields[field] is None:
            raise AppError("VALIDATION_ERROR", f"{field} must not be null", 422)


def validate_shot_fields(fields: dict[str, Any]) -> None:
    if not fields:
        raise AppError("VALIDATION_ERROR", "No fields to update", 422)
    if set(fields) - SHOT_WRITABLE_FIELDS:
        raise AppError("VALIDATION_ERROR", "Field is not updatable", 422)
    validate_shot_non_null(fields)


def assert_scene_order_free(
    session: Session,
    tenant_id: uuid.UUID,
    episode_id: uuid.UUID,
    order_no: int,
    *,
    exclude_id: uuid.UUID | None = None,
) -> None:
    stmt = select(Scene.id).where(
        Scene.episode_id == episode_id,
        Scene.tenant_id == tenant_id,
        Scene.deleted_at.is_(None),
        Scene.order_no == order_no,
    )
    if exclude_id is not None:
        stmt = stmt.where(Scene.id != exclude_id)
    if session.scalar(stmt) is not None:
        raise AppError("CONFLICT", "Scene order_no already exists", 409)


def assert_shot_order_free(
    session: Session, tenant_id: uuid.UUID, scene_id: uuid.UUID, order_no: int
) -> None:
    stmt = select(Shot.id).where(
        Shot.scene_id == scene_id,
        Shot.tenant_id == tenant_id,
        Shot.deleted_at.is_(None),
        Shot.order_no == order_no,
    )
    if session.scalar(stmt) is not None:
        raise AppError("CONFLICT", "Shot order_no already exists", 409)


def lock_episode(session: Session, episode_id: uuid.UUID) -> None:
    """Transaction-scoped episode lock serializes quota counting and shot creation."""
    # FOR NO KEY UPDATE still serializes quota writers with each other, while not
    # conflicting with the FOR KEY SHARE locks held by in-flight workers referencing
    # this episode (which would otherwise block a direct shot write for the whole
    # duration of an LLM/video task transaction).
    row = session.execute(
        text("SELECT id FROM erik_episode WHERE id = :eid FOR NO KEY UPDATE"),
        {"eid": episode_id},
    ).first()
    if row is None:
        raise AppError("NOT_FOUND", "Episode not found", 404)


def episode_alive_shots(
    session: Session,
    tenant_id: uuid.UUID,
    episode_id: uuid.UUID,
    exclude_scene_ids: set[uuid.UUID] | None = None,
) -> int:
    stmt = (
        select(func.count())
        .select_from(Shot)
        .where(
            Shot.tenant_id == tenant_id,
            Shot.episode_id == episode_id,
            Shot.deleted_at.is_(None),
        )
    )
    if exclude_scene_ids:
        stmt = stmt.where(Shot.scene_id.notin_(exclude_scene_ids))
    return int(session.scalar(stmt) or 0)


def quota_exceeded(existing: int, new_shots: int, limit: int) -> bool:
    return limit >= 0 and existing + new_shots > limit


def assert_shot_quota(
    session: Session,
    tenant_id: uuid.UUID,
    episode_id: uuid.UUID,
    new_shots: int = 1,
    *,
    exclude_scene_ids: set[uuid.UUID] | None = None,
) -> None:
    """Caller must hold the episode row lock."""
    limit = resolve_entitlements(session, tenant_id).limits.max_shots_per_episode
    existing = episode_alive_shots(session, tenant_id, episode_id, exclude_scene_ids)
    if quota_exceeded(existing, new_shots, limit):
        raise AppError("QUOTA_EXCEEDED", "Episode shot limit exceeded", 409)


def scene_shots(session: Session, tenant_id: uuid.UUID, scene_id: uuid.UUID) -> list[Shot]:
    return list(
        session.scalars(
            select(Shot)
            .where(
                Shot.scene_id == scene_id,
                Shot.tenant_id == tenant_id,
                Shot.deleted_at.is_(None),
            )
            .order_by(Shot.order_no, Shot.id)
        ).all()
    )
