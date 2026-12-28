# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Text overlay CRUD and ASR caption job service (tenant scoped)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from app.core import switches
from app.core.audit import audit
from app.core.errors import AppError
from app.core.file_validation import VIDEO_CONTENT_TYPES
from app.modules.v1.generation import task_service
from app.modules.v1.generation.route_resolver import resolve_candidates
from app.modules.v1.render.models import VideoTextOverlay

MAX_OVERLAYS = 500
CAPTION_PURPOSE = "captions"
_UPDATABLE = frozenset(
    {
        "text",
        "start_ms",
        "end_ms",
        "x",
        "y",
        "anchor",
        "font_size",
        "font_color",
        "background_color",
        "background_opacity",
    }
)


def resolve_episode_project(
    session: Session, tenant_id: uuid.UUID, episode_id: uuid.UUID
) -> dict[str, Any] | None:
    row = session.execute(
        text(
            "SELECT e.id AS episode_id, e.project_id FROM erik_episode e "
            "JOIN erik_project p ON p.id = e.project_id "
            "WHERE e.id = :id AND e.tenant_id = :tid AND e.deleted_at IS NULL "
            "AND p.tenant_id = :tid AND p.deleted_at IS NULL"
        ),
        {"id": episode_id, "tid": tenant_id},
    ).mappings().first()
    if row is None:
        return None
    return {
        "episode_id": uuid.UUID(str(row["episode_id"])),
        "project_id": uuid.UUID(str(row["project_id"])),
    }


def _alive_episode(
    session: Session, tenant_id: uuid.UUID, episode_id: uuid.UUID
) -> dict[str, Any]:
    row = resolve_episode_project(session, tenant_id, episode_id)
    if row is None:
        raise AppError("NOT_FOUND", "Episode not found", 404)
    return row


def _find_overlay(
    session: Session, tenant_id: uuid.UUID, overlay_id: uuid.UUID
) -> VideoTextOverlay | None:
    return session.scalar(
        select(VideoTextOverlay).where(
            VideoTextOverlay.id == overlay_id,
            VideoTextOverlay.tenant_id == tenant_id,
        )
    )


def _get_overlay(
    session: Session, tenant_id: uuid.UUID, overlay_id: uuid.UUID
) -> VideoTextOverlay:
    overlay = _find_overlay(session, tenant_id, overlay_id)
    if overlay is None or resolve_episode_project(
        session, tenant_id, overlay.episode_id
    ) is None:
        raise AppError("NOT_FOUND", "Overlay not found", 404)
    return overlay


def overlay_project_id(
    session: Session, tenant_id: uuid.UUID, overlay_id: uuid.UUID
) -> uuid.UUID | None:
    row = session.execute(
        text(
            "SELECT o.project_id FROM erik_video_text_overlay o "
            "JOIN erik_episode e ON e.id = o.episode_id "
            "JOIN erik_project p ON p.id = e.project_id "
            "WHERE o.id = :oid AND o.tenant_id = :tid AND e.tenant_id = :tid "
            "AND e.deleted_at IS NULL AND p.tenant_id = :tid AND p.deleted_at IS NULL"
        ),
        {"oid": overlay_id, "tid": tenant_id},
    ).first()
    return uuid.UUID(str(row[0])) if row is not None else None


def project_roles(
    session: Session, project_id: uuid.UUID, user_id: uuid.UUID
) -> set[str]:
    rows = session.execute(
        text(
            "SELECT role FROM erik_project_member "
            "WHERE project_id = :pid AND user_id = :uid"
        ),
        {"pid": project_id, "uid": user_id},
    ).scalars().all()
    return {str(role) for role in rows}


def count_overlays(
    session: Session,
    tenant_id: uuid.UUID,
    episode_id: uuid.UUID,
    *,
    exclude_source: str | None = None,
) -> int:
    stmt = select(func.count(VideoTextOverlay.id)).where(
        VideoTextOverlay.tenant_id == tenant_id,
        VideoTextOverlay.episode_id == episode_id,
    )
    if exclude_source is not None:
        stmt = stmt.where(VideoTextOverlay.source != exclude_source)
    return int(session.scalar(stmt) or 0)


def list_overlays(
    session: Session, tenant_id: uuid.UUID, episode_id: uuid.UUID
) -> list[VideoTextOverlay]:
    _alive_episode(session, tenant_id, episode_id)
    return list(
        session.scalars(
            select(VideoTextOverlay)
            .where(
                VideoTextOverlay.tenant_id == tenant_id,
                VideoTextOverlay.episode_id == episode_id,
            )
            .order_by(
                VideoTextOverlay.start_ms,
                VideoTextOverlay.segment_index.asc().nulls_last(),
                VideoTextOverlay.created_at,
                VideoTextOverlay.id,
            )
        ).all()
    )


