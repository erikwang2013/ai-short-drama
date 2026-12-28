# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Episode CRUD, script import and permission lookup (session + tenant scoped)."""

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy import text as sql_text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.entitlements import resolve_entitlements
from app.core.errors import AppError
from app.core.soft_delete import get_alive_or_404
from app.modules.v1.project.models import Episode, Project, ProjectMember

EPISODE_UPDATABLE_FIELDS = frozenset({"title", "summary", "budget_credits"})


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _alive_episode(session: Session, tenant_id: uuid.UUID, episode_id: uuid.UUID) -> Episode:
    # Episodes of a soft-deleted project are inaccessible until the project returns.
    episode: Episode | None = session.scalar(
        select(Episode)
        .join(Project, Project.id == Episode.project_id)
        .where(
            Episode.id == episode_id,
            Episode.tenant_id == tenant_id,
            Episode.deleted_at.is_(None),
            Project.tenant_id == tenant_id,
            Project.deleted_at.is_(None),
        )
    )
    if episode is None:
        raise AppError("NOT_FOUND", "Episode not found", 404)
    return episode


def _assert_order_free(
    session: Session,
    tenant_id: uuid.UUID,
    project_id: uuid.UUID,
    order_no: int,
    *,
    exclude_id: uuid.UUID | None = None,
) -> None:
    stmt = select(Episode.id).where(
        Episode.project_id == project_id,
        Episode.tenant_id == tenant_id,
        Episode.deleted_at.is_(None),
        Episode.order_no == order_no,
    )
    if exclude_id is not None:
        stmt = stmt.where(Episode.id != exclude_id)
    if session.scalar(stmt) is not None:
        raise AppError("CONFLICT", "Episode order_no already exists", 409)


def project_roles_for_episode(
    session: Session,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    episode_id: uuid.UUID,
    *,
    deleted: bool,
) -> set[str] | None:
    """Caller's project roles if the episode is visible in its expected state, else None."""
    stmt = (
        select(Episode.project_id)
        .join(Project, Project.id == Episode.project_id)
        .where(
            Episode.id == episode_id,
            Episode.tenant_id == tenant_id,
            Project.tenant_id == tenant_id,
            Project.deleted_at.is_(None),
            Episode.deleted_at.is_not(None) if deleted else Episode.deleted_at.is_(None),
        )
    )
    project_id = session.scalar(stmt)
    if project_id is None:
        return None
    roles = session.scalars(
        select(ProjectMember.role).where(
            ProjectMember.project_id == project_id,
            ProjectMember.user_id == user_id,
        )
    ).all()
    return set(roles)


def list_episodes(
    session: Session, tenant_id: uuid.UUID, project_id: uuid.UUID
) -> list[Episode]:
    get_alive_or_404(session, Project, project_id, tenant_id)
    return list(
        session.scalars(
            select(Episode)
            .where(
                Episode.project_id == project_id,
                Episode.tenant_id == tenant_id,
                Episode.deleted_at.is_(None),
            )
            .order_by(Episode.order_no, Episode.id)
        ).all()
    )


def create_episode(
    session: Session,
    tenant_id: uuid.UUID,
    project_id: uuid.UUID,
    *,
    order_no: int | None,
    title: str | None,
    summary: str | None,
    budget_credits: Decimal | None,
    actor_id: uuid.UUID | None,
) -> Episode:
    get_alive_or_404(session, Project, project_id, tenant_id)
    if order_no is None:
        # Auto order_no = max alive + 1; gaps left by soft-deletes are reused only when
        # explicit or when the deleted row was the current max.
        current_max = session.scalar(
            select(func.max(Episode.order_no)).where(
                Episode.project_id == project_id,
                Episode.tenant_id == tenant_id,
                Episode.deleted_at.is_(None),
            )
        )
        order_no = (current_max or 0) + 1
    else:
        _assert_order_free(session, tenant_id, project_id, order_no)
    episode = Episode(
        tenant_id=tenant_id,
        project_id=project_id,
        order_no=order_no,
        title=title,
        summary=summary,
        budget_credits=budget_credits,
        script_status="empty",
        status="draft",
    )
    session.add(episode)
    try:
        session.flush()
    except IntegrityError as exc:
        raise AppError("CONFLICT", "Episode order_no already exists", 409) from exc
    audit(
        session,
        tenant_id=tenant_id,
        actor_id=actor_id,
        action="episode.create",
        target_type="episode",
        target_id=episode.id,
        meta={"project_id": str(project_id), "order_no": order_no, "status": episode.status},
    )
    return episode


