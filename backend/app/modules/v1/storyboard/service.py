# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Storyboard service: shot CRUD, optimistic lock, ordering, batch update (tenant scoped)."""

import copy
import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.errors import AppError
from app.modules.v1.storyboard import _common as common
from app.modules.v1.storyboard._common import (
    SHOT_WRITABLE_FIELDS,
    project_id_for_resource,
    project_roles,
)
from app.modules.v1.storyboard._scene_service import (
    create_scene,
    get_scene,
    list_scenes,
    restore_scene,
    soft_delete_scene,
    update_scene,
)
from app.modules.v1.storyboard.models import Shot

__all__ = [
    "SHOT_WRITABLE_FIELDS",
    "apply_shot_patch",
    "batch_update_shots",
    "create_scene",
    "create_shot",
    "duplicate_shot",
    "get_scene",
    "get_shot",
    "list_scenes",
    "list_shots",
    "project_id_for_resource",
    "project_roles",
    "reorder_shots",
    "restore_scene",
    "restore_shot",
    "set_shot_locked",
    "soft_delete_scene",
    "soft_delete_shot",
    "update_scene",
    "update_shot",
]


def _relink_scene(session: Session, scene_id: uuid.UUID) -> list[Shot]:
    """Recompute prev/next pointers for the alive shots of a scene (RLS scopes tenant)."""
    shots = list(
        session.scalars(
            select(Shot)
            .where(Shot.scene_id == scene_id, Shot.deleted_at.is_(None))
            .order_by(Shot.order_no, Shot.id)
        ).all()
    )
    for index, item in enumerate(shots):
        prev_id = shots[index - 1].id if index > 0 else None
        next_id = shots[index + 1].id if index + 1 < len(shots) else None
        if item.prev_shot_id != prev_id or item.next_shot_id != next_id:
            item.prev_shot_id = prev_id
            item.next_shot_id = next_id
    session.flush()
    return shots


def create_shot(
    session: Session,
    tenant_id: uuid.UUID,
    episode_id: uuid.UUID,
    scene_id: uuid.UUID,
    *,
    order_no: int | None = None,
    status: str = "draft",
    actor_id: uuid.UUID | None = None,
    **fields: Any,
) -> Shot:
    project_id = common.alive_episode_project_id(session, tenant_id, episode_id)
    scene = common.alive_scene(session, tenant_id, scene_id)
    if scene.episode_id != episode_id:
        raise AppError("NOT_FOUND", "Scene not found", 404)
    if status not in common.SHOT_STATUSES:
        raise AppError("VALIDATION_ERROR", "Invalid shot status", 422)
    if set(fields) - SHOT_WRITABLE_FIELDS:
        raise AppError("VALIDATION_ERROR", "Field is not writable", 422)
    common.validate_shot_non_null(fields)
    common.validate_shot_refs(session, tenant_id, fields)
    common.lock_episode(session, episode_id)
    common.assert_shot_quota(session, tenant_id, episode_id)
    if order_no is None:
        current_max = session.scalar(
            select(func.max(Shot.order_no)).where(
                Shot.scene_id == scene_id,
                Shot.tenant_id == tenant_id,
                Shot.deleted_at.is_(None),
            )
        )
        order_no = (current_max or 0) + 1
    elif order_no < 1:
        raise AppError("VALIDATION_ERROR", "order_no must be positive", 422)
    else:
        common.assert_shot_order_free(session, tenant_id, scene_id, order_no)
    shot = Shot(
        tenant_id=tenant_id,
        project_id=project_id,
        episode_id=episode_id,
        scene_id=scene_id,
        order_no=order_no,
        duration_sec=fields.get("duration_sec", Decimal("3")),
        shot_size=fields.get("shot_size"),
        camera_angle=fields.get("camera_angle"),
        camera_move=fields.get("camera_move"),
        action_desc=fields.get("action_desc"),
        dialogue=fields.get("dialogue"),
        emotion=fields.get("emotion"),
        character_ids=list(fields.get("character_ids", [])),
        scene_asset_id=fields.get("scene_asset_id"),
        prop_ids=list(fields.get("prop_ids", [])),
        costume_ids=list(fields.get("costume_ids", [])),
        ref_image_ids=list(fields.get("ref_image_ids", [])),
        prompt=fields.get("prompt"),
        negative_prompt=fields.get("negative_prompt"),
        continuity_anchor=copy.deepcopy(fields.get("continuity_anchor", {})),
        budget_credits=fields.get("budget_credits"),
        status=status,
        rev=1,
        locked=False,
    )
    session.add(shot)
    try:
        session.flush()
    except IntegrityError as exc:
        raise AppError("CONFLICT", "Shot could not be created", 409) from exc
    _relink_scene(session, scene_id)
    audit(
        session, tenant_id=tenant_id, actor_id=actor_id, action="shot.create",
        target_type="shot", target_id=shot.id,
        meta={
            "scene_id": str(scene_id),
            "episode_id": str(episode_id),
            "order_no": order_no,
            "status": status,
        },
    )
    return shot