def create_overlay(
    session: Session,
    *,
    tenant_id: uuid.UUID,
    episode_id: uuid.UUID,
    payload: Any,
    actor_id: uuid.UUID,
) -> VideoTextOverlay:
    episode = _alive_episode(session, tenant_id, episode_id)
    if count_overlays(session, tenant_id, episode_id) >= MAX_OVERLAYS:
        raise AppError("OVERLAY_LIMIT", "Episode overlay limit reached", 409)
    overlay = VideoTextOverlay(
        tenant_id=tenant_id,
        project_id=episode["project_id"],
        episode_id=episode_id,
        source="manual",
        text=payload.text,
        start_ms=payload.start_ms,
        end_ms=payload.end_ms,
        x=payload.x,
        y=payload.y,
        anchor=payload.anchor,
        font_size=payload.font_size,
        font_color=payload.font_color,
        background_color=payload.background_color,
        background_opacity=payload.background_opacity,
        confidence=None,
        language=payload.language,
        segment_index=None,
        created_by=actor_id,
    )
    session.add(overlay)
    session.flush()
    session.refresh(overlay)
    audit(
        session,
        tenant_id=tenant_id,
        actor_id=actor_id,
        action="text_overlay.create",
        target_type="text_overlay",
        target_id=overlay.id,
        meta={
            "overlay_id": str(overlay.id),
            "episode_id": str(episode_id),
            "source": "manual",
        },
    )
    return overlay


def update_overlay(
    session: Session,
    *,
    tenant_id: uuid.UUID,
    overlay_id: uuid.UUID,
    fields: dict[str, Any],
    actor_id: uuid.UUID,
) -> VideoTextOverlay:
    overlay = _get_overlay(session, tenant_id, overlay_id)
    if not fields:
        raise AppError(
            "VALIDATION_ERROR", "At least one field must be provided", 422
        )
    unknown = sorted(set(fields) - _UPDATABLE)
    if unknown:
        raise AppError("VALIDATION_ERROR", f"Unknown overlay field: {unknown[0]}", 422)
    start_ms = fields.get("start_ms", overlay.start_ms)
    end_ms = fields.get("end_ms", overlay.end_ms)
    if end_ms <= start_ms:
        raise AppError(
            "VALIDATION_ERROR", "end_ms must be greater than start_ms", 422
        )
    for name, value in fields.items():
        setattr(overlay, name, value)
    overlay.updated_at = datetime.now(timezone.utc)
    session.flush()
    audit(
        session,
        tenant_id=tenant_id,
        actor_id=actor_id,
        action="text_overlay.update",
        target_type="text_overlay",
        target_id=overlay.id,
        meta={
            "overlay_id": str(overlay.id),
            "episode_id": str(overlay.episode_id),
            "fields": sorted(fields),
        },
    )
    return overlay


def delete_overlay(
    session: Session,
    *,
    tenant_id: uuid.UUID,
    overlay_id: uuid.UUID,
    actor_id: uuid.UUID,
) -> None:
    overlay = _get_overlay(session, tenant_id, overlay_id)
    episode_id = overlay.episode_id
    source = overlay.source
    session.delete(overlay)
    session.flush()
    audit(
        session,
        tenant_id=tenant_id,
        actor_id=actor_id,
        action="text_overlay.delete",
        target_type="text_overlay",
        target_id=overlay_id,
        meta={
            "overlay_id": str(overlay_id),
            "episode_id": str(episode_id),
            "source": source,
        },
    )


def store_asr_segments(
    session: Session,
    *,
    tenant_id: uuid.UUID,
    project_id: uuid.UUID,
    episode_id: uuid.UUID,
    created_by: uuid.UUID | None,
    segments: list[dict[str, Any]],
    language: str | None,
    replace_existing: bool,
) -> int:
    if replace_existing:
        session.execute(
            delete(VideoTextOverlay)
            .where(
                VideoTextOverlay.tenant_id == tenant_id,
                VideoTextOverlay.episode_id == episode_id,
                VideoTextOverlay.source == "asr",
            )
            .execution_options(synchronize_session=False)
        )
    for index, segment in enumerate(segments):
        session.add(
            VideoTextOverlay(
                tenant_id=tenant_id,
                project_id=project_id,
                episode_id=episode_id,
                source="asr",
                text=segment["text"],
                start_ms=segment["start_ms"],
                end_ms=segment["end_ms"],
                x=Decimal("0.5"),
                y=Decimal("0.88"),
                anchor="bottom_center",
                font_size=48,
                font_color="#FFFFFF",
                background_color="#000000",
                background_opacity=Decimal("0.55"),
                confidence=segment.get("confidence"),
                language=language,
                segment_index=index,
                created_by=created_by,
            )
        )
    session.flush()
    return len(segments)


