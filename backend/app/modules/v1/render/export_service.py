# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Export job creation, listing, download metadata and the render worker runner."""

from __future__ import annotations

import logging
import tempfile
import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core import switches
from app.core.audit import audit
from app.core.config import get_settings
from app.core.db import SessionLocal, with_tenant
from app.core.entitlements import resolve_entitlements
from app.core.errors import AppError
from app.core.file_validation import VIDEO_CONTENT_TYPES
from app.core.storage import add_storage_usage, get_storage, storage_used_bytes
from app.modules.v1.render import ffmpeg_pipeline, presets
from app.modules.v1.render.export_schemas import ExportCreate
from app.modules.v1.render.models import RenderJob

logger = logging.getLogger(__name__)

_GIB = 1024 * 1024 * 1024
_VIDEO_SUFFIXES = {".mp4", ".mov", ".webm", ".mkv", ".m4v"}
_CONTENT_TYPE_SUFFIX = {
    "video/mp4": ".mp4",
    "video/quicktime": ".mov",
    "video/webm": ".webm",
}


def resolve_settings(payload: ExportCreate) -> dict[str, Any]:
    """Fill export settings from platform presets and compute output dimensions."""
    platform = presets.get_platform(payload.platform) if payload.platform else None
    recommended: dict[str, Any] = platform["recommended"] if platform else {}
    resolution: str = payload.resolution or recommended.get("resolution") or "1080p"
    aspect_ratio: str = payload.aspect_ratio or recommended.get("aspect_ratio") or "9:16"
    fps: int = payload.fps if payload.fps is not None else int(recommended.get("fps") or 30)
    fit: str = payload.fit or recommended.get("fit") or "cover"
    if payload.video_bitrate_kbps is not None:
        bitrate: int | None = payload.video_bitrate_kbps
    else:
        raw_bitrate = platform.get("video_bitrate_kbps") if platform else None
        bitrate = int(raw_bitrate) if raw_bitrate is not None else None
    canonical = presets.normalize_resolution(resolution)
    width, height = presets.compute_dimensions(aspect_ratio, canonical)
    return {
        "platform": payload.platform,
        "resolution": canonical,
        "aspect_ratio": aspect_ratio,
        "width": width,
        "height": height,
        "fps": fps,
        "start_frame": payload.start_frame,
        "end_frame": payload.end_frame,
        "fit": fit,
        "video_bitrate_kbps": bitrate,
        "burn_overlays": payload.burn_overlays,
        "include_ai_label": payload.include_ai_label,
        "ai_label_text": payload.ai_label_text,
    }


def _episode_project_id(
    session: Session, tenant_id: uuid.UUID, episode_id: uuid.UUID
) -> uuid.UUID:
    project_id = session.scalar(
        text(
            "SELECT e.project_id FROM erik_episode e "
            "JOIN erik_project p ON p.id = e.project_id "
            "WHERE e.id = :eid AND e.tenant_id = :tid AND e.deleted_at IS NULL "
            "AND p.tenant_id = :tid AND p.deleted_at IS NULL"
        ),
        {"eid": episode_id, "tid": tenant_id},
    )
    if project_id is None:
        raise AppError("NOT_FOUND", "Episode not found", 404)
    return project_id if isinstance(project_id, uuid.UUID) else uuid.UUID(str(project_id))


def _load_source_upload(
    session: Session, tenant_id: uuid.UUID, upload_id: uuid.UUID
) -> dict[str, Any]:
    row = session.execute(
        text(
            "SELECT id, status, purpose, content_type, size_bytes, storage_key, filename "
            "FROM erik_upload WHERE id = :uid AND tenant_id = :tid"
        ),
        {"uid": upload_id, "tid": tenant_id},
    ).mappings().first()
    if row is None:
        raise AppError("NOT_FOUND", "Upload not found", 404)
    if row["status"] != "ready":
        raise AppError("UPLOAD_NOT_READY", "Upload is not ready", 409)
    if row["purpose"] != "video" or row["content_type"] not in VIDEO_CONTENT_TYPES:
        raise AppError("VALIDATION_ERROR", "Source upload must be a video", 422)
    size_bytes = row["size_bytes"]
    return {
        "upload_id": str(row["id"]),
        "storage_key": row["storage_key"],
        "content_type": row["content_type"],
        "size_bytes": int(size_bytes) if size_bytes is not None else None,
        "filename": row["filename"],
    }