def list_shots(session: Session, tenant_id: uuid.UUID, scene_id: uuid.UUID) -> list[Shot]:
    common.alive_scene(session, tenant_id, scene_id)
    return common.scene_shots(session, tenant_id, scene_id)


def get_shot(session: Session, tenant_id: uuid.UUID, shot_id: uuid.UUID) -> Shot:
    return common.alive_shot(session, tenant_id, shot_id)


def apply_shot_patch(
    session: Session,
    shot: Shot,
    fields: dict[str, Any],
    rev: int,
    *,
    actor_id: uuid.UUID | None = None,
) -> Shot:
    """CAS patch: locked -> SHOT_LOCKED, rev mismatch -> STALE_WRITE; bumps rev."""
    common.validate_shot_fields(fields)
    if shot.locked:
        raise AppError("SHOT_LOCKED", "Shot is locked", 409)
    if rev != shot.rev:
        raise AppError("STALE_WRITE", "Shot rev does not match If-Match", 409)
    common.validate_shot_refs(session, shot.tenant_id, fields)
    values: dict[str, Any] = dict(fields)
    values["rev"] = rev + 1
    values["updated_at"] = common.now()
    if shot.status in common.RESET_STATUSES:
        values["status"] = "storyboard_ready"
        values["last_error"] = None
        values["failed_stage"] = None
    matched = session.scalar(
        update(Shot)
        .where(
            Shot.id == shot.id,
            Shot.rev == rev,
            Shot.locked.is_(False),
            Shot.deleted_at.is_(None),
        )
        .values(**values)
        .returning(Shot.id)
        .execution_options(synchronize_session=False)
    )
    if matched is None:
        session.refresh(shot)
        if shot.locked:
            raise AppError("SHOT_LOCKED", "Shot is locked", 409)
        raise AppError("STALE_WRITE", "Shot rev does not match If-Match", 409)
    session.refresh(shot)
    audit(
        session, tenant_id=shot.tenant_id, actor_id=actor_id, action="shot.update",
        target_type="shot", target_id=shot.id, meta={"fields": sorted(fields)},
    )
    return shot


def update_shot(
    session: Session,
    tenant_id: uuid.UUID,
    shot_id: uuid.UUID,
    rev: int,
    fields: dict[str, Any],
    actor_id: uuid.UUID | None,
) -> Shot:
    common.validate_shot_fields(fields)
    shot = common.alive_shot(session, tenant_id, shot_id)
    return apply_shot_patch(session, shot, fields, rev, actor_id=actor_id)


def soft_delete_shot(
    session: Session, tenant_id: uuid.UUID, shot_id: uuid.UUID, actor_id: uuid.UUID | None
) -> None:
    shot = common.alive_shot(session, tenant_id, shot_id)
    if shot.locked:
        raise AppError("SHOT_LOCKED", "Shot is locked", 409)
    now = common.now()
    shot.deleted_at = now
    shot.updated_at = now
    session.flush()
    _relink_scene(session, shot.scene_id)
    audit(
        session, tenant_id=tenant_id, actor_id=actor_id, action="shot.delete",
        target_type="shot", target_id=shot.id,
        meta={
            "scene_id": str(shot.scene_id),
            "episode_id": str(shot.episode_id),
            "order_no": shot.order_no,
        },
    )


