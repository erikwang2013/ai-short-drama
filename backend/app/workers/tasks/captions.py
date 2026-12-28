# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Async ASR caption transcription worker (queue: audio)."""

from __future__ import annotations

import json
import logging
import os
import subprocess
import tempfile
import uuid
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core import switches
from app.core.audit import audit
from app.core.config import get_settings
from app.core.db import SessionLocal, with_tenant
from app.core.errors import AppError
from app.core.storage import get_storage
from app.modules.v1.billing.service import (
    available_credits,
    consume_direct,
    create_hold,
    release_hold,
    settle_hold,
)
from app.modules.v1.generation import credential_service, task_service, text_call
from app.modules.v1.generation.models import GenerationTask
from app.modules.v1.generation.pricing import estimate_credits, settled_amount
from app.modules.v1.render import overlay_service
from app.providers.base import AsrReq, ProviderError, ProviderResult
from app.providers.registry import adapter_is_mock, build_adapter, build_runtime
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)
_MAX_SEGMENTS = 500
_FFMPEG_TIMEOUT_S = 120
_FFPROBE_TIMEOUT_S = 30
_CENT = Decimal("0.01")
_MICRO = Decimal("0.000001")
_CONFIDENCE_UNIT = Decimal("0.0001")
_INVALID_OUTPUT = "Invalid transcription response"


class _InvalidOutput(Exception):
    """Provider returned well-formed HTTP but unusable transcription data."""


def _amount(value: Decimal) -> Decimal:
    return Decimal(str(value)).quantize(_MICRO, rounding=ROUND_HALF_UP)


def _credits(value: Decimal) -> Decimal:
    return Decimal(str(value)).quantize(_CENT, rounding=ROUND_HALF_UP)


def _task_tenant(task_id: uuid.UUID) -> uuid.UUID | None:
    with SessionLocal() as session:
        tenant_id: uuid.UUID | None = session.scalar(
            text("SELECT tenant_id FROM erik_generation_task WHERE id = :id"), {"id": task_id}
        )
    return tenant_id


def _audit_failed(
    session: Session, tenant_id: uuid.UUID, task: GenerationTask, error_code: str
) -> None:
    meta: dict[str, Any] = {"task_id": str(task.id), "error_code": error_code}
    if task.episode_id is not None:
        meta["episode_id"] = str(task.episode_id)
    audit(
        session,
        tenant_id=tenant_id,
        actor_id=task.created_by,
        action="captions.failed",
        target_type="episode",
        target_id=task.episode_id,
        meta=meta,
    )


_BILLING_BLOCK_CODES = frozenset(
    {
        "INSUFFICIENT_AVAILABLE_CREDITS",
        "SPEND_CAP_REACHED",
        "BUDGET_EXCEEDED",
        "TENANT_FROZEN",
        "FEATURE_DISABLED",
    }
)


def _release_hold_quietly(
    session: Session, tenant_id: uuid.UUID, task_id: uuid.UUID
) -> None:
    try:
        release_hold(session, tenant_id=tenant_id, task_id=task_id)
    except AppError as exc:
        if exc.code != "NOT_FOUND":
            raise


def _fail_task(
    session: Session,
    tenant_id: uuid.UUID,
    task: GenerationTask,
    error_code: str,
    error: str,
) -> None:
    _release_hold_quietly(session, tenant_id, task.id)
    task_service.fail_task(session, task, error_code=error_code, error=error)
    _audit_failed(session, tenant_id, task, error_code)


def _probe_duration(src: str) -> float:
    try:
        proc = subprocess.run(
            [
                get_settings().FFPROBE_BIN,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=nw=1:nk=1",
                src,
            ],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=_FFPROBE_TIMEOUT_S,
        )
    except (OSError, subprocess.SubprocessError):
        return 0.0
    if proc.returncode != 0:
        return 0.0
    try:
        value = float(proc.stdout.strip())
    except ValueError:
        return 0.0
    return value if value > 0 else 0.0