def _snapshot_overlays(
    session: Session, tenant_id: uuid.UUID, episode_id: uuid.UUID
) -> list[dict[str, Any]]:
    rows = session.execute(
        text(
            "SELECT id, text, start_ms, end_ms, x, y, anchor, font_size, font_color, "
            "background_color, background_opacity, source, confidence, language, "
            "segment_index FROM erik_video_text_overlay "
            "WHERE episode_id = :eid AND tenant_id = :tid "
            "ORDER BY start_ms, segment_index NULLS LAST, created_at, id"
        ),
        {"eid": episode_id, "tid": tenant_id},
    ).mappings().all()
    overlays: list[dict[str, Any]] = []
    for row in rows:
        confidence = row["confidence"]
        overlays.append(
            {
                "id": str(row["id"]),
                "text": row["text"],
                "start_ms": int(row["start_ms"]),
                "end_ms": int(row["end_ms"]),
                "x": float(row["x"]),
                "y": float(row["y"]),
                "anchor": row["anchor"],
                "font_size": int(row["font_size"]),
                "font_color": row["font_color"],
                "background_color": row["background_color"],
                "background_opacity": float(row["background_opacity"]),
                "source": row["source"],
                "confidence": float(confidence) if confidence is not None else None,
                "language": row["language"],
                "segment_index": row["segment_index"],
            }
        )
    return overlays


def create_export(
    session: Session,
    *,
    tenant_id: uuid.UUID,
    actor_id: uuid.UUID,
    episode_id: uuid.UUID,
    payload: ExportCreate,
) -> RenderJob:
    switches.assert_enabled(session, "video_export")
    tenant_status = session.scalar(
        text("SELECT status FROM erik_tenant WHERE id = :tid"), {"tid": tenant_id}
    )
    if tenant_status is None:
        raise AppError("NOT_FOUND", "Tenant not found", 404)
    if tenant_status != "active":
        raise AppError("TENANT_FROZEN", "Tenant is frozen", 403)
    source = _load_source_upload(session, tenant_id, payload.source_upload_id)
    project_id = _episode_project_id(session, tenant_id, episode_id)
    settings = resolve_settings(payload)
    overlays = _snapshot_overlays(session, tenant_id, episode_id)
    params = {"source": source, "settings": settings, "overlays": overlays}
    job = RenderJob(
        tenant_id=tenant_id,
        project_id=project_id,
        episode_id=episode_id,
        params=params,
        shot_versions=[],
        render_meta={},
        status="queued",
        created_by=actor_id,
    )
    session.add(job)
    session.flush()
    audit(
        session,
        tenant_id=tenant_id,
        actor_id=actor_id,
        action="render.export_requested",
        target_type="render_job",
        target_id=job.id,
        meta={
            "job_id": str(job.id),
            "episode_id": str(episode_id),
            "platform": settings["platform"],
            "resolution": settings["resolution"],
            "aspect_ratio": settings["aspect_ratio"],
            "fps": settings["fps"],
            "width": settings["width"],
            "height": settings["height"],
            "overlay_count": len(overlays),
        },
    )
    session.refresh(job)
    return job


def compensate_enqueue_failure(
    tenant_id: uuid.UUID, job_id: uuid.UUID, actor_id: uuid.UUID | None
) -> None:
    """Mark a queued job failed after the broker enqueue failed."""
    with with_tenant(tenant_id) as session:
        job = session.get(RenderJob, job_id, with_for_update=True)
        if job is None or job.status != "queued":
            return
        job.status = "failed"
        job.error = "enqueue_failed"
        job.finished_at = datetime.now(timezone.utc)
        audit(
            session,
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="render.failed",
            target_type="render_job",
            target_id=job.id,
            meta={
                "job_id": str(job.id),
                "episode_id": str(job.episode_id),
                "error_code": "enqueue_failed",
            },
        )


