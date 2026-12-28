# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Integration tests for call_text fallback, direct billing and idempotency."""

import json
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import select, text
from task_test_support import seed_task_fixture

from app.core.errors import AppError
from app.providers.adapters.mock import MockLLMAdapter
from app.providers.base import ProviderError, ProviderResult, ProviderRuntime, TextReq
from app.providers.registry import ADAPTERS

pytest_plugins = ["task_test_support"]


def _call_kwargs(fx: dict[str, Any], **overrides: Any) -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "tenant_id": fx["tenant_id"],
        "project_id": fx["project_id"],
        "episode_id": fx["episode_id"],
        "task_kind": "script_structure",
        "purpose": "script_structure",
        "prompt": "write episode 1",
        "params": {"temperature": 0.4},
    }
    kwargs.update(overrides)
    return kwargs


class _FlakyAdapter:
    supported_kinds = {"llm"}

    def __init__(self, runtime: ProviderRuntime) -> None:
        self.runtime = runtime

    def generate_text(self, req: TextReq) -> ProviderResult:
        if self.runtime.model_key == "m5-llm-0":
            raise ProviderError("transient", "upstream 503")
        return ProviderResult(
            content='{"ok": true}',
            raw={"usage": 1},
            duration_ms=15,
            cost_amount=Decimal("2.00"),
        )


class _ContentErrorAdapter:
    supported_kinds = {"llm"}

    def __init__(self, runtime: ProviderRuntime) -> None:
        self.runtime = runtime

    def generate_text(self, req: TextReq) -> ProviderResult:
        raise ProviderError("content", "blocked by provider policy")


class _CountingAdapter:
    supported_kinds = {"llm"}
    calls = 0

    def __init__(self, runtime: ProviderRuntime) -> None:
        self.runtime = runtime

    def generate_text(self, req: TextReq) -> ProviderResult:
        type(self).calls += 1
        return ProviderResult(content="should not be called")


def test_call_text_happy_path_with_mock_adapter(task_env_pg: Any) -> None:
    from app.core.db import with_tenant
    from app.modules.v1.billing.models import CreditLedger
    from app.modules.v1.generation.models import GenerationAttempt, GenerationTask
    from app.modules.v1.generation.text_call import TextCallResult, call_text
    fx = seed_task_fixture(task_env_pg, balance="100.00")
    tid = fx["tenant_id"]
    with with_tenant(tid) as session:
        result = call_text(session, **_call_kwargs(fx))
        assert isinstance(result, TextCallResult)
        body = json.loads(result.content)
        assert body["mock"] is True
        assert body["model"] == fx["model_key"]
        assert body["prompt"] == "write episode 1"
        assert result.raw == {"text": result.content}
        assert result.task.status == "succeeded"
        assert result.task.output["content"] == result.content
        assert result.task.provider == fx["provider_code"]
        assert result.task.model == fx["model_key"]
        assert result.task.cost_amount == Decimal("0")
        assert result.task.cost_credits == Decimal("0")
        task_id = result.task.id
    with with_tenant(tid) as session:
        task = session.get(GenerationTask, task_id)
        assert task is not None
        assert task.status == "succeeded"
        assert task.input_snapshot["prompt"] == "write episode 1"
        assert task.input_snapshot["candidates"][0]["provider_model_id"] == str(
            fx["model_id"]
        )
        attempts = list(
            session.scalars(
                select(GenerationAttempt).where(GenerationAttempt.task_id == task_id)
            )
        )
        assert len(attempts) == 1
        assert attempts[0].status == "succeeded"
        ledgers = list(
            session.scalars(
                select(CreditLedger).where(CreditLedger.task_id == task_id)
            )
        )
        assert len(ledgers) == 1
        assert ledgers[0].kind == "consume"
        assert ledgers[0].amount == Decimal("0.00")


