# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Generation task and attempt primitives (idempotent create, CAS claim, settlement)."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.v1.generation.models import GenerationAttempt, GenerationTask
from app.modules.v1.generation.route_resolver import RouteCandidate

__all__ = [
    "TASK_KINDS",
    "claim_task",
    "compute_idempotency_hash",
    "create_task",
    "fail_task",
    "finish_attempt",
    "start_attempt",
    "succeed_task",
]

TASK_KINDS = frozenset(
    {
        "script_structure",
        "storyboard",
        "keyframe",
        "video",
        "tts",
        "subtitle",
        "continuity_check",
        "asr",
    }
)
_ATTEMPT_STATUSES = frozenset({"running", "succeeded", "failed", "canceled"})
_ATTEMPT_FINAL_STATUSES = _ATTEMPT_STATUSES - {"running"}
_IDEM_CONFLICT = "Idempotency key reused with a different payload"
_TASK_ACTIVE = "An active task already exists for this shot and kind"
_CENT = Decimal("0.01")
_MICRO = Decimal("0.000001")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _credits(value: Decimal | int | str) -> Decimal:
    return Decimal(str(value)).quantize(_CENT, rounding=ROUND_HALF_UP)


def _amount(value: Decimal | int | str) -> Decimal:
    return Decimal(str(value)).quantize(_MICRO, rounding=ROUND_HALF_UP)


def compute_idempotency_hash(payload: dict[str, Any]) -> str:
    """SHA-256 hex of the canonical JSON form of a request payload."""
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _candidate_snapshot(candidate: RouteCandidate) -> dict[str, Any]:
    return {
        "provider_id": str(candidate.provider_id),
        "provider_model_id": str(candidate.provider_model_id),
        "provider_code": candidate.provider_code,
        "adapter": candidate.adapter,
        "provider_config": dict(candidate.provider_config or {}),
        "model_key": candidate.model_key,
        "params": dict(candidate.params or {}),
        "capabilities": dict(candidate.capabilities or {}),
        "unit_price": str(candidate.unit_price),
        "credit_rate": str(candidate.credit_rate),
        "currency": candidate.currency,
        "unit": candidate.unit,
    }


def _constraint_name(exc: IntegrityError) -> str | None:
    diag = getattr(exc.orig, "diag", None)
    name = getattr(diag, "constraint_name", None)
    if isinstance(name, str) and name:
        return name
    message = str(exc.orig)
    for known in ("generation_task_idem_idx", "generation_task_one_active_uq"):
        if known in message:
            return known
    return None


def _find_by_idempotency_key(
    session: Session, tenant_id: uuid.UUID, idempotency_key: str
) -> GenerationTask | None:
    return session.scalar(
        select(GenerationTask).where(
            GenerationTask.tenant_id == tenant_id,
            GenerationTask.idempotency_key == idempotency_key,
        )
    )


def create_task(
    session: Session,
    *,
    tenant_id: uuid.UUID,
    project_id: uuid.UUID,
    episode_id: uuid.UUID | None = None,
    shot_id: uuid.UUID | None = None,
    kind: str,
    purpose: str | None,
    prompt: str | None = None,
    negative_prompt: str | None = None,
    params: dict[str, Any] | None = None,
    input_snapshot: dict[str, Any],
    candidates: list[RouteCandidate],
    idempotency_key: str | None = None,
    created_by: uuid.UUID | None = None,
) -> tuple[GenerationTask, bool]:
    """Create a queued task freezing the route chain; caller owns commit.

    Idempotency hash covers the caller request (project scope, kind, purpose,
    prompt fields, params and the caller-supplied input_snapshot) but excludes
    the resolved candidate chain, so replays reuse the originally frozen route.
    Returns ``(existing, False)`` for a matching replay.
    """
    if kind not in TASK_KINDS:
        raise AppError("INVALID_KIND", f"Unknown task kind: {kind}", 422)
    if not candidates:
        raise AppError("NO_ROUTE", "No route candidates", 409)
    tenant_uuid = uuid.UUID(str(tenant_id))
    project_uuid = uuid.UUID(str(project_id))
    episode_uuid = uuid.UUID(str(episode_id)) if episode_id is not None else None
    shot_uuid = uuid.UUID(str(shot_id)) if shot_id is not None else None
    request_snapshot = dict(input_snapshot or {})
    params_value = dict(params or {})

    idem_hash: str | None = None
    if idempotency_key is not None:
        idem_hash = compute_idempotency_hash(
            {
                "tenant_id": str(tenant_uuid),
                "project_id": str(project_uuid),
                "episode_id": str(episode_uuid) if episode_uuid is not None else None,
                "shot_id": str(shot_uuid) if shot_uuid is not None else None,
                "kind": kind,
                "purpose": purpose,
                "prompt": prompt,
                "negative_prompt": negative_prompt,
                "params": params_value,
                "input_snapshot": request_snapshot,
            }
        )
        existing = _find_by_idempotency_key(session, tenant_uuid, idempotency_key)
        if existing is not None:
            if existing.idempotency_hash != idem_hash:
                raise AppError("IDEMPOTENCY_CONFLICT", _IDEM_CONFLICT, 409)
            return existing, False

    if shot_uuid is not None:
        active = session.scalar(
            select(GenerationTask.id).where(
                GenerationTask.shot_id == shot_uuid,
                GenerationTask.kind == kind,
                GenerationTask.status.in_(("queued", "running")),
            )
        )
        if active is not None:
            raise AppError("TASK_ALREADY_ACTIVE", _TASK_ACTIVE, 409)

    snapshot = dict(request_snapshot)
    snapshot["candidates"] = [_candidate_snapshot(c) for c in candidates]
    task = GenerationTask(
        tenant_id=tenant_uuid,
        project_id=project_uuid,
        episode_id=episode_uuid,
        shot_id=shot_uuid,
        kind=kind,
        purpose=purpose,
        provider=candidates[0].provider_code,
        model=candidates[0].model_key,
        prompt=prompt,
        negative_prompt=negative_prompt,
        params=params_value,
        input_snapshot=snapshot,
        input_hash=compute_idempotency_hash(snapshot),
        idempotency_key=idempotency_key,
        idempotency_hash=idem_hash,
        status="queued",
        created_by=created_by,
    )
    try:
        with session.begin_nested():
            session.add(task)
            session.flush()
    except IntegrityError as exc:
        constraint = _constraint_name(exc)
        if constraint == "generation_task_idem_idx" and idempotency_key is not None:
            existing = _find_by_idempotency_key(session, tenant_uuid, idempotency_key)
            if existing is not None:
                if existing.idempotency_hash == idem_hash:
                    return existing, False
                raise AppError("IDEMPOTENCY_CONFLICT", _IDEM_CONFLICT, 409) from exc
        elif constraint == "generation_task_one_active_uq":
            raise AppError("TASK_ALREADY_ACTIVE", _TASK_ACTIVE, 409) from exc
        raise
    session.refresh(task)
    return task, True