def list_export_jobs(
    session: Session, tenant_id: uuid.UUID, episode_id: uuid.UUID
) -> list[RenderJob]:
    _episode_project_id(session, tenant_id, episode_id)
    jobs = session.scalars(
        select(RenderJob)
        .where(RenderJob.tenant_id == tenant_id, RenderJob.episode_id == episode_id)
        .order_by(RenderJob.created_at.desc(), RenderJob.id.desc())
        .limit(50)
    ).all()
    return list(jobs)


def get_export_job(
    session: Session, tenant_id: uuid.UUID, job_id: uuid.UUID
) -> RenderJob:
    job = session.scalar(
        select(RenderJob).where(RenderJob.id == job_id, RenderJob.tenant_id == tenant_id)
    )
    if job is None:
        raise AppError("NOT_FOUND", "Render job not found", 404)
    return job


def _task_tenant(job_id: uuid.UUID) -> uuid.UUID | None:
    with SessionLocal() as session:
        tenant_id = session.scalar(
            text("SELECT tenant_id FROM erik_render_job WHERE id = :id"), {"id": job_id}
        )
    if tenant_id is None:
        return None
    return tenant_id if isinstance(tenant_id, uuid.UUID) else uuid.UUID(str(tenant_id))


def _claim_job(
    tenant_id: uuid.UUID, job_id: uuid.UUID
) -> tuple[str, dict[str, Any] | None]:
    lease_s = max(1, int(get_settings().RENDER_JOB_LEASE_S))
    with with_tenant(tenant_id) as session:
        row = session.execute(
            text(
                "UPDATE erik_render_job SET status = 'running', started_at = now(), "
                "error = NULL, finished_at = NULL "
                "WHERE id = :id AND tenant_id = :tid AND ("
                "status IN ('queued', 'failed') OR ("
                "status = 'running' AND (started_at IS NULL OR "
                "started_at < now() - make_interval(secs => :lease)))) "
                "RETURNING id, project_id, episode_id, params, started_at"
            ),
            {"id": job_id, "tid": tenant_id, "lease": lease_s},
        ).mappings().first()
        if row is None:
            status = session.scalar(
                select(RenderJob.status).where(
                    RenderJob.id == job_id, RenderJob.tenant_id == tenant_id
                )
            )
            return ("busy", None) if status == "running" else ("done", None)
        params = row["params"]
        return (
            "claimed",
            {
                "job_id": uuid.UUID(str(row["id"])),
                "project_id": uuid.UUID(str(row["project_id"])),
                "episode_id": uuid.UUID(str(row["episode_id"])),
                "params": params if isinstance(params, dict) else {},
                "started_at": row["started_at"],
            },
        )


def _source_suffix(storage_key: str, content_type: str) -> str:
    suffix = Path(storage_key).suffix.lower()
    if suffix in _VIDEO_SUFFIXES:
        return suffix
    return _CONTENT_TYPE_SUFFIX.get(content_type, ".mp4")


