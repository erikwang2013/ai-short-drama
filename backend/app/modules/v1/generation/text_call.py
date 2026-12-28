# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Synchronous direct-billed LLM calls: create task, transient fallback, charge credits."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Literal, overload

from sqlalchemy.orm import Session

from app.core import switches
from app.core.errors import AppError
from app.modules.v1.billing.service import (
    available_credits,
    consume_direct,
    create_hold,
    release_hold,
    settle_hold,
)
from app.modules.v1.generation import credential_service, task_service
from app.modules.v1.generation.models import GenerationTask, Provider
from app.modules.v1.generation.pricing import estimate_credits, settled_amount
from app.modules.v1.generation.route_resolver import RouteCandidate, resolve_candidates
from app.providers.base import ProviderError, ProviderRuntime, TextReq
from app.providers.registry import adapter_is_mock, build_adapter, build_runtime

__all__ = [
    "LLM_TASK_KINDS",
    "MAX_ATTEMPTS",
    "OutputDecision",
    "OutputHook",
    "TextCallResult",
    "call_text",
    "run_text_task",
    "snapshot_candidates",
]

# generation_task.kind uses workflow names; route resolution uses the provider-model kind.
LLM_TASK_KINDS = frozenset({"script_structure", "storyboard", "subtitle", "continuity_check"})
MAX_ATTEMPTS = 3  # initial candidate + at most two transient fallbacks
_CENT = Decimal("0.01")
_MICRO = Decimal("0.000001")


@dataclass
class TextCallResult:
    content: str
    raw: dict[str, Any]
    task: GenerationTask


@dataclass
class OutputDecision:
    """Post-call hook verdict: accept, retry the same candidate, or fail the task."""

    action: Literal["accept", "retry", "fail"] = "accept"
    error_code: str | None = None
    error: str | None = None


OutputHook = Callable[[str], OutputDecision | None]


def _credits(value: Decimal) -> Decimal:
    return value.quantize(_CENT, rounding=ROUND_HALF_UP)


def _amount(value: Decimal | int | str) -> Decimal:
    return Decimal(str(value)).quantize(_MICRO, rounding=ROUND_HALF_UP)


def _generation_failed(error_code: str, task_id: uuid.UUID) -> AppError:
    # Provider error text stays on task/attempt rows; API callers get a stable message.
    return AppError(
        "GENERATION_FAILED",
        "Generation failed",
        502,
        details={"error_code": error_code, "task_id": str(task_id)},
    )


def _result_from_task(task: GenerationTask) -> TextCallResult:
    output = dict(task.output or {})
    raw = output.get("raw")
    return TextCallResult(
        content=str(output.get("content", "")),
        raw=dict(raw) if isinstance(raw, dict) else {},
        task=task,
    )


def snapshot_candidates(task: GenerationTask) -> list[RouteCandidate]:
    snapshot = task.input_snapshot or {}
    entries = snapshot.get("candidates")
    if not isinstance(entries, list):
        return []
    candidates: list[RouteCandidate] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        try:
            candidates.append(
                RouteCandidate(
                    provider_id=uuid.UUID(str(entry["provider_id"])),
                    provider_model_id=uuid.UUID(str(entry["provider_model_id"])),
                    provider_code=str(entry["provider_code"]),
                    adapter=str(entry["adapter"]),
                    provider_config=dict(entry.get("provider_config") or {}),
                    model_key=str(entry["model_key"]),
                    params=dict(entry.get("params") or {}),
                    capabilities=dict(entry.get("capabilities") or {}),
                    unit_price=Decimal(str(entry["unit_price"])),
                    credit_rate=Decimal(str(entry["credit_rate"])),
                    currency=str(entry.get("currency") or "CNY"),
                    credential_id=None,
                    unit=str(entry.get("unit") or "request"),
                )
            )
        except (KeyError, TypeError, ValueError):
            continue
    return candidates


def _estimate_credits(candidate: RouteCandidate) -> Decimal:
    return estimate_credits(
        candidate.unit_price,
        candidate.credit_rate,
        candidate.unit,
        candidate.params,
    )


