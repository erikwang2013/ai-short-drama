# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Integration tests for generation task/attempt primitives and direct billing."""

import uuid
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import select
from task_test_support import seed_task_fixture

from app.core.errors import AppError

pytest_plugins = ["task_test_support"]


def _candidates(session: Any, fx: dict[str, Any]) -> list[Any]:
    from app.modules.v1.generation.route_resolver import resolve_candidates

    return resolve_candidates(session, fx["tenant_id"], "llm", "script_structure", {})


def _task_kwargs(
    fx: dict[str, Any], candidates: list[Any], **overrides: Any
) -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "tenant_id": fx["tenant_id"],
        "project_id": fx["project_id"],
        "episode_id": fx["episode_id"],
        "shot_id": None,
        "kind": "script_structure",
        "purpose": "script_structure",
        "prompt": "write a scene",
        "params": {"temperature": 0.3},
        "input_snapshot": {"prompt": "write a scene", "shot_rev": 1},
        "candidates": candidates,
    }
    kwargs.update(overrides)
    return kwargs


def test_compute_idempotency_hash_canonical_json(task_env_pg: Any) -> None:
    from app.modules.v1.generation import task_service
    sample = uuid.UUID("0190aaaa-0000-7000-8000-000000000001")
    first = task_service.compute_idempotency_hash(
        {"b": [1, 2], "a": sample, "amount": Decimal("1.50")}
    )
    second = task_service.compute_idempotency_hash(
        {"amount": Decimal("1.50"), "a": sample, "b": [1, 2]}
    )
    assert first == second
    assert len(first) == 64
    assert first != task_service.compute_idempotency_hash({"a": "changed", "b": [1, 2]})


def test_create_task_idempotency_same_and_conflicting_payload(task_env_pg: Any) -> None:
    from app.core.db import with_tenant
    from app.modules.v1.generation import task_service
    from app.modules.v1.generation.models import GenerationTask
    fx = seed_task_fixture(task_env_pg)
    tid = fx["tenant_id"]
    with with_tenant(tid) as session:
        candidates = _candidates(session, fx)
        first, created = task_service.create_task(
            session, **_task_kwargs(fx, candidates, idempotency_key="idem-1")
        )
        assert created is True
        assert first.status == "queued"
        assert first.provider == fx["provider_code"]
        assert first.model == fx["model_key"]
        assert first.current_attempt_no == 0
        assert first.input_hash is not None
        assert first.input_snapshot["shot_rev"] == 1
        assert first.input_snapshot["prompt"] == "write a scene"
        chain = first.input_snapshot["candidates"]
        assert [c["provider_model_id"] for c in chain] == [str(fx["model_id"])]
        assert chain[0]["provider_code"] == fx["provider_code"]
        assert chain[0]["model_key"] == fx["model_key"]
        assert chain[0]["adapter"] == "llm_mock"
        assert chain[0]["params"] == {}
        assert Decimal(chain[0]["unit_price"]) == Decimal("1.5")
        assert Decimal(chain[0]["credit_rate"]) == Decimal("10")

        second, created_again = task_service.create_task(
            session, **_task_kwargs(fx, candidates, idempotency_key="idem-1")
        )
        assert created_again is False
        assert second.id == first.id

        with pytest.raises(AppError) as conflict:
            task_service.create_task(
                session,
                **_task_kwargs(
                    fx, candidates, idempotency_key="idem-1", prompt="different payload"
                ),
            )
        assert conflict.value.code == "IDEMPOTENCY_CONFLICT"
        assert conflict.value.status_code == 409
        task_id = first.id
    with with_tenant(tid) as session:
        persisted = session.get(GenerationTask, task_id)
        assert persisted is not None
        assert persisted.status == "queued"
        assert persisted.idempotency_key == "idem-1"