def _render(
    tenant_id: uuid.UUID, job: dict[str, Any], workdir: Path
) -> tuple[str, dict[str, Any], int]:
    cfg = get_settings()
    params = job["params"]
    settings: dict[str, Any] = params.get("settings") or {}
    source: dict[str, Any] = params.get("source") or {}
    overlays: list[dict[str, Any]] = params.get("overlays") or []
    storage = get_storage()
    storage_key = str(source.get("storage_key") or "")
    if not storage_key:
        raise ffmpeg_pipeline.RenderPipelineError(
            "source storage key missing", code="source_missing"
        )
    source_path = workdir / (
        "source" + _source_suffix(storage_key, str(source.get("content_type") or ""))
    )
    try:
        exists = storage.head(storage_key)
    except Exception as exc:
        raise ffmpeg_pipeline.RenderPipelineError(
            "source download failed", code="source_download_failed"
        ) from exc
    if exists is None:
        raise ffmpeg_pipeline.RenderPipelineError(
            "source object missing", code="source_missing"
        )
    try:
        storage.download_file(storage_key, str(source_path))
    except Exception as exc:
        raise ffmpeg_pipeline.RenderPipelineError(
            "source download failed", code="source_download_failed"
        ) from exc

    info = ffmpeg_pipeline.probe_media(str(source_path), ffprobe_bin=cfg.FFPROBE_BIN)
    max_duration = int(cfg.RENDER_MAX_SOURCE_DURATION_S)
    if max_duration > 0 and info.duration_s > max_duration:
        raise ffmpeg_pipeline.RenderPipelineError(
            f"source duration exceeds {max_duration}s", code="duration_too_long"
        )
    source_fps = info.fps if info.fps > 0 else ffmpeg_pipeline.DEFAULT_SOURCE_FPS
    output_path = workdir / "final.mp4"
    args = ffmpeg_pipeline.build_ffmpeg_command(
        source_path=source_path,
        output_path=output_path,
        settings=settings,
        overlays=overlays,
        font_path=cfg.RENDER_FONT_PATH,
        text_dir=workdir / "text",
        ffmpeg_bin=cfg.FFMPEG_BIN,
        source_fps=source_fps,
        job_id=str(job["job_id"]),
        platform=settings.get("platform"),
        has_audio=info.has_audio,
    )
    ffmpeg_pipeline.run_ffmpeg(args)
    out_info = ffmpeg_pipeline.probe_media(
        str(output_path), ffprobe_bin=cfg.FFPROBE_BIN
    )
    output_size = output_path.stat().st_size
    output_key = (
        f"tenants/{tenant_id}/projects/{job['project_id']}/episodes/{job['episode_id']}"
        f"/render/{job['job_id']}/final.mp4"
    )
    try:
        storage.upload_file(output_key, str(output_path), "video/mp4")
    except Exception as exc:
        raise ffmpeg_pipeline.RenderPipelineError(
            "output upload failed", code="upload_failed"
        ) from exc
    meta: dict[str, Any] = {
        "output_key": output_key,
        "font": cfg.RENDER_FONT_PATH,
        "platform": settings.get("platform"),
        "resolution": settings.get("resolution"),
        "aspect_ratio": settings.get("aspect_ratio"),
        "width": out_info.width,
        "height": out_info.height,
        "fps": settings.get("fps"),
        "start_frame": settings.get("start_frame"),
        "end_frame": settings.get("end_frame"),
        "fit": settings.get("fit"),
        "video_bitrate_kbps": settings.get("video_bitrate_kbps"),
        "burn_overlays": settings.get("burn_overlays"),
        "overlay_count": len(overlays),
        "include_ai_label": settings.get("include_ai_label"),
        "ai_label_text": settings.get("ai_label_text"),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "tool": "ffmpeg",
    }
    return output_key, meta, output_size


def _failure_info(exc: Exception) -> tuple[str, str]:
    if isinstance(exc, AppError):
        code = exc.code.lower()
        detail = exc.message
    elif isinstance(exc, ffmpeg_pipeline.RenderPipelineError):
        code = exc.code
        detail = str(exc).strip()
    else:
        code = "internal"
        detail = "Unexpected worker error"
    message = detail or code
    if not message.startswith(code):
        message = f"{code}: {message}"
    return code, message[:500]


def _check_storage_quota(
    session: Session, tenant_id: uuid.UUID, incoming_bytes: int
) -> None:
    # Serialize quota accounting with uploads/completes (same tenant row lock).
    session.execute(
        text("SELECT id FROM erik_tenant WHERE id = :tid FOR UPDATE"), {"tid": tenant_id}
    )
    limit_gb = int(resolve_entitlements(session, tenant_id).limits.storage_gb)
    if limit_gb < 0:
        return
    used = storage_used_bytes(session, tenant_id)
    if used + Decimal(incoming_bytes) > Decimal(limit_gb) * _GIB:
        raise ffmpeg_pipeline.RenderPipelineError(
            "storage quota exceeded", code="quota_exceeded"
        )


