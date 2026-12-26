# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Project, project member and trash service (session + tenant scoped)."""

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import select, text, tuple_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.errors import AppError
from app.core.pagination import decode_cursor, encode_cursor
from app.core.soft_delete import get_alive_or_404
from app.modules.v1.project.models import Episode, Project, ProjectMember
from app.modules.v1.project.schemas import ProjectMemberOut, TrashItemOut

UPDATABLE_FIELDS = frozenset(
    {"name", "description", "cover_url", "default_style_id", "budget_credits"}
)
MAX_PAGE_SIZE = 100

# app_user/tenant_member are read via raw SQL to avoid importing sibling module
# models (import-linter contract); RLS on tenant_member keeps it tenant-scoped.
_TENANT_USER_SQL = text(
    "SELECT u.id, u.email, u.display_name "
    "FROM erik_tenant_member tm JOIN erik_app_user u ON u.id = tm.user_id "
    "WHERE tm.tenant_id = :tenant_id AND tm.user_id = :user_id"
)
_MEMBERS_SQL = text(
    "SELECT pm.user_id, u.email, u.display_name, pm.role, pm.created_at "
    "FROM erik_project_member pm JOIN erik_app_user u ON u.id = pm.user_id "
    "WHERE pm.project_id = :project_id ORDER BY pm.created_at, pm.user_id"
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _assert_default_style(
    session: Session, tenant_id: uuid.UUID, asset_id: uuid.UUID | None
) -> None:
    # FK alone would allow another tenant's asset; asset RLS + tenant filter prevent it.
    if asset_id is None:
        return
    found = session.scalar(
        text(
            "SELECT 1 FROM erik_asset "
            "WHERE id = :id AND tenant_id = :tenant_id AND deleted_at IS NULL"
        ),
        {"id": asset_id, "tenant_id": tenant_id},
    )
    if found is None:
        raise AppError("VALIDATION_ERROR", "default_style_id not found", 422)


def create_project(
    session: Session,
    tenant_id: uuid.UUID,
    *,
    name: str,
    description: str | None = None,
    cover_url: str | None = None,
    default_style_id: uuid.UUID | None = None,
    budget_credits: Decimal | None = None,
    created_by: uuid.UUID | None = None,
) -> Project:
    _assert_default_style(session, tenant_id, default_style_id)
    project = Project(
        tenant_id=tenant_id,
        name=name,
        description=description,
        cover_url=cover_url,
        default_style_id=default_style_id,
        budget_credits=budget_credits,
        status="active",
        created_by=created_by,
    )
    session.add(project)
    session.flush()
    audit(
        session,
        tenant_id=tenant_id,
        actor_id=created_by,
        action="project.create",
        target_type="project",
        target_id=project.id,
        meta={"status": project.status},
    )
    return project


def get_project(session: Session, tenant_id: uuid.UUID, project_id: uuid.UUID) -> Project:
    return get_alive_or_404(session, Project, project_id, tenant_id)


def update_project(
    session: Session,
    tenant_id: uuid.UUID,
    project_id: uuid.UUID,
    fields: dict[str, Any],
    actor_id: uuid.UUID | None,
) -> Project:
    if not fields:
        raise AppError("VALIDATION_ERROR", "No fields to update", 422)
    if set(fields) - UPDATABLE_FIELDS:
        raise AppError("VALIDATION_ERROR", "Field is not updatable", 422)
    project = get_alive_or_404(session, Project, project_id, tenant_id)
    if fields.get("default_style_id") is not None:
        _assert_default_style(session, tenant_id, fields["default_style_id"])
    for key, value in fields.items():
        setattr(project, key, value)
    project.updated_at = _now()
    audit(
        session,
        tenant_id=tenant_id,
        actor_id=actor_id,
        action="project.update",
        target_type="project",
        target_id=project.id,
        meta={"fields": sorted(fields)},
    )
    session.flush()
    return project


def soft_delete_project(
    session: Session,
    tenant_id: uuid.UUID,
    project_id: uuid.UUID,
    actor_id: uuid.UUID | None,
) -> None:
    project = get_alive_or_404(session, Project, project_id, tenant_id)
    now = _now()
    project.deleted_at = now
    project.updated_at = now
    # Cascade the same timestamp to alive descendants so restore can tell them apart
    # from rows deleted individually earlier. scene/shot are raw SQL (model boundary).
    params = {"now": now, "pid": project_id, "tid": tenant_id}
    session.execute(
        text(
            "UPDATE erik_episode SET deleted_at = :now, updated_at = :now "
            "WHERE project_id = :pid AND tenant_id = :tid AND deleted_at IS NULL"
        ),
        params,
    )
    session.execute(
        text(
            "UPDATE erik_scene SET deleted_at = :now, updated_at = :now "
            "WHERE tenant_id = :tid AND deleted_at IS NULL AND episode_id IN ("
            "SELECT id FROM erik_episode WHERE project_id = :pid AND tenant_id = :tid)"
        ),
        params,
    )
    session.execute(
        text(
            "UPDATE erik_shot SET deleted_at = :now, updated_at = :now "
            "WHERE project_id = :pid AND tenant_id = :tid AND deleted_at IS NULL"
        ),
        params,
    )
    audit(
        session,
        tenant_id=tenant_id,
        actor_id=actor_id,
        action="project.delete",
        target_type="project",
        target_id=project.id,
        meta={},
    )
    session.flush()


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def list_projects(
    session: Session,
    tenant_id: uuid.UUID,
    *,
    q: str | None = None,
    status: str | None = None,
    cursor: str | None = None,
    limit: int = 20,
) -> tuple[list[Project], str | None]:
    limit = max(1, min(limit, MAX_PAGE_SIZE))
    stmt = select(Project).where(Project.tenant_id == tenant_id, Project.deleted_at.is_(None))
    if q is not None and q.strip():
        pattern = f"%{_escape_like(q.strip())}%"
        stmt = stmt.where(
            Project.name.ilike(pattern, escape="\\")
            | Project.description.ilike(pattern, escape="\\")
        )
    if status is not None:
        stmt = stmt.where(Project.status == status)
    if cursor is not None:
        created_at, last_id = decode_cursor(cursor)
        stmt = stmt.where(tuple_(Project.created_at, Project.id) < tuple_(created_at, last_id))
    stmt = stmt.order_by(Project.created_at.desc(), Project.id.desc()).limit(limit + 1)
    fetched = list(session.scalars(stmt).all())
    next_cursor: str | None = None
    if len(fetched) > limit:
        fetched = fetched[:limit]
        last = fetched[-1]
        next_cursor = encode_cursor(last.created_at, last.id)
    return fetched, next_cursor


def restore_project(
    session: Session,
    tenant_id: uuid.UUID,
    project_id: uuid.UUID,
    actor_id: uuid.UUID | None,
) -> Project:
    project = session.scalar(
        select(Project).where(
            Project.id == project_id,
            Project.tenant_id == tenant_id,
            Project.deleted_at.is_not(None),
        )
    )
    if project is None:
        raise AppError("NOT_FOUND", "Project not found", 404)
    cascade_ts = project.deleted_at
    now = _now()
    project.deleted_at = None
    project.updated_at = now
    # Restore only children deleted by the project cascade (same timestamp).
    params = {"ts": cascade_ts, "now": now, "pid": project_id, "tid": tenant_id}
    session.execute(
        text(
            "UPDATE erik_episode SET deleted_at = NULL, updated_at = :now "
            "WHERE project_id = :pid AND tenant_id = :tid AND deleted_at = :ts"
        ),
        params,
    )
    session.execute(
        text(
            "UPDATE erik_scene SET deleted_at = NULL, updated_at = :now "
            "WHERE tenant_id = :tid AND deleted_at = :ts AND episode_id IN ("
            "SELECT id FROM erik_episode WHERE project_id = :pid AND tenant_id = :tid)"
        ),
        params,
    )
    session.execute(
        text(
            "UPDATE erik_shot SET deleted_at = NULL, updated_at = :now "
            "WHERE project_id = :pid AND tenant_id = :tid AND deleted_at = :ts"
        ),
        params,
    )
    audit(
        session,
        tenant_id=tenant_id,
        actor_id=actor_id,
        action="project.restore",
        target_type="project",
        target_id=project.id,
        meta={},
    )
    session.flush()
    return project


def list_trash(
    session: Session,
    tenant_id: uuid.UUID,
    *,
    project_id: uuid.UUID | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[TrashItemOut]:
    # Scenes/shots are read via raw SQL (no sibling model imports); assets join later.
    items: list[TrashItemOut] = []
    p_stmt = select(Project).where(
        Project.tenant_id == tenant_id, Project.deleted_at.is_not(None)
    )
    if project_id is not None:
        p_stmt = p_stmt.where(Project.id == project_id)
    for project in session.scalars(p_stmt).all():
        if project.deleted_at is not None:
            items.append(
                TrashItemOut(
                    type="project",
                    id=project.id,
                    name=project.name,
                    deleted_at=project.deleted_at,
                )
            )
    e_stmt = select(Episode).where(
        Episode.tenant_id == tenant_id, Episode.deleted_at.is_not(None)
    )
    if project_id is not None:
        e_stmt = e_stmt.where(Episode.project_id == project_id)
    for episode in session.scalars(e_stmt).all():
        if episode.deleted_at is not None:
            items.append(
                TrashItemOut(
                    type="episode",
                    id=episode.id,
                    project_id=episode.project_id,
                    title=episode.title,
                    order_no=episode.order_no,
                    deleted_at=episode.deleted_at,
                )
            )
    scene_sql = (
        "SELECT s.id, s.episode_id, e.project_id, s.title, s.order_no, s.deleted_at "
        "FROM erik_scene s JOIN erik_episode e ON e.id = s.episode_id "
        "WHERE s.tenant_id = :tenant_id AND s.deleted_at IS NOT NULL"
    )
    shot_sql = (
        "SELECT sh.id, sh.project_id, sh.episode_id, sh.scene_id, sh.order_no, "
        "sh.deleted_at FROM erik_shot sh "
        "WHERE sh.tenant_id = :tenant_id AND sh.deleted_at IS NOT NULL"
    )
    params: dict[str, Any] = {"tenant_id": tenant_id}
    if project_id is not None:
        scene_sql += " AND e.project_id = :project_id"
        shot_sql += " AND sh.project_id = :project_id"
        params["project_id"] = project_id
    for row in session.execute(text(scene_sql), params).all():
        items.append(
            TrashItemOut(
                type="scene",
                id=row.id,
                project_id=row.project_id,
                episode_id=row.episode_id,
                title=row.title,
                order_no=row.order_no,
                deleted_at=row.deleted_at,
            )
        )
    for row in session.execute(text(shot_sql), params).all():
        items.append(
            TrashItemOut(
                type="shot",
                id=row.id,
                project_id=row.project_id,
                episode_id=row.episode_id,
                scene_id=row.scene_id,
                order_no=row.order_no,
                deleted_at=row.deleted_at,
            )
        )
    items.sort(key=lambda item: (item.deleted_at, item.id), reverse=True)
    limit = max(1, min(limit, MAX_PAGE_SIZE))
    return items[max(0, offset) : max(0, offset) + limit]


def list_members(
    session: Session, tenant_id: uuid.UUID, project_id: uuid.UUID
) -> list[ProjectMemberOut]:
    get_alive_or_404(session, Project, project_id, tenant_id)
    rows = session.execute(_MEMBERS_SQL, {"project_id": project_id}).all()
    return [
        ProjectMemberOut(
            user_id=row.user_id,
            email=row.email,
            display_name=row.display_name,
            role=row.role,
            created_at=row.created_at,
        )
        for row in rows
    ]


def add_member(
    session: Session,
    tenant_id: uuid.UUID,
    project_id: uuid.UUID,
    user_id: uuid.UUID,
    role: str,
    actor_id: uuid.UUID | None,
) -> ProjectMemberOut:
    get_alive_or_404(session, Project, project_id, tenant_id)
    user = session.execute(
        _TENANT_USER_SQL, {"tenant_id": tenant_id, "user_id": user_id}
    ).one_or_none()
    if user is None:
        raise AppError("NOT_FOUND", "User not found", 404)
    if session.get(ProjectMember, (project_id, user_id)) is not None:
        raise AppError("CONFLICT", "User is already a project member", 409)
    now = _now()
    member = ProjectMember(
        project_id=project_id, user_id=user_id, role=role, created_at=now
    )
    session.add(member)
    try:
        session.flush()
    except IntegrityError as exc:
        raise AppError("CONFLICT", "User is already a project member", 409) from exc
    audit(
        session,
        tenant_id=tenant_id,
        actor_id=actor_id,
        action="project.member.add",
        target_type="project_member",
        target_id=user_id,
        meta={"project_id": str(project_id), "user_id": str(user_id), "role": role},
    )
    return ProjectMemberOut(
        user_id=user_id,
        email=user.email,
        display_name=user.display_name,
        role=role,
        created_at=now,
    )


def update_member_role(
    session: Session,
    tenant_id: uuid.UUID,
    project_id: uuid.UUID,
    user_id: uuid.UUID,
    role: str,
    actor_id: uuid.UUID | None,
) -> ProjectMemberOut:
    get_alive_or_404(session, Project, project_id, tenant_id)
    member = session.get(ProjectMember, (project_id, user_id))
    if member is None:
        raise AppError("NOT_FOUND", "Member not found", 404)
    user = session.execute(
        _TENANT_USER_SQL, {"tenant_id": tenant_id, "user_id": user_id}
    ).one_or_none()
    if user is None:
        raise AppError("NOT_FOUND", "Member not found", 404)
    old_role = member.role
    if old_role != role:
        member.role = role
        audit(
            session,
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="project.member.update",
            target_type="project_member",
            target_id=user_id,
            meta={
                "project_id": str(project_id),
                "user_id": str(user_id),
                "old_role": old_role,
                "new_role": role,
            },
        )
        session.flush()
    return ProjectMemberOut(
        user_id=user_id,
        email=user.email,
        display_name=user.display_name,
        role=role,
        created_at=member.created_at,
    )


def remove_member(
    session: Session,
    tenant_id: uuid.UUID,
    project_id: uuid.UUID,
    user_id: uuid.UUID,
    actor_id: uuid.UUID | None,
) -> None:
    get_alive_or_404(session, Project, project_id, tenant_id)
    member = session.get(ProjectMember, (project_id, user_id))
    if member is None:
        raise AppError("NOT_FOUND", "Member not found", 404)
    session.delete(member)
    audit(
        session,
        tenant_id=tenant_id,
        actor_id=actor_id,
        action="project.member.remove",
        target_type="project_member",
        target_id=user_id,
        meta={"project_id": str(project_id), "user_id": str(user_id)},
    )
    session.flush()