def request_transcribe(
    session: Session,
    *,
    tenant_id: uuid.UUID,
    episode_id: uuid.UUID,
    upload_id: uuid.UUID,
    language: str | None,
    replace_existing: bool,
    actor_id: uuid.UUID,
    idempotency_key: str | None = None,
) -> tuple[Any, bool]:
    switches.assert_enabled(session, "asr_captions")
    episode = _alive_episode(session, tenant_id, episode_id)
    upload = session.execute(
        text(
            "SELECT id, storage_key, content_type, purpose, status FROM erik_upload "
            "WHERE id = :id AND tenant_id = :tid"
        ),
        {"id": upload_id, "tid": tenant_id},
    ).mappings().first()
    if upload is None:
        raise AppError("NOT_FOUND", "Upload not found", 404)
    if upload["status"] != "ready":
        raise AppError("UPLOAD_NOT_READY", "Upload is not ready", 409)
    content_type = str(upload["content_type"] or "").strip().lower()
    if upload["purpose"] != "video" or content_type not in VIDEO_CONTENT_TYPES:
        raise AppError("VALIDATION_ERROR", "Upload must be a video", 422)
    candidates = resolve_candidates(session, tenant_id, "asr", CAPTION_PURPOSE, {})
    params = {
        "upload_id": str(upload_id),
        "language": language,
        "replace_existing": replace_existing,
    }
    input_snapshot = {
        "upload_id": str(upload_id),
        "storage_key": upload["storage_key"],
        "content_type": content_type,
        "language": language,
        "replace_existing": replace_existing,
    }
    task, created = task_service.create_task(
        session,
        tenant_id=tenant_id,
        project_id=episode["project_id"],
        episode_id=episode_id,
        shot_id=None,
        kind="asr",
        purpose=CAPTION_PURPOSE,
        prompt=None,
        negative_prompt=None,
        params=params,
        input_snapshot=input_snapshot,
        candidates=candidates,
        idempotency_key=idempotency_key,
        created_by=actor_id,
    )
    if not created:
        if task.status == "failed" and task.error_code == "enqueue_failed":
            # The previous attempt raised 503 before the task ever ran; retrying the
            # same Idempotency-Key must re-enqueue instead of returning a dead task.
            task.status = "queued"
            task.error = None
            task.error_code = None
            task.started_at = None
            task.finished_at = None
            session.flush()
            return task, True
        return task, False
    audit(
        session,
        tenant_id=tenant_id,
        actor_id=actor_id,
        action="captions.transcribe_requested",
        target_type="episode",
        target_id=episode_id,
        meta={
            "task_id": str(task.id),
            "episode_id": str(episode_id),
            "upload_id": str(upload_id),
        },
    )
    return task, True


def compensate_enqueue_failure(tenant_id: uuid.UUID, task_id: uuid.UUID) -> None:
    from app.core.db import with_tenant

    with with_tenant(tenant_id) as session:
        task = task_service.claim_task(session, task_id)
        if task is None:
            return
        task_service.fail_task(
            session,
            task,
            error_code="enqueue_failed",
            error="Failed to enqueue caption transcription",
        )
        audit(
            session,
            tenant_id=tenant_id,
            actor_id=task.created_by,
            action="captions.failed",
            target_type="episode",
            target_id=task.episode_id,
            meta={
                "task_id": str(task.id),
                "episode_id": str(task.episode_id) if task.episode_id else None,
                "error_code": "enqueue_failed",
            },
        )


def _caption_job(row: Any) -> dict[str, Any]:
    output = row["output"] if isinstance(row["output"], dict) else {}
    params = row["params"] if isinstance(row["params"], dict) else {}
    count = output.get("overlay_count")
    language = output.get("language")
    if not isinstance(language, str) or not language:
        language = params.get("language")
    return {
        "id": row["id"],
        "status": row["status"],
        "error_code": row["error_code"],
        "error": row["error"],
        "language": language if isinstance(language, str) else None,
        "overlay_count": count
        if isinstance(count, int) and not isinstance(count, bool)
        else None,
        "created_at": row["created_at"],
        "started_at": row["started_at"],
        "finished_at": row["finished_at"],
    }


_JOB_COLUMNS = (
    "id, status, error_code, error, params, output, created_at, started_at, finished_at"
)


def list_caption_jobs(
    session: Session, tenant_id: uuid.UUID, episode_id: uuid.UUID
) -> list[dict[str, Any]]:
    _alive_episode(session, tenant_id, episode_id)
    rows = session.execute(
        text(
            f"SELECT {_JOB_COLUMNS} FROM erik_generation_task "
            "WHERE tenant_id = :tid AND episode_id = :eid AND kind = 'asr' "
            "ORDER BY created_at DESC, id DESC LIMIT 50"
        ),
        {"tid": tenant_id, "eid": episode_id},
    ).mappings().all()
    return [_caption_job(row) for row in rows]


def get_caption_job(
    session: Session, tenant_id: uuid.UUID, task_id: uuid.UUID
) -> dict[str, Any]:
    row = session.execute(
        text(
            f"SELECT {_JOB_COLUMNS} FROM erik_generation_task "
            "WHERE id = :id AND tenant_id = :tid AND kind = 'asr'"
        ),
        {"id": task_id, "tid": tenant_id},
    ).mappings().first()
    if row is None:
        raise AppError("NOT_FOUND", "Caption job not found", 404)
    return _caption_job(row)