def test_create_task_one_active_per_shot_and_kind(task_env_pg: Any) -> None:
    from app.core.db import with_tenant
    from app.modules.v1.generation import task_service
    fx = seed_task_fixture(task_env_pg)
    tid = fx["tenant_id"]
    with with_tenant(tid) as session:
        candidates = _candidates(session, fx)
        first, created = task_service.create_task(
            session, **_task_kwargs(fx, candidates, shot_id=fx["shot_id"], prompt="first")
        )
        assert created is True
        with pytest.raises(AppError) as active:
            task_service.create_task(
                session,
                **_task_kwargs(fx, candidates, shot_id=fx["shot_id"], prompt="second"),
            )
        assert active.value.code == "TASK_ALREADY_ACTIVE"
        assert active.value.status_code == 409

        _, other_created = task_service.create_task(
            session,
            **_task_kwargs(
                fx,
                candidates,
                shot_id=fx["shot_id"],
                kind="storyboard",
                prompt="storyboard ok",
            ),
        )
        assert other_created is True

        _, no_shot_a = task_service.create_task(
            session, **_task_kwargs(fx, candidates, prompt="no-shot-a")
        )
        _, no_shot_b = task_service.create_task(
            session, **_task_kwargs(fx, candidates, prompt="no-shot-b")
        )
        assert no_shot_a is True and no_shot_b is True

        task_service.fail_task(session, first, error_code="transient", error="boom")
        retried, retried_created = task_service.create_task(
            session, **_task_kwargs(fx, candidates, shot_id=fx["shot_id"], prompt="third")
        )
        assert retried_created is True
        assert retried.id != first.id


def test_claim_task_cas_only_first_wins(task_env_pg: Any) -> None:
    from app.core.db import with_tenant
    from app.modules.v1.generation import task_service
    from app.modules.v1.generation.models import GenerationTask
    fx = seed_task_fixture(task_env_pg)
    tid = fx["tenant_id"]
    with with_tenant(tid) as session:
        candidates = _candidates(session, fx)
        task, _ = task_service.create_task(session, **_task_kwargs(fx, candidates))
        task_id = task.id
    with with_tenant(tid) as session:
        first = task_service.claim_task(session, task_id)
        assert first is not None
        assert first.id == task_id
        assert first.status == "running"
        assert first.attempt == 1
        assert first.started_at is not None
        assert task_service.claim_task(session, task_id) is None
        assert task_service.claim_task(session, uuid.uuid4()) is None
    with with_tenant(tid) as session:
        persisted = session.get(GenerationTask, task_id)
        assert persisted is not None
        assert persisted.status == "running"
        assert persisted.attempt == 1


def test_attempts_and_task_cost_aggregation(task_env_pg: Any) -> None:
    from app.core.db import with_tenant
    from app.modules.v1.generation import task_service
    from app.modules.v1.generation.models import GenerationAttempt, GenerationTask
    fx = seed_task_fixture(task_env_pg, fallback=True)
    tid = fx["tenant_id"]
    with with_tenant(tid) as session:
        candidates = _candidates(session, fx)
        assert len(candidates) == 2

        task, _ = task_service.create_task(session, **_task_kwargs(fx, candidates))
        claimed = task_service.claim_task(session, task.id)
        assert claimed is not None
        task = claimed
        a1 = task_service.start_attempt(session, task, candidates[0], {"route_index": 0})
        assert a1.attempt_no == 1
        assert task.current_attempt_no == 1
        assert task.provider == candidates[0].provider_code
        assert task.model == candidates[0].model_key
        task_service.finish_attempt(
            session,
            a1,
            status="failed",
            cost_amount=Decimal("0.25"),
            cost_credits=Decimal("2.5"),
            duration_ms=120,
            error_code="transient",
            error="timeout",
        )
        assert a1.status == "failed"
        assert a1.finished_at is not None
        a2 = task_service.start_attempt(session, task, candidates[1], {"route_index": 1})
        assert a2.attempt_no == 2
        assert task.current_attempt_no == 2
        assert task.provider == candidates[1].provider_code
        assert task.model == candidates[1].model_key
        task_service.finish_attempt(
            session,
            a2,
            status="failed",
            cost_amount=Decimal("0.5"),
            cost_credits=Decimal("5"),
            duration_ms=80,
            error_code="transient",
            error="timeout",
        )
        failed = task_service.fail_task(
            session, task, error_code="transient", error="all candidates failed"
        )
        assert failed.status == "failed"
        assert failed.error_code == "transient"
        assert failed.error == "all candidates failed"
        assert failed.finished_at is not None
        assert failed.cost_amount == Decimal("0.750000")
        assert failed.cost_credits == Decimal("7.50")
        failed_id = failed.id

        task2, _ = task_service.create_task(
            session, **_task_kwargs(fx, candidates, prompt="success path")
        )
        claimed2 = task_service.claim_task(session, task2.id)
        assert claimed2 is not None
        task2 = claimed2
        b1 = task_service.start_attempt(session, task2, candidates[0], {})
        task_service.finish_attempt(
            session,
            b1,
            status="failed",
            cost_amount=Decimal("0.2"),
            cost_credits=Decimal("2"),
        )
        b2 = task_service.start_attempt(session, task2, candidates[1], {})
        task_service.finish_attempt(
            session,
            b2,
            status="succeeded",
            cost_amount=Decimal("1.2"),
            cost_credits=Decimal("12"),
            duration_ms=50,
        )
        succeeded = task_service.succeed_task(
            session, task2, output={"content": "hello", "raw": {"ok": True}}
        )
        assert succeeded.status == "succeeded"
        assert succeeded.output == {"content": "hello", "raw": {"ok": True}}
        assert succeeded.finished_at is not None
        assert succeeded.error is None and succeeded.error_code is None
        assert succeeded.cost_amount == Decimal("1.400000")
        assert succeeded.cost_credits == Decimal("14.00")
        success_id = succeeded.id
    with with_tenant(tid) as session:
        rows = list(
            session.scalars(
                select(GenerationAttempt)
                .where(GenerationAttempt.task_id == failed_id)
                .order_by(GenerationAttempt.attempt_no)
            )
        )
        assert [(r.attempt_no, r.status, r.error_code) for r in rows] == [
            (1, "failed", "transient"),
            (2, "failed", "transient"),
        ]
        persisted = session.get(GenerationTask, success_id)
        assert persisted is not None
        assert persisted.status == "succeeded"