def _ensure_available_credits(
    session: Session, task: GenerationTask, candidate: RouteCandidate
) -> None:
    # shortcut: pre-check prices candidates[0] only; consume_direct re-locks and
    # re-checks the actual provider cost before charging.
    available = available_credits(session, task.tenant_id)
    estimate = _estimate_credits(candidate)
    if available < estimate:
        raise AppError(
            "INSUFFICIENT_CREDITS",
            "Insufficient credits",
            402,
            details={"available": str(available), "estimated": str(estimate)},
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


def _settled_cost(entry: RouteCandidate, result: object) -> Decimal:
    reported = getattr(result, "cost_amount", Decimal("0"))
    if adapter_is_mock(entry.adapter) and reported <= 0:
        return Decimal("0")
    return settled_amount(
        entry.unit_price,
        entry.unit,
        params=entry.params,
        raw=getattr(result, "raw", None),
        meta=getattr(result, "meta", None),
        reported_cost=reported,
    )


def _after_lost_claim(session: Session, task: GenerationTask) -> TextCallResult:
    session.refresh(task)
    if task.status == "succeeded":
        return _result_from_task(task)
    if task.status == "failed":
        raise _generation_failed(task.error_code or "failed", task.id)
    if task.status == "canceled":
        raise AppError("TASK_CANCELED", "Task was canceled", 409)
    raise AppError("TASK_ALREADY_ACTIVE", "Task is already running", 409)


def call_text(
    session: Session,
    *,
    tenant_id: uuid.UUID,
    project_id: uuid.UUID,
    episode_id: uuid.UUID | None,
    task_kind: str,
    purpose: str,
    prompt: str,
    params: dict[str, Any] | None = None,
    idempotency_key: str | None = None,
    created_by: uuid.UUID | None = None,
) -> TextCallResult:
    """Resolve the llm route chain, create the task and run it synchronously."""
    if task_kind not in LLM_TASK_KINDS:
        raise AppError("INVALID_KIND", f"Not an LLM task kind: {task_kind}", 422)
    req_params = dict(params or {})
    candidates = resolve_candidates(session, tenant_id, "llm", purpose, req_params)
    snapshot = {"prompt": prompt, "params": req_params, "task_kind": task_kind}
    task, _ = task_service.create_task(
        session,
        tenant_id=tenant_id,
        project_id=project_id,
        episode_id=episode_id,
        shot_id=None,
        kind=task_kind,
        purpose=purpose,
        prompt=prompt,
        params=req_params,
        input_snapshot=snapshot,
        candidates=candidates,
        idempotency_key=idempotency_key,
        created_by=created_by,
    )
    return run_text_task(session, task)


@overload
def run_text_task(
    session: Session,
    task: GenerationTask,
    *,
    on_output: OutputHook | None = None,
    raise_errors: Literal[True] = True,
) -> TextCallResult: ...


@overload
def run_text_task(
    session: Session,
    task: GenerationTask,
    *,
    on_output: OutputHook | None = None,
    raise_errors: Literal[False],
) -> TextCallResult | None: ...


def run_text_task(
    session: Session,
    task: GenerationTask,
    *,
    on_output: OutputHook | None = None,
    raise_errors: bool = True,
) -> TextCallResult | None:
    """Execute a queued/running text task from its frozen snapshot; caller owns commit.

    ``on_output`` runs after provider success and before settlement; returning a
    retry/fail decision records the attempt as failed with actual cost but zero
    billed credits. With ``raise_errors`` the task failure is raised as
    GENERATION_FAILED; otherwise the task is left failed and None is returned.
    """
    switches.assert_enabled(session, "llm_generation")
    if task.status == "succeeded":
        return _result_from_task(task)
    if task.status == "failed":
        if raise_errors:
            raise _generation_failed(task.error_code or "failed", task.id)
        return None
    if task.status == "canceled":
        raise AppError("TASK_CANCELED", "Task was canceled", 409)

    candidates = snapshot_candidates(task)
    if not candidates:
        task_service.fail_task(
            session, task, error_code="invalid", error="Task has no route candidates"
        )
        if raise_errors:
            raise _generation_failed("invalid", task.id)
        return None

    try:
        _ensure_available_credits(session, task, candidates[0])
    except AppError as exc:
        if raise_errors or exc.code != "INSUFFICIENT_CREDITS":
            raise
        task_service.fail_task(
            session, task, error_code="insufficient_credits", error=exc.message
        )
        return None

    if task.status == "queued":
        claimed = task_service.claim_task(session, task.id)
        if claimed is None:
            return _after_lost_claim(session, task)
        task = claimed

    estimate = _estimate_credits(candidates[0])
    hold = None
    if estimate > 0:
        try:
            hold = create_hold(
                session,
                tenant_id=task.tenant_id,
                task_id=task.id,
                amount=estimate,
                project_id=task.project_id,
                episode_id=task.episode_id,
                shot_id=task.shot_id,
                actor_id=task.created_by,
            )
        except AppError as exc:
            if not raise_errors and exc.code in _BILLING_BLOCK_CODES:
                task_service.fail_task(
                    session, task, error_code=exc.code.lower(), error=exc.message
                )
                return None
            raise

    last_code = "transient"
    last_error = "Generation failed"
    for entry in candidates[:MAX_ATTEMPTS]:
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
            provider = session.get(Provider, entry.provider_id)
            if provider is None:
                task_service.finish_attempt(
                    session,
                    attempt,
                    status="failed",
                    cost_amount=Decimal("0"),
                    error_code="invalid",
                    error="Provider not found",
                )
                _release_hold_quietly(session, task.tenant_id, task.id)
                task_service.fail_task(
                    session, task, error_code="invalid", error="Provider not found"
                )
                if raise_errors:
                    raise _generation_failed("invalid", task.id)
                return None
            secret = credential_service.resolve_credential_secret(
                session, task.tenant_id, provider
            )
            runtime: ProviderRuntime | None = None
            try:
                runtime = build_runtime(
                    provider_code=entry.provider_code,
                    adapter=entry.adapter,
                    base_url=provider.base_url,
                    config=entry.provider_config,
                    model_key=entry.model_key,
                    secret=secret,
                )
                adapter = build_adapter(runtime)
                result = adapter.generate_text(
                    TextReq(prompt=task.prompt or "", params=entry.params)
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
                    _release_hold_quietly(session, task.tenant_id, task.id)
                    task_service.fail_task(
                        session, task, error_code=exc.code, error=exc.message
                    )
                    if raise_errors:
                        raise _generation_failed(exc.code, task.id) from exc
                    return None
                break
            finally:
                if runtime is not None:
                    runtime.http.close()

            content = (
                result.content.decode("utf-8")
                if isinstance(result.content, bytes)
                else str(result.content)
            )
            cost_amount = _amount(_settled_cost(entry, result))
            if on_output is not None:
                decision = on_output(content) or OutputDecision()
                if decision.action != "accept":
                    error_code = decision.error_code or "invalid"
                    task_service.finish_attempt(
                        session,
                        attempt,
                        status="failed",
                        cost_amount=cost_amount,
                        cost_credits=Decimal("0"),
                        duration_ms=result.duration_ms,
                        error_code=error_code,
                        error=decision.error,
                    )
                    last_code, last_error = error_code, decision.error or last_error
                    if decision.action == "retry":
                        continue
                    _release_hold_quietly(session, task.tenant_id, task.id)
                    task_service.fail_task(
                        session, task, error_code=error_code, error=decision.error
                    )
                    if raise_errors:
                        raise _generation_failed(error_code, task.id)
                    return None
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
                    available = available_credits(session, task.tenant_id)
                    if available + _credits(hold.amount) < cost_credits:
                        raise AppError("INSUFFICIENT_CREDITS", "Insufficient credits", 402)
                settle_hold(
                    session,
                    tenant_id=task.tenant_id,
                    task_id=task.id,
                    actual_credits=cost_credits,
                    provider_cost=cost_amount,
                )
            else:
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
            raw = dict(result.raw or {})
            task_service.succeed_task(
                session, task, output={"content": content, "raw": raw}
            )
            return TextCallResult(content=content, raw=raw, task=task)

    _release_hold_quietly(session, task.tenant_id, task.id)
    task_service.fail_task(session, task, error_code=last_code, error=last_error)
    if raise_errors:
        raise _generation_failed(last_code, task.id)
    return None
