"""Synchronous execution of script structuring tasks (invoked by the Celery worker)."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.db import SessionLocal, with_tenant
from app.modules.v1.billing.service import available_credits, consume_direct
from app.modules.v1.generation import credential_service, task_service, text_call
from app.modules.v1.generation.route_resolver import RouteCandidate
from app.modules.v1.moderation import service as moderation_service
from app.modules.v1.script import _service as script_service
from app.modules.v1.script.schemas import StructuredScript
from app.providers.base import ProviderError, TextReq
from app.providers.registry import build_adapter, build_runtime

_CENT = Decimal("0.01")
_MICRO = Decimal("0.000001")
_INVALID_ERROR = "Invalid structured_script response"
_BLOCKED_ERROR = "Structured script blocked by moderation"


def _credits(value: Decimal) -> Decimal:
    return value.quantize(_CENT, rounding=ROUND_HALF_UP)


def _amount(value: Decimal | int | str) -> Decimal:
    return Decimal(str(value)).quantize(_MICRO, rounding=ROUND_HALF_UP)


def _task_tenant(task_id: uuid.UUID) -> uuid.UUID | None:
    with SessionLocal() as session:
        tenant_id: uuid.UUID | None = session.scalar(
            text("SELECT tenant_id FROM generation_task WHERE id = :id"), {"id": task_id}
        )
    return tenant_id


def _provider_secret(
    session: Session,
    tenant_id: uuid.UUID,
    entry: RouteCandidate,
    credential_ref: str | None,
) -> str | None:
    cred = credential_service.get_active_credential(session, tenant_id, entry.provider_id)
    if cred is not None:
        secret = credential_service.decrypt_credential(cred)
        cred.last_used_at = datetime.now(timezone.utc)
        session.flush()
        return secret
    return credential_service.resolve_credential_ref(credential_ref)


def _fail_structure(
    session: Session,
    task: Any,
    tenant_id: uuid.UUID,
    episode_id: uuid.UUID,
    error_code: str,
) -> None:
    session.execute(
        text(
            "UPDATE episode SET script_status = 'imported', updated_at = now() "
            "WHERE id = :id AND tenant_id = :tid"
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
            "status": "imported",
            "error_code": error_code,
        },
    )


def _finish_failed(
    session: Session,
    task: Any,
    attempt: Any,
    tenant_id: uuid.UUID,
    episode_id: uuid.UUID,
    *,
    cost_amount: Decimal,
    duration_ms: int | None,
    error_code: str,
    error: str,
) -> None:
    task_service.finish_attempt(
        session,
        attempt,
        status="failed",
        cost_amount=cost_amount,
        cost_credits=Decimal("0"),
        duration_ms=duration_ms,
        error_code=error_code,
        error=error,
    )
    task_service.fail_task(session, task, error_code=error_code, error=error)
    _fail_structure(session, task, tenant_id, episode_id, error_code)


def _execute(session: Session, tenant_id: uuid.UUID, task: Any) -> None:
    episode_id: uuid.UUID | None = task.episode_id
    if episode_id is None:
        task_service.fail_task(
            session, task, error_code="invalid", error="Task has no episode"
        )
        return
    if script_service.find_alive_episode(session, tenant_id, episode_id) is None:
        task_service.fail_task(
            session, task, error_code="invalid", error="Episode not found"
        )
        return
    candidates = text_call.snapshot_candidates(task)
    if not candidates:
        task_service.fail_task(
            session, task, error_code="invalid", error="Task has no route candidates"
        )
        _fail_structure(session, task, tenant_id, episode_id, "invalid")
        return
    estimate = _credits(candidates[0].unit_price * candidates[0].credit_rate)
    if available_credits(session, tenant_id) < estimate:
        task_service.fail_task(
            session, task, error_code="invalid", error="Insufficient credits"
        )
        _fail_structure(session, task, tenant_id, episode_id, "invalid")
        return

    invalid_retried = False
    last_code = "transient"
    last_error = "Generation failed"
    for entry in candidates[: text_call.MAX_ATTEMPTS]:
        while True:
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
            # Provider ORM model belongs to generation; read connection fields via SQL.
            provider_row = session.execute(
                text("SELECT base_url, credential_ref FROM provider WHERE id = :id"),
                {"id": entry.provider_id},
            ).mappings().first()
            if provider_row is None:
                task_service.finish_attempt(
                    session, attempt, status="failed", cost_amount=Decimal("0"),
                    error_code="invalid", error="Provider not found",
                )
                task_service.fail_task(
                    session, task, error_code="invalid", error="Provider not found"
                )
                _fail_structure(session, task, tenant_id, episode_id, "invalid")
                return
            secret = _provider_secret(
                session, tenant_id, entry, provider_row["credential_ref"]
            )
            runtime = build_runtime(
                provider_code=entry.provider_code,
                adapter=entry.adapter,
                base_url=provider_row["base_url"],
                config=entry.provider_config,
                model_key=entry.model_key,
                secret=secret,
            )
            try:
                adapter = build_adapter(runtime)
                result = adapter.generate_text(
                    TextReq(prompt=task.prompt or "", params=entry.params)
                )
            except ProviderError as exc:
                task_service.finish_attempt(
                    session, attempt, status="failed", cost_amount=Decimal("0"),
                    cost_credits=Decimal("0"), error_code=exc.code, error=exc.message,
                )
                last_code, last_error = exc.code, exc.message
                if exc.code != "transient":
                    task_service.fail_task(
                        session, task, error_code=exc.code, error=exc.message
                    )
                    _fail_structure(session, task, tenant_id, episode_id, exc.code)
                    return
                break
            finally:
                runtime.http.close()

            content = (
                result.content.decode("utf-8")
                if isinstance(result.content, bytes)
                else str(result.content)
            )
            cost_amount = _amount(result.cost_amount)
            try:
                structured = StructuredScript.model_validate(json.loads(content))
            except (json.JSONDecodeError, ValidationError, TypeError):
                task_service.finish_attempt(
                    session, attempt, status="failed", cost_amount=cost_amount,
                    cost_credits=Decimal("0"), duration_ms=result.duration_ms,
                    error_code="invalid", error=_INVALID_ERROR,
                )
                if invalid_retried:
                    task_service.fail_task(
                        session, task, error_code="invalid", error=_INVALID_ERROR
                    )
                    _fail_structure(session, task, tenant_id, episode_id, "invalid")
                    return
                invalid_retried = True
                last_code, last_error = "invalid", _INVALID_ERROR
                continue

            record = moderation_service.guard_text(
                session,
                tenant_id=tenant_id,
                project_id=task.project_id,
                target_type="script",
                target_id=episode_id,
                text=content,
                direction="output",
            )
            if record.status != "passed":
                _finish_failed(
                    session, task, attempt, tenant_id, episode_id,
                    cost_amount=cost_amount, duration_ms=result.duration_ms,
                    error_code="moderation_blocked", error=_BLOCKED_ERROR,
                )
                return

            cost_credits = _credits(cost_amount * entry.credit_rate)
            task_service.finish_attempt(
                session, attempt, status="succeeded", cost_amount=cost_amount,
                cost_credits=cost_credits, duration_ms=result.duration_ms,
            )
            consume_direct(
                session,
                tenant_id=tenant_id,
                task_id=task.id,
                credits=cost_credits,
                amount=cost_amount,
                project_id=task.project_id,
                episode_id=episode_id,
                shot_id=task.shot_id,
            )
            raw = dict(result.raw or {})
            task_service.succeed_task(
                session, task, output={"content": content, "raw": raw}
            )
            session.execute(
                text(
                    "UPDATE episode SET structured_script = CAST(:data AS jsonb), "
                    "script_status = 'structured', updated_at = now() "
                    "WHERE id = :id AND tenant_id = :tid"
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
            return

    task_service.fail_task(session, task, error_code=last_code, error=last_error)
    _fail_structure(session, task, tenant_id, episode_id, last_code)


def run_structure_task(task_id: uuid.UUID) -> None:
    """Claim and run one script_structure task; commits its own tenant transaction."""
    tenant_id = _task_tenant(task_id)
    if tenant_id is None:
        return
    with with_tenant(tenant_id) as session:
        task = task_service.claim_task(session, task_id)
        if task is None:
            return
        _execute(session, tenant_id, task)