def test_billing_available_credits_and_consume_direct_idempotent(
    task_env_pg: Any,
) -> None:
    from app.core.db import with_tenant
    from app.modules.v1.billing.models import CreditHold, CreditLedger
    from app.modules.v1.billing.service import available_credits, consume_direct
    from app.modules.v1.generation import task_service
    from app.modules.v1.tenant.models import BillingAccount
    fx = seed_task_fixture(task_env_pg, balance="100.00")
    tid = fx["tenant_id"]
    with with_tenant(tid) as session:
        candidates = _candidates(session, fx)
        task, _ = task_service.create_task(session, **_task_kwargs(fx, candidates))
        task_id = task.id
        session.add(
            CreditHold(
                tenant_id=tid,
                task_id=task_id,
                amount=Decimal("30.00"),
                status="held",
            )
        )
        session.flush()
        assert available_credits(session, tid) == Decimal("70.00")
        ledger = consume_direct(
            session,
            tenant_id=tid,
            task_id=task_id,
            credits=Decimal("20"),
            amount=Decimal("2"),
            project_id=fx["project_id"],
            episode_id=fx["episode_id"],
        )
        assert ledger.kind == "consume"
        assert ledger.amount == Decimal("-20.00")
        assert ledger.balance_after == Decimal("80.00")
        assert ledger.task_id == task_id
        assert ledger.project_id == fx["project_id"]
        again = consume_direct(
            session, tenant_id=tid, task_id=task_id, credits=Decimal("20"), amount=Decimal("2")
        )
        assert again.id == ledger.id
        assert available_credits(session, tid) == Decimal("50.00")
        with pytest.raises(AppError) as insufficient:
            consume_direct(
                session,
                tenant_id=tid,
                task_id=uuid.uuid4(),
                credits=Decimal("60"),
                amount=Decimal("6"),
            )
        assert insufficient.value.code == "INSUFFICIENT_CREDITS"
        assert insufficient.value.status_code == 402
    with with_tenant(tid) as session:
        rows = list(
            session.scalars(
                select(CreditLedger).where(
                    CreditLedger.task_id == task_id, CreditLedger.kind == "consume"
                )
            )
        )
        assert len(rows) == 1
        account = session.get(BillingAccount, tid)
        assert account is not None
        assert account.credit_balance == Decimal("80.00")