def get_episode(session: Session, tenant_id: uuid.UUID, episode_id: uuid.UUID) -> Episode:
    return _alive_episode(session, tenant_id, episode_id)


def update_episode(
    session: Session,
    tenant_id: uuid.UUID,
    episode_id: uuid.UUID,
    fields: dict[str, Any],
    actor_id: uuid.UUID | None,
) -> Episode:
    if not fields:
        raise AppError("VALIDATION_ERROR", "No fields to update", 422)
    if set(fields) - EPISODE_UPDATABLE_FIELDS:
        raise AppError("VALIDATION_ERROR", "Field is not updatable", 422)
    episode = _alive_episode(session, tenant_id, episode_id)
    for key, value in fields.items():
        setattr(episode, key, value)
    episode.updated_at = _now()
    audit(
        session,
        tenant_id=tenant_id,
        actor_id=actor_id,
        action="episode.update",
        target_type="episode",
        target_id=episode.id,
        meta={"fields": sorted(fields)},
    )
    session.flush()
    return episode


def soft_delete_episode(
    session: Session,
    tenant_id: uuid.UUID,
    episode_id: uuid.UUID,
    actor_id: uuid.UUID | None,
) -> None:
    episode = _alive_episode(session, tenant_id, episode_id)
    now = _now()
    episode.deleted_at = now
    episode.updated_at = now
    audit(
        session,
        tenant_id=tenant_id,
        actor_id=actor_id,
        action="episode.delete",
        target_type="episode",
        target_id=episode.id,
        meta={"project_id": str(episode.project_id), "order_no": episode.order_no},
    )
    session.flush()


def restore_episode(
    session: Session,
    tenant_id: uuid.UUID,
    episode_id: uuid.UUID,
    actor_id: uuid.UUID | None,
) -> Episode:
    episode = session.scalar(
        select(Episode).where(
            Episode.id == episode_id,
            Episode.tenant_id == tenant_id,
            Episode.deleted_at.is_not(None),
        )
    )
    if episode is None:
        raise AppError("NOT_FOUND", "Episode not found", 404)
    parent_alive = session.scalar(
        select(Project.id).where(
            Project.id == episode.project_id,
            Project.tenant_id == tenant_id,
            Project.deleted_at.is_(None),
        )
    )
    # Restoring into a soft-deleted project stays 404 until the project is restored.
    if parent_alive is None:
        raise AppError("NOT_FOUND", "Project not found", 404)
    _assert_order_free(
        session, tenant_id, episode.project_id, episode.order_no, exclude_id=episode.id
    )
    episode.deleted_at = None
    episode.updated_at = _now()
    audit(
        session,
        tenant_id=tenant_id,
        actor_id=actor_id,
        action="episode.restore",
        target_type="episode",
        target_id=episode.id,
        meta={"project_id": str(episode.project_id), "order_no": episode.order_no},
    )
    session.flush()
    return episode


def import_script(
    session: Session,
    tenant_id: uuid.UUID,
    episode_id: uuid.UUID,
    text: str,
    actor_id: uuid.UUID | None,
) -> Episode:
    # FOR NO KEY UPDATE serializes concurrent imports and structure requests without
    # blocking on in-flight tasks' FK KEY SHARE locks (e.g. credit holds on the episode).
    locked = session.scalar(
        sql_text(
            "SELECT id FROM erik_episode WHERE id = :id AND tenant_id = :tid "
            "AND deleted_at IS NULL FOR NO KEY UPDATE"
        ),
        {"id": episode_id, "tid": tenant_id},
    )
    if locked is None:
        raise AppError("NOT_FOUND", "Episode not found", 404)
    episode = session.get(Episode, episode_id)
    if episode is None:
        raise AppError("NOT_FOUND", "Episode not found", 404)
    if not text.strip():
        raise AppError("VALIDATION_ERROR", "text must not be blank", 422)
    max_chars = resolve_entitlements(session, tenant_id).limits.max_script_chars
    if len(text) > max_chars:
        raise AppError("QUOTA_EXCEEDED", "Script exceeds max_script_chars", 409)
    episode.script_raw = text
    episode.script_status = "imported"
    # Importing new raw text invalidates any previous structured draft.
    episode.structured_script = None
    episode.updated_at = _now()
    audit(
        session,
        tenant_id=tenant_id,
        actor_id=actor_id,
        action="episode.script_import",
        target_type="episode",
        target_id=episode.id,
        meta={"project_id": str(episode.project_id), "status": episode.script_status},
    )
    session.flush()
    return episode


def get_script(session: Session, tenant_id: uuid.UUID, episode_id: uuid.UUID) -> Episode:
    return _alive_episode(session, tenant_id, episode_id)
