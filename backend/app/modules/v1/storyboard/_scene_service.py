# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Scene CRUD service helpers (tenant scoped)."""

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.errors import AppError
from app.modules.v1.storyboard import _common as common
from app.modules.v1.storyboard.models import Scene


def create_scene(
    session: Session,
    tenant_id: uuid.UUID,
    episode_id: uuid.UUID,
    *,
    order_no: int | None = None,
    title: str | None = None,
    location_desc: str | None = None,
    time_of_day: str | None = None,
    summary: str | None = None,
    scene_asset_id: uuid.UUID | None = None,
    status: str = "draft",
    actor_id: uuid.UUID | None = None,
) -> Scene:
    common.alive_episode_project_id(session, tenant_id, episode_id)
    if status not in common.SCENE_STATUSES:
        raise AppError("VALIDATION_ERROR", "Invalid scene status", 422)
    common.assert_scene_asset(session, tenant_id, scene_asset_id)
    if order_no is None:
        current_max = session.scalar(
            select(func.max(Scene.order_no)).where(
                Scene.episode_id == episode_id,
                Scene.tenant_id == tenant_id,
                Scene.deleted_at.is_(None),
            )
        )
        order_no = (current_max or 0) + 1
    elif order_no < 1:
        raise AppError("VALIDATION_ERROR", "order_no must be positive", 422)
    else:
        common.assert_scene_order_free(session, tenant_id, episode_id, order_no)
    scene = Scene(
        tenant_id=tenant_id,
        episode_id=episode_id,
        order_no=order_no,
        title=title,
        location_desc=location_desc,
        time_of_day=time_of_day,
        summary=summary,
        scene_asset_id=scene_asset_id,
        status=status,
    )
    session.add(scene)
    try:
        session.flush()
    except IntegrityError as exc:
        raise AppError("CONFLICT", "Scene order_no already exists", 409) from exc
    audit(
        session, tenant_id=tenant_id, actor_id=actor_id, action="scene.create",
        target_type="scene", target_id=scene.id,
        meta={"episode_id": str(episode_id), "order_no": order_no, "status": status},
    )
    return scene


def list_scenes(
    session: Session, tenant_id: uuid.UUID, episode_id: uuid.UUID
) -> list[Scene]:
    common.alive_episode_project_id(session, tenant_id, episode_id)
    return list(
        session.scalars(
            select(Scene)
            .where(
                Scene.episode_id == episode_id,
                Scene.tenant_id == tenant_id,
                Scene.deleted_at.is_(None),
            )
            .order_by(Scene.order_no, Scene.id)
        ).all()
    )


def get_scene(session: Session, tenant_id: uuid.UUID, scene_id: uuid.UUID) -> Scene:
    return common.alive_scene(session, tenant_id, scene_id)


def update_scene(
    session: Session,
    tenant_id: uuid.UUID,
    scene_id: uuid.UUID,
    fields: dict[str, Any],
    actor_id: uuid.UUID | None,
) -> Scene:
    if not fields:
        raise AppError("VALIDATION_ERROR", "No fields to update", 422)
    if set(fields) - common.SCENE_UPDATABLE_FIELDS:
        raise AppError("VALIDATION_ERROR", "Field is not updatable", 422)
    scene = common.alive_scene(session, tenant_id, scene_id)
    if "scene_asset_id" in fields:
        common.assert_scene_asset(session, tenant_id, fields["scene_asset_id"])
    for key, value in fields.items():
        setattr(scene, key, value)
    scene.updated_at = common.now()
    audit(
        session, tenant_id=tenant_id, actor_id=actor_id, action="scene.update",
        target_type="scene", target_id=scene.id, meta={"fields": sorted(fields)},
    )
    session.flush()
    return scene


def soft_delete_scene(
    session: Session, tenant_id: uuid.UUID, scene_id: uuid.UUID, actor_id: uuid.UUID | None
) -> None:
    scene = common.alive_scene(session, tenant_id, scene_id)
    now = common.now()
    scene.deleted_at = now
    scene.updated_at = now
    audit(
        session, tenant_id=tenant_id, actor_id=actor_id, action="scene.delete",
        target_type="scene", target_id=scene.id,
        meta={"episode_id": str(scene.episode_id), "order_no": scene.order_no},
    )
    session.flush()


def restore_scene(
    session: Session, tenant_id: uuid.UUID, scene_id: uuid.UUID, actor_id: uuid.UUID | None
) -> Scene:
    scene: Scene | None = session.scalar(
        select(Scene).where(
            Scene.id == scene_id,
            Scene.tenant_id == tenant_id,
            Scene.deleted_at.is_not(None),
        )
    )
    if scene is None:
        raise AppError("NOT_FOUND", "Scene not found", 404)
    common.alive_episode_project_id(session, tenant_id, scene.episode_id)
    common.assert_scene_order_free(
        session, tenant_id, scene.episode_id, scene.order_no, exclude_id=scene.id
    )
    scene.deleted_at = None
    scene.updated_at = common.now()
    audit(
        session, tenant_id=tenant_id, actor_id=actor_id, action="scene.restore",
        target_type="scene", target_id=scene.id,
        meta={"episode_id": str(scene.episode_id), "order_no": scene.order_no},
    )
    session.flush()
    return scene