def test_finish_attempt_is_cas_from_running_only(task_env_pg: Any) -> None:
    from app.core.db import with_tenant
    from app.modules.v1.generation import task_service
    from app.modules.v1.generation.models import GenerationAttempt
    fx = seed_task_fixture(task_env_pg)
    tid = fx["tenant_id"]
    with with_tenant(tid) as session:
        candidates = _candidates(session, fx)
        task, _ = task_service.create_task(session, **_task_kwargs(fx, candidates))
        claimed = task_service.claim_task(session, task.id)
        assert claimed is not None
        attempt = task_service.start_attempt(session, claimed, candidates[0], {})
        for bad_status in ("running", "bogus"):
            with pytest.raises(AppError) as invalid:
                task_service.finish_attempt(
                    session, attempt, status=bad_status, cost_amount=Decimal("1")
                )
            assert invalid.value.code == "INVALID_STATUS"
            assert invalid.value.status_code == 422
        done = task_service.finish_attempt(
            session,
            attempt,
            status="succeeded",
            cost_amount=Decimal("1.2"),
            cost_credits=Decimal("12"),
            duration_ms=50,
        )
        assert done.status == "succeeded"
        assert done.cost_amount == Decimal("1.200000")
        assert done.cost_credits == Decimal("12.00")
        assert done.finished_at is not None
        with pytest.raises(AppError) as conflict:
            task_service.finish_attempt(
                session,
                attempt,
                status="failed",
                cost_amount=Decimal("9"),
                cost_credits=Decimal("90"),
                error_code="late",
            )
        assert conflict.value.code == "STATE_CONFLICT"
        assert conflict.value.status_code == 409
        attempt_id = attempt.id
        task_id = task.id
    with with_tenant(tid) as session:
        row = session.get(GenerationAttempt, attempt_id)
        assert row is not None
        assert row.status == "succeeded"
        assert row.cost_amount == Decimal("1.200000")
        assert row.cost_credits == Decimal("12.00")
        assert row.error_code is None
        persisted_task = session.get(type(task), task_id)
        assert persisted_task is not None and persisted_task.status == "running"


def test_consume_direct_concurrent_duplicate_returns_winner_ledger(
    task_env_pg: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    import threading

    from app.core.db import with_tenant
    from app.modules.v1.billing import service as billing_service
    from app.modules.v1.billing.models import CreditLedger
    from app.modules.v1.generation import task_service
    from app.modules.v1.tenant.models import BillingAccount
    fx = seed_task_fixture(task_env_pg, balance="100.00")
    tid = fx["tenant_id"]
    with with_tenant(tid) as session:
        candidates = _candidates(session, fx)
        task, _ = task_service.create_task(session, **_task_kwargs(fx, candidates))
        task_id = task.id
    barrier = threading.Barrier(2, timeout=15)
    original_read = billing_service._read_balance

    def _unlocked_balance(session: Any, tenant_id: Any) -> Decimal:
        value = original_read(session, tenant_id)
        if value is None:
            raise AppError("INSUFFICIENT_CREDITS", "Insufficient credits", 402)
        return value

    def _synced_held_total(session: Any, tenant_id: Any) -> Decimal:
        barrier.wait()
        return Decimal("0.00")

    monkeypatch.setattr(billing_service, "_lock_balance", _unlocked_balance)
    monkeypatch.setattr(billing_service, "_held_total", _synced_held_total)
    results: list[Any] = [None, None]
    errors: list[BaseException] = []

    def _worker(index: int) -> None:
        try:
            with with_tenant(tid) as session:
                ledger = billing_service.consume_direct(
                    session,
                    tenant_id=tid,
                    task_id=task_id,
                    credits=Decimal("20"),
                    amount=Decimal("2"),
                    project_id=fx["project_id"],
                    episode_id=fx["episode_id"],
                )
                results[index] = ledger.id
        except BaseException as exc:  # noqa: BLE001 - asserted empty below
            errors.append(exc)

    threads = [threading.Thread(target=_worker, args=(i,)) for i in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)
    assert all(not thread.is_alive() for thread in threads)
    assert errors == []
    assert results[0] is not None and results[0] == results[1]
    with with_tenant(tid) as session:
        rows = list(
            session.scalars(
                select(CreditLedger).where(
                    CreditLedger.task_id == task_id, CreditLedger.kind == "consume"
                )
            )
        )
        assert len(rows) == 1
        assert rows[0].id == results[0]
        assert rows[0].amount == Decimal("-20.00")
        assert rows[0].balance_after == Decimal("80.00")
        account = session.get(BillingAccount, tid)
        assert account is not None
        assert account.credit_balance == Decimal("80.00")