def _extract_audio(src: str, out: str) -> bytes:
    try:
        proc = subprocess.run(
            [
                get_settings().FFMPEG_BIN,
                "-y",
                "-i",
                src,
                "-vn",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-f",
                "wav",
                out,
            ],
            capture_output=True,
            timeout=_FFMPEG_TIMEOUT_S,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise AppError("audio_extract_failed", "Audio extraction failed", 502) from exc
    if proc.returncode != 0 or not os.path.exists(out):
        raise AppError("audio_extract_failed", "Audio extraction failed", 502)
    max_bytes = max(1, int(get_settings().ASR_MAX_AUDIO_MB)) * 1024 * 1024
    if os.path.getsize(out) > max_bytes:
        raise AppError("audio_too_large", "Extracted audio exceeds size limit", 502)
    with open(out, "rb") as fh:
        wav_bytes = fh.read()
    if not wav_bytes:
        raise AppError("audio_extract_failed", "Audio extraction failed", 502)
    return wav_bytes


def _parse_result(
    result: ProviderResult, requested_language: str | None
) -> tuple[list[dict[str, Any]], str | None]:
    content = (
        result.content.decode("utf-8")
        if isinstance(result.content, bytes)
        else str(result.content)
    )
    try:
        payload = json.loads(content)
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        raise _InvalidOutput(_INVALID_OUTPUT) from exc
    if not isinstance(payload, dict):
        raise _InvalidOutput(_INVALID_OUTPUT)
    raw_segments = payload.get("segments")
    if not isinstance(raw_segments, list):
        raise _InvalidOutput(_INVALID_OUTPUT)
    if len(raw_segments) > _MAX_SEGMENTS:
        raise _InvalidOutput("too many segments")
    segments: list[dict[str, Any]] = []
    for raw in raw_segments:
        if not isinstance(raw, dict):
            raise _InvalidOutput(_INVALID_OUTPUT)
        start_ms = raw.get("start_ms")
        end_ms = raw.get("end_ms")
        text_value = raw.get("text")
        if (
            isinstance(start_ms, bool)
            or not isinstance(start_ms, int)
            or start_ms < 0
            or isinstance(end_ms, bool)
            or not isinstance(end_ms, int)
            or end_ms <= start_ms
            or not isinstance(text_value, str)
        ):
            raise _InvalidOutput(_INVALID_OUTPUT)
        cleaned = text_value.strip()
        if not cleaned or len(cleaned) > 2000:
            raise _InvalidOutput(_INVALID_OUTPUT)
        confidence: Decimal | None = None
        raw_confidence = raw.get("confidence")
        if (
            not isinstance(raw_confidence, bool)
            and isinstance(raw_confidence, (int, float))
            and 0 <= raw_confidence <= 1
        ):
            confidence = Decimal(str(raw_confidence)).quantize(
                _CONFIDENCE_UNIT, rounding=ROUND_HALF_UP
            )
        segments.append(
            {
                "start_ms": start_ms,
                "end_ms": end_ms,
                "text": cleaned,
                "confidence": confidence,
            }
        )
    segments.sort(key=lambda item: (item["start_ms"], item["end_ms"]))
    raw_language = payload.get("language")
    language: str | None = None
    if isinstance(raw_language, str) and raw_language.strip():
        language = raw_language.strip()[:16]
    return segments, language or requested_language


def _run_provider_loop(
    session: Session,
    tenant_id: uuid.UUID,
    task: GenerationTask,
    episode_id: uuid.UUID,
    candidates: list[Any],
    *,
    wav_bytes: bytes,
    duration_s: float,
    requested_language: str | None,
    replace_existing: bool,
) -> None:
    last_code, last_error = "transient", "Transcription failed"
    hold = None
    for entry in candidates[:2]:
        estimate_params = dict(entry.params or {})
        if entry.unit == "second" and duration_s > 0:
            estimate_params.setdefault("duration_s", duration_s)
        estimated = estimate_credits(
            entry.unit_price, entry.credit_rate, entry.unit, estimate_params
        )
        if estimated > 0 and available_credits(session, tenant_id) < estimated:
            _fail_task(
                session, tenant_id, task, "insufficient_credits", "Insufficient credits"
            )
            return
        if hold is None and estimated > 0:
            try:
                hold = create_hold(
                    session,
                    tenant_id=tenant_id,
                    task_id=task.id,
                    amount=estimated,
                    project_id=task.project_id,
                    episode_id=task.episode_id,
                    shot_id=task.shot_id,
                    actor_id=task.created_by,
                )
            except AppError as exc:
                if exc.code in _BILLING_BLOCK_CODES:
                    _fail_task(
                        session, tenant_id, task, exc.code.lower(), exc.message
                    )
                    return
                raise
        attempt = task_service.start_attempt(
            session,
            task,
            entry,
            {
                "provider_model_id": str(entry.provider_model_id),
                "provider_code": entry.provider_code,
                "model_key": entry.model_key,
                "params": entry.params,
            },
        )
        provider_row = session.execute(
            text("SELECT base_url, credential_ref FROM erik_provider WHERE id = :id"),
            {"id": entry.provider_id},
        ).mappings().first()
        if provider_row is None:
            task_service.finish_attempt(
                session,
                attempt,
                status="failed",
                cost_amount=Decimal("0"),
                cost_credits=Decimal("0"),
                error_code="invalid",
                error="Provider not found",
            )
            _fail_task(session, tenant_id, task, "invalid", "Provider not found")
            return
        cred = credential_service.get_active_credential(
            session, tenant_id, entry.provider_id
        )
        secret: str | None
        if cred is not None:
            secret = credential_service.decrypt_credential(cred)
            cred.last_used_at = datetime.now(timezone.utc)
            session.flush()
        else:
            secret = credential_service.resolve_credential_ref(
                provider_row["credential_ref"]
            )
        runtime = None
        try:
            runtime = build_runtime(
                provider_code=entry.provider_code,
                adapter=entry.adapter,
                base_url=provider_row["base_url"],
                config=entry.provider_config,
                model_key=entry.model_key,
                secret=secret,
            )
            adapter = build_adapter(runtime)
            result = adapter.transcribe(
                AsrReq(
                    audio=wav_bytes,
                    filename="audio.wav",
                    language=requested_language,
                    prompt=None,
                    duration_s=duration_s,
                    params=entry.params,
                )
            )
        except ProviderError as exc:
            task_service.finish_attempt(
                session,
                attempt,
                status="failed",
                cost_amount=Decimal("0"),
                cost_credits=Decimal("0"),
                error_code=exc.code,
                error=exc.message,
            )
            last_code, last_error = exc.code, exc.message
            if exc.code != "transient":
                _fail_task(session, tenant_id, task, exc.code, exc.message)
                return
            continue
        finally:
            if runtime is not None:
                runtime.http.close()

        try:
            segments, language = _parse_result(result, requested_language)
        except _InvalidOutput as exc:
            task_service.finish_attempt(
                session,
                attempt,
                status="failed",
                cost_amount=_amount(result.cost_amount),
                cost_credits=Decimal("0"),
                duration_ms=result.duration_ms,
                error_code="invalid",
                error=str(exc),
            )
            _fail_task(session, tenant_id, task, "invalid", str(exc))
            return
        existing = overlay_service.count_overlays(
            session,
            tenant_id,
            episode_id,
            exclude_source="asr" if replace_existing else None,
        )
        if existing + len(segments) > overlay_service.MAX_OVERLAYS:
            task_service.finish_attempt(
                session,
                attempt,
                status="failed",
                cost_amount=_amount(result.cost_amount),
                cost_credits=Decimal("0"),
                duration_ms=result.duration_ms,
                error_code="invalid",
                error="too many overlays",
            )
            _fail_task(session, tenant_id, task, "invalid", "too many overlays")
            return
        reported_cost = result.cost_amount
        if adapter_is_mock(entry.adapter) and reported_cost <= 0:
            cost_amount = _amount(Decimal("0"))
        else:
            cost_amount = _amount(
                settled_amount(
                    entry.unit_price,
                    entry.unit,
                    params=entry.params,
                    raw=result.raw,
                    meta=getattr(result, "meta", None),
                    duration_s=duration_s,
                    reported_cost=reported_cost,
                )
            )
        cost_credits = _credits(cost_amount * entry.credit_rate)
        task_service.finish_attempt(
            session,
            attempt,
            status="succeeded",
            cost_amount=cost_amount,
            cost_credits=cost_credits,
            duration_ms=result.duration_ms,
        )
        if hold is not None:
            if cost_credits > 0:
                available = available_credits(session, tenant_id)
                if available + _credits(hold.amount) < cost_credits:
                    raise AppError("INSUFFICIENT_CREDITS", "Insufficient credits", 402)
            settle_hold(
                session,
                tenant_id=task.tenant_id,
                task_id=task.id,
                actual_credits=cost_credits,
                provider_cost=cost_amount,
            )
        elif cost_credits > 0:
            consume_direct(
                session,
                tenant_id=task.tenant_id,
                task_id=task.id,
                credits=cost_credits,
                amount=cost_amount,
                project_id=task.project_id,
                episode_id=task.episode_id,
                shot_id=task.shot_id,
            )
        count = overlay_service.store_asr_segments(
            session,
            tenant_id=tenant_id,
            project_id=task.project_id,
            episode_id=episode_id,
            created_by=task.created_by,
            segments=segments,
            language=language,
            replace_existing=replace_existing,
        )
        task_service.succeed_task(
            session,
            task,
            output={
                "overlay_count": count,
                "language": language,
                "segment_count": count,
            },
        )
        audit(
            session,
            tenant_id=tenant_id,
            actor_id=task.created_by,
            action="captions.transcribed",
            target_type="episode",
            target_id=episode_id,
            meta={
                "task_id": str(task.id),
                "episode_id": str(episode_id),
                "overlay_count": count,
            },
        )
        return
    _fail_task(session, tenant_id, task, last_code, last_error)


def _execute(session: Session, tenant_id: uuid.UUID, task: GenerationTask) -> None:
    switches.assert_enabled(session, "asr_captions")
    snapshot = task.input_snapshot if isinstance(task.input_snapshot, dict) else {}
    storage_key = snapshot.get("storage_key")
    raw_language = snapshot.get("language")
    requested_language = raw_language if isinstance(raw_language, str) else None
    replace_existing = bool(snapshot.get("replace_existing", True))
    if not isinstance(storage_key, str) or not storage_key.strip():
        _fail_task(session, tenant_id, task, "invalid", "Task has no upload")
        return
    episode_id = task.episode_id
    if episode_id is None or overlay_service.resolve_episode_project(
        session, tenant_id, episode_id
    ) is None:
        _fail_task(session, tenant_id, task, "invalid", "Episode not found")
        return
    candidates = text_call.snapshot_candidates(task)
    if not candidates:
        _fail_task(session, tenant_id, task, "invalid", "Task has no route candidates")
        return
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "source")
        out = os.path.join(tmp, "audio.wav")
        try:
            get_storage().download_file(storage_key, src)
        except Exception as exc:
            raise AppError("audio_extract_failed", "Source video unavailable", 502) from exc
        if not os.path.exists(src) or os.path.getsize(src) == 0:
            raise AppError("audio_extract_failed", "Source video is empty", 502)
        duration_s = _probe_duration(src)
        max_duration = int(get_settings().ASR_MAX_SOURCE_DURATION_S)
        if max_duration > 0 and duration_s > max_duration:
            _fail_task(
                session,
                tenant_id,
                task,
                "duration_too_long",
                f"Source duration exceeds {max_duration}s",
            )
            return
        wav_bytes = _extract_audio(src, out)
    _run_provider_loop(
        session,
        tenant_id,
        task,
        episode_id,
        candidates,
        wav_bytes=wav_bytes,
        duration_s=duration_s,
        requested_language=requested_language,
        replace_existing=replace_existing,
    )