def test_text_call_transient_fallback_charges_once(
    task_env_pg: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.db import with_tenant
    from app.modules.v1.billing.models import CreditLedger
    from app.modules.v1.generation.models import GenerationAttempt
    from app.modules.v1.generation.text_call import call_text
    fx = seed_task_fixture(task_env_pg, balance="100.00", fallback=True)
    tid = fx["tenant_id"]
    monkeypatch.setitem(ADAPTERS, "llm_mock", _FlakyAdapter)
    with with_tenant(tid) as session:
        result = call_text(session, **_call_kwargs(fx))
        assert result.content == '{"ok": true}'
        assert result.raw == {"usage": 1}
        assert result.task.status == "succeeded"
        assert result.task.provider == fx["fallback_provider_code"]
        assert result.task.model == fx["fallback_model_key"]
        assert result.task.cost_amount == Decimal("2.000000")
        assert result.task.cost_credits == Decimal("20.00")
        task_id = result.task.id
    with with_tenant(tid) as session:
        attempts = list(
            session.scalars(
                select(GenerationAttempt)
                .where(GenerationAttempt.task_id == task_id)
                .order_by(GenerationAttempt.attempt_no)
            )
        )
        assert [
            (a.attempt_no, a.status, a.error_code, a.provider_model_id) for a in attempts
        ] == [
            (1, "failed", "transient", fx["model_id"]),
            (2, "succeeded", None, fx["fallback_model_id"]),
        ]
        assert attempts[0].cost_amount == Decimal("0")
        assert attempts[0].cost_credits == Decimal("0")
        assert attempts[1].cost_amount == Decimal("2.000000")
        assert attempts[1].cost_credits == Decimal("20.00")
        ledgers = list(
            session.scalars(
                select(CreditLedger).where(CreditLedger.task_id == task_id)
            )
        )
        assert len(ledgers) == 1
        assert ledgers[0].kind == "consume"
        assert ledgers[0].amount == Decimal("-20.00")
        assert ledgers[0].balance_after == Decimal("80.00")
        balance = session.scalar(
            text("SELECT credit_balance FROM erik_billing_account WHERE tenant_id = :tid"),
            {"tid": tid},
        )
        assert balance == Decimal("80.00")


def test_text_call_content_error_no_fallback(
    task_env_pg: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.db import with_tenant
    from app.modules.v1.billing.models import CreditLedger
    from app.modules.v1.generation.models import GenerationAttempt, GenerationTask
    from app.modules.v1.generation.text_call import call_text
    fx = seed_task_fixture(task_env_pg, balance="100.00", fallback=True)
    tid = fx["tenant_id"]
    monkeypatch.setitem(ADAPTERS, "llm_mock", _ContentErrorAdapter)
    with with_tenant(tid) as session:
        with pytest.raises(AppError) as exc_info:
            call_text(session, **_call_kwargs(fx))
        assert exc_info.value.code == "GENERATION_FAILED"
        assert exc_info.value.status_code == 502
        task = session.scalar(
            select(GenerationTask).where(GenerationTask.kind == "script_structure")
        )
        assert task is not None
        task_id = task.id
    with with_tenant(tid) as session:
        task = session.get(GenerationTask, task_id)
        assert task is not None
        assert task.status == "failed"
        assert task.error_code == "content"
        assert task.provider == fx["provider_code"]
        assert task.model == fx["model_key"]
        assert task.cost_amount == Decimal("0.000000")
        assert task.cost_credits == Decimal("0.00")
        attempts = list(
            session.scalars(
                select(GenerationAttempt).where(GenerationAttempt.task_id == task_id)
            )
        )
        assert len(attempts) == 1
        assert attempts[0].status == "failed"
        assert attempts[0].error_code == "content"
        ledgers = list(
            session.scalars(
                select(CreditLedger).where(CreditLedger.task_id == task_id)
            )
        )
        assert ledgers == []


def test_text_call_insufficient_credits_blocks_before_provider(
    task_env_pg: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.db import with_tenant
    from app.modules.v1.billing.models import CreditLedger
    from app.modules.v1.generation.models import GenerationAttempt, GenerationTask
    from app.modules.v1.generation.text_call import call_text
    # estimate = unit_price * credit_rate = 1.5 * 10 = 15 credits > balance 10
    fx = seed_task_fixture(task_env_pg, balance="10.00")
    tid = fx["tenant_id"]
    _CountingAdapter.calls = 0
    monkeypatch.setitem(ADAPTERS, "llm_mock", _CountingAdapter)
    with pytest.raises(AppError) as exc_info:
        with with_tenant(tid) as session:
            call_text(session, **_call_kwargs(fx))
    assert exc_info.value.code == "INSUFFICIENT_CREDITS"
    assert exc_info.value.status_code == 402
    assert _CountingAdapter.calls == 0
    with with_tenant(tid) as session:
        assert list(session.scalars(select(GenerationTask))) == []
        assert list(session.scalars(select(GenerationAttempt))) == []
        assert list(session.scalars(select(CreditLedger))) == []
        balance = session.scalar(
            text("SELECT credit_balance FROM erik_billing_account WHERE tenant_id = :tid"),
            {"tid": tid},
        )
        assert balance == Decimal("10.00")


def test_call_text_idempotent_replay_no_second_charge(
    task_env_pg: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.db import with_tenant
    from app.modules.v1.billing.models import CreditLedger
    from app.modules.v1.generation.models import GenerationAttempt
    from app.modules.v1.generation.text_call import call_text
    fx = seed_task_fixture(task_env_pg, balance="100.00")
    tid = fx["tenant_id"]
    calls = {"n": 0}

    class _CountedMock(MockLLMAdapter):
        def generate_text(self, req: TextReq) -> ProviderResult:
            calls["n"] += 1
            return ProviderResult(
                content='{"ok": 1}',
                raw={"n": calls["n"]},
                duration_ms=5,
                cost_amount=Decimal("1.00"),
            )

    monkeypatch.setitem(ADAPTERS, "llm_mock", _CountedMock)
    with with_tenant(tid) as session:
        first = call_text(session, **_call_kwargs(fx, idempotency_key="text-key-1"))
        second = call_text(session, **_call_kwargs(fx, idempotency_key="text-key-1"))
        assert first.task.id == second.task.id
        assert second.content == first.content == '{"ok": 1}'
        assert second.raw == first.raw == {"n": 1}
        assert calls["n"] == 1
        with pytest.raises(AppError) as conflict:
            call_text(
                session,
                **_call_kwargs(
                    fx, idempotency_key="text-key-1", prompt="changed prompt"
                ),
            )
        assert conflict.value.code == "IDEMPOTENCY_CONFLICT"
        assert conflict.value.status_code == 409
        task_id = first.task.id
    with with_tenant(tid) as session:
        attempts = list(
            session.scalars(
                select(GenerationAttempt).where(GenerationAttempt.task_id == task_id)
            )
        )
        assert len(attempts) == 1
        ledgers = list(
            session.scalars(
                select(CreditLedger).where(CreditLedger.task_id == task_id)
            )
        )
        assert len(ledgers) == 1
        assert ledgers[0].amount == Decimal("-10.00")
        balance = session.scalar(
            text("SELECT credit_balance FROM erik_billing_account WHERE tenant_id = :tid"),
            {"tid": tid},
        )
        assert balance == Decimal("90.00")


def test_text_call_unit_aware_credit_precheck(
    task_env_pg: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.db import with_tenant
    from app.modules.v1.billing.models import CreditLedger
    from app.modules.v1.generation.models import GenerationAttempt, GenerationTask
    from app.modules.v1.generation.text_call import call_text
    # image price 0.2 * 100 credits/unit * 3 images = 60.00 > balance 10.00
    fx = seed_task_fixture(
        task_env_pg,
        balance="10.00",
        unit="image",
        unit_price="0.2",
        credit_rate="100",
    )
    tid = fx["tenant_id"]
    _CountingAdapter.calls = 0
    monkeypatch.setitem(ADAPTERS, "llm_mock", _CountingAdapter)
    with pytest.raises(AppError) as exc_info:
        with with_tenant(tid) as session:
            call_text(session, **_call_kwargs(fx, params={"n": 3}))
    assert exc_info.value.code == "INSUFFICIENT_CREDITS"
    assert exc_info.value.status_code == 402
    assert exc_info.value.details == {"available": "10.00", "estimated": "60.00"}
    assert _CountingAdapter.calls == 0
    with with_tenant(tid) as session:
        assert list(session.scalars(select(GenerationTask))) == []
        assert list(session.scalars(select(GenerationAttempt))) == []
        assert list(session.scalars(select(CreditLedger))) == []
        balance = session.scalar(
            text("SELECT credit_balance FROM erik_billing_account WHERE tenant_id = :tid"),
            {"tid": tid},
        )
        assert balance == Decimal("10.00")


def test_text_call_constructor_failure_is_invalid_and_hides_config_details(
    task_env_pg: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.db import with_tenant
    from app.modules.v1.billing.models import CreditLedger
    from app.modules.v1.generation.models import GenerationAttempt, GenerationTask
    from app.modules.v1.generation.text_call import call_text

    class _BrokenConfigAdapter:
        supported_kinds = {"llm"}

        def __init__(self, runtime: ProviderRuntime) -> None:
            raise RuntimeError("bad config token=super-secret")

    fx = seed_task_fixture(task_env_pg, balance="100.00")
    tid = fx["tenant_id"]
    monkeypatch.setitem(ADAPTERS, "llm_mock", _BrokenConfigAdapter)
    with with_tenant(tid) as session:
        with pytest.raises(AppError) as exc_info:
            call_text(session, **_call_kwargs(fx))
        assert exc_info.value.code == "GENERATION_FAILED"
        assert exc_info.value.status_code == 502
        assert exc_info.value.details == {
            "error_code": "invalid",
            "task_id": str(
                session.scalar(
                    select(GenerationTask.id).where(GenerationTask.tenant_id == tid)
                )
            ),
        }
        task = session.scalar(
            select(GenerationTask).where(GenerationTask.tenant_id == tid)
        )
        assert task is not None
        task_id = task.id
    assert task.status == "failed" and task.error_code == "invalid"
    assert task.error == "adapter initialization failed: RuntimeError"
    assert "super-secret" not in (task.error or "")
    assert task.cost_amount == Decimal("0.000000")
    with with_tenant(tid) as session:
        attempts = list(
            session.scalars(
                select(GenerationAttempt).where(GenerationAttempt.task_id == task_id)
            )
        )
        assert len(attempts) == 1
        assert attempts[0].status == "failed"
        assert attempts[0].error_code == "invalid"
        assert "super-secret" not in (attempts[0].error or "")
        assert list(session.scalars(select(CreditLedger))) == []
        balance = session.scalar(
            text("SELECT credit_balance FROM erik_billing_account WHERE tenant_id = :tid"),
            {"tid": tid},
        )
        assert balance == Decimal("100.00")


def test_text_call_transient_constructor_failure_falls_back(
    task_env_pg: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.db import with_tenant
    from app.modules.v1.billing.models import CreditLedger
    from app.modules.v1.generation.models import GenerationAttempt
    from app.modules.v1.generation.text_call import call_text

    class _InitFlakyAdapter:
        supported_kinds = {"llm"}

        def __init__(self, runtime: ProviderRuntime) -> None:
            if runtime.model_key == "m5-llm-0":
                raise ConnectionError("temporary init failure")
            self.runtime = runtime

        def generate_text(self, req: TextReq) -> ProviderResult:
            return ProviderResult(
                content='{"ok": true}',
                raw={"usage": 1},
                duration_ms=12,
                cost_amount=Decimal("2.00"),
            )

    fx = seed_task_fixture(task_env_pg, balance="100.00", fallback=True)
    tid = fx["tenant_id"]
    monkeypatch.setitem(ADAPTERS, "llm_mock", _InitFlakyAdapter)
    with with_tenant(tid) as session:
        result = call_text(session, **_call_kwargs(fx))
        assert result.task.status == "succeeded"
        assert result.task.provider == fx["fallback_provider_code"]
        assert result.task.cost_amount == Decimal("2.000000")
        assert result.task.cost_credits == Decimal("20.00")
        assert result.task.input_snapshot["candidates"][0]["unit"] == "request"
        task_id = result.task.id
    with with_tenant(tid) as session:
        attempts = list(
            session.scalars(
                select(GenerationAttempt)
                .where(GenerationAttempt.task_id == task_id)
                .order_by(GenerationAttempt.attempt_no)
            )
        )
        assert [(a.attempt_no, a.status, a.error_code) for a in attempts] == [
            (1, "failed", "transient"),
            (2, "succeeded", None),
        ]
        ledgers = list(
            session.scalars(select(CreditLedger).where(CreditLedger.task_id == task_id))
        )
        assert len(ledgers) == 1
        assert ledgers[0].amount == Decimal("-20.00")


def test_text_call_snapshot_preserves_unit_and_bills_actual_cost(
    task_env_pg: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.db import with_tenant
    from app.modules.v1.generation.text_call import call_text

    class _CostAdapter:
        supported_kinds = {"llm"}

        def __init__(self, runtime: ProviderRuntime) -> None:
            self.runtime = runtime

        def generate_text(self, req: TextReq) -> ProviderResult:
            return ProviderResult(
                content="done",
                raw={},
                duration_ms=4,
                cost_amount=Decimal("0.20"),
            )

    fx = seed_task_fixture(
        task_env_pg,
        balance="100.00",
        unit="image",
        unit_price="0.2",
        credit_rate="100",
    )
    tid = fx["tenant_id"]
    monkeypatch.setitem(ADAPTERS, "llm_mock", _CostAdapter)
    with with_tenant(tid) as session:
        result = call_text(session, **_call_kwargs(fx, params={"n": 3}))
        assert result.task.input_snapshot["candidates"][0]["unit"] == "image"
        assert result.task.cost_credits == Decimal("20.00")
    with with_tenant(tid) as session:
        balance = session.scalar(
            text("SELECT credit_balance FROM erik_billing_account WHERE tenant_id = :tid"),
            {"tid": tid},
        )
        assert balance == Decimal("80.00")


def test_text_call_real_adapter_usage_is_billed_and_hold_settled(
    task_env_pg: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.db import with_tenant
    from app.modules.v1.billing.models import CreditHold, CreditLedger
    from app.modules.v1.generation.text_call import call_text

    class _UsageAdapter:
        supported_kinds = {"llm"}

        def __init__(self, runtime: ProviderRuntime) -> None:
            self.runtime = runtime

        def generate_text(self, req: TextReq) -> ProviderResult:
            return ProviderResult(
                content="done",
                raw={"usage": {"total_tokens": 1500}},
                duration_ms=4,
                cost_amount=Decimal("0"),
            )

    fx = seed_task_fixture(
        task_env_pg,
        balance="100.00",
        unit="1k_tokens",
        unit_price="0.01",
        credit_rate="100",
    )
    tid = fx["tenant_id"]
    monkeypatch.setitem(ADAPTERS, "llm_mock", _UsageAdapter)
    with with_tenant(tid) as session:
        result = call_text(session, **_call_kwargs(fx, params={}))
        assert result.task.cost_amount == Decimal("0.015000")
        assert result.task.cost_credits == Decimal("1.50")
        task_id = result.task.id
    with with_tenant(tid) as session:
        ledgers = list(
            session.scalars(select(CreditLedger).where(CreditLedger.task_id == task_id))
        )
        assert len(ledgers) == 1 and ledgers[0].amount == Decimal("-1.50")
        holds = list(
            session.scalars(select(CreditHold).where(CreditHold.task_id == task_id))
        )
        assert len(holds) == 1 and holds[0].status == "settled"
        balance = session.scalar(
            text("SELECT credit_balance FROM erik_billing_account WHERE tenant_id = :tid"),
            {"tid": tid},
        )
        assert balance == Decimal("98.50")