def restore_shot(
    session: Session, tenant_id: uuid.UUID, shot_id: uuid.UUID, actor_id: uuid.UUID | None
) -> Shot:
    shot: Shot | None = session.scalar(
        select(Shot).where(
            Shot.id == shot_id,
            Shot.tenant_id == tenant_id,
            Shot.deleted_at.is_not(None),
        )
    )
    if shot is None:
        raise AppError("NOT_FOUND", "Shot not found", 404)
    # Shot cannot return while its scene/episode/project is trashed; its stored
    # order_no must still be free among alive shots.
    if not common.scene_alive(session, tenant_id, shot.scene_id):
        raise AppError("NOT_FOUND", "Shot not found", 404)
    common.alive_episode_project_id(session, tenant_id, shot.episode_id)
    common.lock_episode(session, shot.episode_id)
    common.assert_shot_quota(session, tenant_id, shot.episode_id)
    common.assert_shot_order_free(session, tenant_id, shot.scene_id, shot.order_no)
    shot.deleted_at = None
    shot.updated_at = common.now()
    try:
        session.flush()
    except IntegrityError as exc:
        raise AppError("CONFLICT", "Shot order_no already exists", 409) from exc
    _relink_scene(session, shot.scene_id)
    audit(
        session, tenant_id=tenant_id, actor_id=actor_id, action="shot.restore",
        target_type="shot", target_id=shot.id,
        meta={
            "scene_id": str(shot.scene_id),
            "episode_id": str(shot.episode_id),
            "order_no": shot.order_no,
        },
    )
    return shot


def duplicate_shot(
    session: Session, tenant_id: uuid.UUID, shot_id: uuid.UUID, actor_id: uuid.UUID | None
) -> Shot:
    source = common.alive_shot(session, tenant_id, shot_id)
    common.lock_episode(session, source.episode_id)
    common.assert_shot_quota(session, tenant_id, source.episode_id)
    current_max = session.scalar(
        select(func.max(Shot.order_no)).where(
            Shot.scene_id == source.scene_id,
            Shot.tenant_id == tenant_id,
            Shot.deleted_at.is_(None),
        )
    )
    order_no = (current_max or 0) + 1
    new_shot = Shot(
        tenant_id=tenant_id,
        project_id=source.project_id,
        episode_id=source.episode_id,
        scene_id=source.scene_id,
        order_no=order_no,
        duration_sec=source.duration_sec,
        shot_size=source.shot_size,
        camera_angle=source.camera_angle,
        camera_move=source.camera_move,
        action_desc=source.action_desc,
        dialogue=source.dialogue,
        emotion=source.emotion,
        character_ids=list(source.character_ids),
        scene_asset_id=source.scene_asset_id,
        prop_ids=list(source.prop_ids),
        costume_ids=list(source.costume_ids),
        ref_image_ids=list(source.ref_image_ids),
        prompt=source.prompt,
        negative_prompt=source.negative_prompt,
        continuity_anchor=copy.deepcopy(source.continuity_anchor),
        budget_credits=source.budget_credits,
        status="storyboard_ready",
        rev=1,
        locked=False,
    )
    session.add(new_shot)
    try:
        session.flush()
    except IntegrityError as exc:
        raise AppError("CONFLICT", "Shot order_no already exists", 409) from exc
    _relink_scene(session, source.scene_id)
    audit(
        session, tenant_id=tenant_id, actor_id=actor_id, action="shot.duplicate",
        target_type="shot", target_id=new_shot.id,
        meta={
            "source_shot_id": str(source.id),
            "new_shot_id": str(new_shot.id),
            "order_no": order_no,
        },
    )
    return new_shot