def _containment_error(exc: Exception) -> tuple[str, str]:
    if isinstance(exc, AppError):
        return exc.code.lower(), exc.message
    if isinstance(exc, ProviderError):
        return exc.code, exc.message
    return "internal", "Unexpected worker error"


def _contain_failure(
    tenant_id: uuid.UUID, task_id: uuid.UUID, exc: Exception
) -> None:
    error_code, error = _containment_error(exc)
    logger.exception(
        "captions transcription task failed",
        extra={"task_id": str(task_id), "error_code": error_code},
    )
    with with_tenant(tenant_id) as session:
        task = session.get(GenerationTask, task_id)
        if task is None or task.status not in ("queued", "running"):
            return
        _fail_task(session, tenant_id, task, error_code, error)


def run_transcribe_task(task_id: uuid.UUID) -> None:
    """Claim and run one asr/captions task; failures are persisted, never left stuck."""
    tenant_id = _task_tenant(task_id)
    if tenant_id is None:
        logger.warning("caption task not found", extra={"task_id": str(task_id)})
        return
    try:
        with with_tenant(tenant_id) as session:
            task = task_service.claim_task(session, task_id)
            if task is None:
                return
            _execute(session, tenant_id, task)
    except Exception as exc:
        _contain_failure(tenant_id, task_id, exc)


@celery_app.task(name="captions.transcribe")  # type: ignore[untyped-decorator]
def transcribe_captions(task_id: str) -> None:
    run_transcribe_task(uuid.UUID(str(task_id)))
