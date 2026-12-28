# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Synchronous execution of script structuring tasks (invoked by the Celery worker)."""

from __future__ import annotations

import hashlib
import json
import logging
import uuid
from typing import Any

from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.db import SessionLocal, with_tenant
from app.core.errors import AppError
from app.modules.v1.generation import task_service, text_call
from app.modules.v1.moderation import service as moderation_service
from app.modules.v1.script import _service as script_service
from app.modules.v1.script.schemas import StructuredScript

logger = logging.getLogger(__name__)
_INVALID_ERROR = "Invalid structured_script response"
_BLOCKED_ERROR = "Structured script blocked by moderation"


def _task_tenant(task_id: uuid.UUID) -> uuid.UUID | None:
    with SessionLocal() as session:
        tenant_id: uuid.UUID | None = session.scalar(
            text("SELECT tenant_id FROM erik_generation_task WHERE id = :id"), {"id": task_id}
        )
    return tenant_id


def _script_hash(value: Any) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest() if isinstance(value, str) else ""


def _expected_hash(task: Any) -> str:
    snapshot = task.input_snapshot if isinstance(task.input_snapshot, dict) else {}
    raw = snapshot.get("script_hash")
    return raw if isinstance(raw, str) else ""


def _episode_matches_task(
    session: Session, tenant_id: uuid.UUID, episode_id: uuid.UUID, task: Any
) -> tuple[dict[str, Any] | None, bool]:
    row = session.execute(
        text(
            "SELECT script_raw, script_status FROM erik_episode "
            "WHERE id = :id AND tenant_id = :tid AND deleted_at IS NULL FOR NO KEY UPDATE"
        ),
        {"id": episode_id, "tid": tenant_id},
    ).mappings().first()
    if row is None:
        return None, False
    expected = _expected_hash(task)
    matches = row["script_status"] == "structuring" and (
        not expected or _script_hash(row["script_raw"]) == expected
    )
    return dict(row), matches


def _fail_structure(
    session: Session,
    task: Any,
    tenant_id: uuid.UUID,
    episode_id: uuid.UUID,
    error_code: str,
) -> None:
    row, matches = _episode_matches_task(session, tenant_id, episode_id, task)
    if row is None:
        return
    if matches:
        session.execute(
            text(
                "UPDATE erik_episode SET script_status = 'imported', structured_script = NULL, "
                "updated_at = now() WHERE id = :id AND tenant_id = :tid"
            ),
            {"id": episode_id, "tid": tenant_id},
        )
    audit(
        session,
        tenant_id=tenant_id,
        actor_id=task.created_by,
        action="script.structure_failed",
        target_type="episode",
        target_id=episode_id,
        meta={
            "episode_id": str(episode_id),
            "task_id": str(task.id),
            "status": "imported" if matches else str(row["script_status"]),
            "error_code": error_code,
        },
    )


def _output_hook(
    session: Session,
    tenant_id: uuid.UUID,
    project_id: uuid.UUID,
    episode_id: uuid.UUID,
    task: Any,
) -> text_call.OutputHook:
    invalid_retried = False

    def _check(content: str) -> text_call.OutputDecision:
        nonlocal invalid_retried
        try:
            StructuredScript.model_validate(json.loads(content))
        except (json.JSONDecodeError, ValidationError, TypeError):
            if invalid_retried:
                return text_call.OutputDecision(
                    action="fail", error_code="invalid", error=_INVALID_ERROR
                )
            invalid_retried = True
            return text_call.OutputDecision(
                action="retry", error_code="invalid", error=_INVALID_ERROR
            )
        _, matches = _episode_matches_task(session, tenant_id, episode_id, task)
        if not matches:
            return text_call.OutputDecision(
                action="fail",
                error_code="stale",
                error="Script changed after structuring request",
            )
        record = moderation_service.guard_text(
            session,
            tenant_id=tenant_id,
            project_id=project_id,
            target_type="script",
            target_id=episode_id,
            text=content,
            direction="output",
        )
        if record.status != "passed":
            return text_call.OutputDecision(
                action="fail", error_code="moderation_blocked", error=_BLOCKED_ERROR
            )
        return text_call.OutputDecision()

    return _check


def _execute(session: Session, tenant_id: uuid.UUID, task: Any) -> None:
    episode_id: uuid.UUID | None = task.episode_id
    if episode_id is None:
        task_service.fail_task(
            session, task, error_code="invalid", error="Task has no episode"
        )
        return
    episode_row = script_service.find_alive_episode(session, tenant_id, episode_id)
    if episode_row is None:
        task_service.fail_task(
            session, task, error_code="invalid", error="Episode not found"
        )
        return
    expected = _expected_hash(task)
    if episode_row["script_status"] != "structuring" or (
        expected and _script_hash(episode_row["script_raw"]) != expected
    ):
        task_service.fail_task(
            session,
            task,
            error_code="stale",
            error="Script changed after structuring request",
        )
        _fail_structure(session, task, tenant_id, episode_id, "stale")
        return
    hook = _output_hook(session, tenant_id, task.project_id, episode_id, task)
    result = text_call.run_text_task(
        session, task, on_output=hook, raise_errors=False
    )
    if result is None:
        _fail_structure(
            session, task, tenant_id, episode_id, task.error_code or "failed"
        )
        return
    structured = StructuredScript.model_validate(json.loads(result.content))
    session.execute(
        text(
            "UPDATE erik_episode SET structured_script = CAST(:data AS jsonb), "
            "script_status = 'structured', updated_at = now() "
            "WHERE id = :id AND tenant_id = :tid AND script_status = 'structuring'"
        ),
        {
            "data": json.dumps(
                structured.model_dump(mode="json"), ensure_ascii=False
            ),
            "id": episode_id,
            "tid": tenant_id,
        },
    )
    audit(
        session,
        tenant_id=tenant_id,
        actor_id=task.created_by,
        action="script.structured",
        target_type="episode",
        target_id=episode_id,
        meta={
            "episode_id": str(episode_id),
            "task_id": str(task.id),
            "status": "structured",
        },
    )


def _containment_error(exc: Exception) -> tuple[str, str]:
    if isinstance(exc, AppError):
        if exc.code == "MODERATION_FAILED":
            return "moderation_failed", exc.message
        if exc.code == "INSUFFICIENT_CREDITS":
            return "insufficient_credits", exc.message
        return exc.code.lower(), exc.message
    return "internal", "Unexpected worker error"


def _contain_failure(
    tenant_id: uuid.UUID, task_id: uuid.UUID, exc: Exception
) -> None:
    error_code, error = _containment_error(exc)
    logger.exception(
        "script structure task failed",
        extra={"task_id": str(task_id), "error_code": error_code},
    )
    with with_tenant(tenant_id) as session:
        task = task_service.claim_task(session, task_id)
        if task is None:
            return
        task_service.fail_task(session, task, error_code=error_code, error=error)
        if task.episode_id is not None:
            _fail_structure(session, task, tenant_id, task.episode_id, error_code)


def run_structure_task(task_id: uuid.UUID) -> None:
    """Claim and run one script_structure task; failures are persisted, not left stuck."""
    tenant_id = _task_tenant(task_id)
    if tenant_id is None:
        return
    try:
        with with_tenant(tenant_id) as session:
            task = task_service.claim_task(session, task_id)
            if task is None:
                return
            _execute(session, tenant_id, task)
    except Exception as exc:
        # The API request already committed the task row, so a rolled-back claim
        # would leave the task queued and the episode stuck in 'structuring'.
        _contain_failure(tenant_id, task_id, exc)