def claim_task(session: Session, task_id: uuid.UUID) -> GenerationTask | None:
    """CAS queued -> running; returns None when another worker already claimed it."""
    task_uuid = uuid.UUID(str(task_id))
    claimed_id: uuid.UUID | None = session.execute(
        update(GenerationTask)
        .where(GenerationTask.id == task_uuid, GenerationTask.status == "queued")
        .values(
            status="running",
            attempt=GenerationTask.attempt + 1,
            started_at=func.now(),
        )
        .returning(GenerationTask.id)
    ).scalar_one_or_none()
    if claimed_id is None:
        return None
    return session.get(GenerationTask, claimed_id, populate_existing=True)


def start_attempt(
    session: Session,
    task: GenerationTask,
    candidate: RouteCandidate,
    request_meta: dict[str, Any],
) -> GenerationAttempt:
    attempt_no = task.current_attempt_no + 1
    task.current_attempt_no = attempt_no
    task.provider = candidate.provider_code
    task.model = candidate.model_key
    attempt = GenerationAttempt(
        tenant_id=task.tenant_id,
        task_id=task.id,
        attempt_no=attempt_no,
        provider_model_id=candidate.provider_model_id,
        status="running",
        request_meta=dict(request_meta or {}),
        started_at=_now(),
    )
    session.add(attempt)
    session.flush()
    session.refresh(attempt)
    return attempt


def finish_attempt(
    session: Session,
    attempt: GenerationAttempt,
    *,
    status: str,
    cost_amount: Decimal | int | str,
    cost_credits: Decimal | int | str = Decimal("0"),
    duration_ms: int | None = None,
    error_code: str | None = None,
    error: str | None = None,
    raw_key: str | None = None,
    provider_job_id: str | None = None,
) -> GenerationAttempt:
    """CAS-transition a running attempt to a final status; concurrent callers conflict."""
    if status not in _ATTEMPT_FINAL_STATUSES:
        raise AppError("INVALID_STATUS", f"Invalid attempt status: {status}", 422)
    values: dict[str, Any] = {
        "status": status,
        "cost_amount": _amount(cost_amount),
        "cost_credits": _credits(cost_credits),
        "duration_ms": duration_ms,
        "error_code": error_code,
        "error": error,
        "finished_at": _now(),
    }
    if raw_key is not None:
        values["provider_raw_key"] = raw_key
    if provider_job_id is not None:
        values["provider_job_id"] = provider_job_id
    updated_id = session.execute(
        update(GenerationAttempt)
        .where(
            GenerationAttempt.id == attempt.id,
            GenerationAttempt.status == "running",
        )
        .values(**values)
        .returning(GenerationAttempt.id)
    ).scalar_one_or_none()
    if updated_id is None:
        raise AppError("STATE_CONFLICT", "Attempt is not running", 409)
    session.refresh(attempt)
    return attempt


def _aggregate_costs(session: Session, task_id: uuid.UUID) -> tuple[Decimal, Decimal]:
    session.flush()
    row = session.execute(
        select(
            func.coalesce(func.sum(GenerationAttempt.cost_amount), 0),
            func.coalesce(func.sum(GenerationAttempt.cost_credits), 0),
        ).where(GenerationAttempt.task_id == task_id)
    ).one()
    return _amount(row[0]), _credits(row[1])


def fail_task(
    session: Session,
    task: GenerationTask,
    *,
    error_code: str,
    error: str | None,
) -> GenerationTask:
    cost_amount, cost_credits = _aggregate_costs(session, task.id)
    task.status = "failed"
    task.error_code = error_code
    task.error = error
    task.cost_amount = cost_amount
    task.cost_credits = cost_credits
    task.finished_at = _now()
    session.flush()
    return task


def succeed_task(
    session: Session,
    task: GenerationTask,
    *,
    output: dict[str, Any],
) -> GenerationTask:
    cost_amount, cost_credits = _aggregate_costs(session, task.id)
    task.status = "succeeded"
    task.output = dict(output)
    task.error_code = None
    task.error = None
    task.cost_amount = cost_amount
    task.cost_credits = cost_credits
    task.finished_at = _now()
    session.flush()
    return task