def _mark_succeeded(
    tenant_id: uuid.UUID,
    job_id: uuid.UUID,
    output_key: str,
    meta: dict[str, Any],
    duration_ms: int,
    output_size: int,
    *,
    started_at: datetime,
) -> bool:
    with with_tenant(tenant_id) as session:
        job = session.get(RenderJob, job_id, with_for_update=True)
        if job is None or job.status != "running" or job.started_at != started_at:
            return False
        if output_size > 0:
            _check_storage_quota(session, tenant_id, output_size)
        job.status = "succeeded"
        job.output_url = output_key
        job.error = None
        job.duration_ms = duration_ms
        job.finished_at = datetime.now(timezone.utc)
        job.render_meta = {**meta, "duration_ms": duration_ms}
        settings = (job.params or {}).get("settings") or {}
        audit(
            session,
            tenant_id=tenant_id,
            actor_id=job.created_by,
            action="render.succeeded",
            target_type="render_job",
            target_id=job.id,
            meta={
                "job_id": str(job.id),
                "episode_id": str(job.episode_id),
                "platform": settings.get("platform"),
                "resolution": settings.get("resolution"),
                "aspect_ratio": settings.get("aspect_ratio"),
                "fps": settings.get("fps"),
                "width": meta.get("width"),
                "height": meta.get("height"),
                "duration_ms": duration_ms,
            },
        )
        if output_size > 0:
            add_storage_usage(session, tenant_id, output_size)
    return True


def _mark_failed(
    tenant_id: uuid.UUID,
    job_id: uuid.UUID,
    error_code: str,
    error: str,
    duration_ms: int,
    *,
    started_at: datetime,
) -> bool:
    with with_tenant(tenant_id) as session:
        job = session.get(RenderJob, job_id, with_for_update=True)
        if job is None or job.status != "running" or job.started_at != started_at:
            return False
        job.status = "failed"
        job.error = error
        job.duration_ms = duration_ms
        job.finished_at = datetime.now(timezone.utc)
        audit(
            session,
            tenant_id=tenant_id,
            actor_id=job.created_by,
            action="render.failed",
            target_type="render_job",
            target_id=job.id,
            meta={
                "job_id": str(job.id),
                "episode_id": str(job.episode_id),
                "error_code": error_code,
            },
        )
    return True


def run_export_job(job_id: uuid.UUID) -> str:
    """Claim and run one export job; failures are contained on the job row."""
    tenant_id = _task_tenant(job_id)
    if tenant_id is None:
        logger.warning("render job not found", extra={"job_id": str(job_id)})
        return "missing"
    state, claimed = _claim_job(tenant_id, job_id)
    if state != "claimed" or claimed is None:
        return state
    started = time.monotonic()
    output_key: str | None = None
    meta: dict[str, Any] = {}
    output_size = 0
    error_code = ""
    error = ""
    try:
        with with_tenant(tenant_id) as session:
            switches.assert_enabled(session, "video_export")
        with tempfile.TemporaryDirectory(prefix="render-") as tmp:
            output_key, meta, output_size = _render(tenant_id, claimed, Path(tmp))
    except Exception as exc:
        error_code, error = _failure_info(exc)
        logger.warning(
            "render job failed",
            extra={"job_id": str(job_id), "error_code": error_code},
        )
    duration_ms = int((time.monotonic() - started) * 1000)
    started_at = claimed["started_at"]
    if error_code:
        try:
            marked = _mark_failed(
                tenant_id, job_id, error_code, error, duration_ms,
                started_at=started_at,
            )
        except Exception:
            logger.exception(
                "failed to persist render failure", extra={"job_id": str(job_id)}
            )
            return "finalize_error"
        return "failed" if marked else "stale"
    if output_key is None:
        return "done"
    try:
        marked = _mark_succeeded(
            tenant_id, job_id, output_key, meta, duration_ms, output_size,
            started_at=started_at,
        )
    except Exception as exc:
        fail_code, fail_message = _failure_info(exc)
        logger.warning(
            "render finalize failed",
            extra={"job_id": str(job_id), "error_code": fail_code},
        )
        try:
            get_storage().delete([output_key])
        except Exception:
            logger.warning(
                "failed to remove rejected render output",
                extra={"job_id": str(job_id)},
            )
        try:
            _mark_failed(
                tenant_id, job_id, fail_code, fail_message, duration_ms,
                started_at=started_at,
            )
        except Exception:
            logger.exception(
                "failed to persist render failure after finalize error",
                extra={"job_id": str(job_id)},
            )
            return "finalize_error"
        return "failed"
    if not marked:
        logger.warning(
            "render job claim was superseded", extra={"job_id": str(job_id)}
        )
        return "stale"
    return "done"