def set_shot_locked(
    session: Session,
    tenant_id: uuid.UUID,
    shot_id: uuid.UUID,
    locked: bool,
    actor_id: uuid.UUID | None,
) -> Shot:
    shot = common.alive_shot(session, tenant_id, shot_id)
    shot.locked = locked
    shot.updated_at = common.now()
    audit(
        session, tenant_id=tenant_id, actor_id=actor_id,
        action="shot.lock" if locked else "shot.unlock",
        target_type="shot", target_id=shot.id, meta={"locked": locked},
    )
    session.flush()
    return shot


def reorder_shots(
    session: Session,
    tenant_id: uuid.UUID,
    scene_id: uuid.UUID,
    shot_ids: list[uuid.UUID],
    actor_id: uuid.UUID | None,
) -> list[Shot]:
    scene = common.alive_scene(session, tenant_id, scene_id)
    common.lock_episode(session, scene.episode_id)
    alive = common.scene_shots(session, tenant_id, scene_id)
    if any(item.locked for item in alive):
        raise AppError("SHOT_LOCKED", "Shot is locked", 409)
    by_id = {item.id: item for item in alive}
    if len(shot_ids) != len(by_id) or set(shot_ids) != set(by_id):
        raise AppError("VALIDATION_ERROR", "shot_ids must match alive shots in scene", 422)
    # Two-phase update avoids intermediate unique violations on (scene_id, order_no):
    # first move every alive shot to a distinct negative value, then assign 1..n.
    session.execute(
        update(Shot)
        .where(Shot.scene_id == scene_id, Shot.deleted_at.is_(None))
        .values(order_no=-Shot.order_no)
        .execution_options(synchronize_session=False)
    )
    for order_no, shot_id in enumerate(shot_ids, start=1):
        session.execute(
            update(Shot)
            .where(
                Shot.id == shot_id,
                Shot.scene_id == scene_id,
                Shot.deleted_at.is_(None),
            )
            .values(order_no=order_no)
            .execution_options(synchronize_session=False)
        )
    session.expire_all()
    _relink_scene(session, scene_id)
    ordered = common.scene_shots(session, tenant_id, scene_id)
    audit(
        session, tenant_id=tenant_id, actor_id=actor_id, action="shot.reorder",
        target_type="scene", target_id=scene_id,
        meta={"scene_id": str(scene_id), "shot_ids": [str(sid) for sid in shot_ids]},
    )
    return ordered


def batch_update_shots(
    session: Session,
    tenant_id: uuid.UUID,
    episode_id: uuid.UUID,
    items: list[dict[str, Any]],
    actor_id: uuid.UUID | None,
) -> list[Shot]:
    """Apply all shot patches in one transaction; caller rolls back on any error."""
    common.alive_episode_project_id(session, tenant_id, episode_id)
    if not items:
        raise AppError("VALIDATION_ERROR", "items must not be empty", 422)
    shot_ids: list[uuid.UUID] = []
    for item in items:
        shot_id = item["shot_id"]
        if shot_id in shot_ids:
            raise AppError("VALIDATION_ERROR", "Duplicate shot_id in batch", 422)
        shot_ids.append(shot_id)
        common.validate_shot_fields(item["fields"])
    shots: dict[uuid.UUID, Shot] = {}
    for shot_id in shot_ids:
        shot: Shot | None = session.scalar(
            select(Shot).where(
                Shot.id == shot_id,
                Shot.tenant_id == tenant_id,
                Shot.episode_id == episode_id,
                Shot.deleted_at.is_(None),
            )
        )
        if shot is None or not common.scene_alive(session, tenant_id, shot.scene_id):
            raise AppError(
                "NOT_FOUND", "Shot not found", 404, details={"shot_id": str(shot_id)}
            )
        shots[shot_id] = shot
    updated: list[Shot] = []
    for item in items:
        shot = shots[item["shot_id"]]
        try:
            updated.append(
                apply_shot_patch(session, shot, item["fields"], item["rev"], actor_id=actor_id)
            )
        except AppError as exc:
            if exc.code in ("SHOT_LOCKED", "STALE_WRITE"):
                raise AppError(
                    exc.code,
                    exc.message,
                    409,
                    details={"shot_id": str(shot.id), "code": exc.code},
                ) from exc
            raise
    return updated
