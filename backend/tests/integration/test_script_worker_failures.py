# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Integration tests for script worker failure containment and credit failures (P5)."""

from collections.abc import Iterator
from decimal import Decimal
from types import ModuleType
from typing import Any

import pytest
from fastapi.testclient import TestClient
from project_test_support import assert_clean, audits, expect
from script_test_support import P5_PREFIX
from script_test_support import adapter as _adapter
from script_test_support import attempts as _attempts
from script_test_support import fetch_one as _fetch_one
from script_test_support import ledgers as _ledgers
from script_test_support import post_structure as _post_structure
from script_test_support import records as _records
from script_test_support import run_worker as _run_worker
from script_test_support import script_state as _script
from script_test_support import seed_episode as _seed_episode
from script_test_support import seed_moderation as _seed_moderation
from script_test_support import structured_payload as _structured_payload
from script_test_support import task_row as _task_row
from sqlalchemy import text

from app.providers.base import ModerationResult, ProviderError
from app.providers.registry import ADAPTERS


@pytest.fixture(autouse=True)
def _stub_send_task(project_client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.workers.celery_app import celery_app

    monkeypatch.setattr(celery_app, "send_task", lambda *args, **kwargs: None)


@pytest.fixture(autouse=True)
def _cleanup_p5_providers(app_db: ModuleType) -> Iterator[None]:
    yield
    with app_db.engine.begin() as conn:
        conn.execute(text("DELETE FROM erik_provider WHERE code LIKE :p"), {"p": f"{P5_PREFIX}%"})


class _FailingOutputModeration:
    supported_kinds = {"moderation"}
    calls = 0

    def __init__(self, runtime: Any) -> None:
        self.runtime = runtime

    def moderate(self, kind: str, content: Any) -> ModerationResult:
        type(self).calls += 1
        if type(self).calls == 1:
            return ModerationResult(passed=True, categories=[], raw={"kind": kind})
        raise ProviderError("transient", "moderation unavailable")


class _RaisingLLM:
    supported_kinds = {"llm"}

    def __init__(self, runtime: Any) -> None:
        self.runtime = runtime

    def generate_text(self, req: Any) -> Any:
        raise RuntimeError("unexpected worker bug")


def _balance(app_db: ModuleType, tenant_id: str) -> Decimal:
    row = _fetch_one(
        app_db,
        "SELECT credit_balance FROM erik_billing_account WHERE tenant_id = :t",
        t=tenant_id,
    )
    assert row is not None
    return Decimal(str(row["credit_balance"]))


def _assert_failed_cleanly(
    client: TestClient,
    app_db: ModuleType,
    fx: dict[str, Any],
    *,
    task_id: str,
    error_code: str,
    error: str | None = None,
    balance: str = "100.00",
) -> dict[str, Any]:
    saved = _script(client, fx)
    assert saved["script_status"] == "imported"
    assert saved["structured_script"] is None
    task = _task_row(app_db, task_id)
    assert (task["status"], task["error_code"]) == ("failed", error_code)
    if error is not None:
        assert task["error"] == error
    assert Decimal(str(task["cost_amount"])) == 0
    assert Decimal(str(task["cost_credits"])) == 0
    assert _attempts(app_db, task_id) == []
    assert _ledgers(app_db, task_id) == []
    assert _balance(app_db, fx["team_id"]) == Decimal(balance)
    stuck = _fetch_one(
        app_db,
        "SELECT count(*) AS n FROM erik_generation_task "
        "WHERE episode_id = :e AND status IN ('queued', 'running')",
        e=fx["episode_id"],
    )
    assert stuck is not None and stuck["n"] == 0
    fail_audit = audits(app_db, fx["team_id"], "script.structure_failed")
    assert len(fail_audit) == 1
    assert fail_audit[0].meta == {
        "episode_id": fx["episode_id"],
        "task_id": task_id,
        "status": "imported",
        "error_code": error_code,
    }
    assert_clean(fail_audit[0].meta)
    return task


def test_worker_moderation_provider_failure_is_contained(
    project_client: TestClient, app_db: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = project_client
    fx = _seed_episode(client, app_db, script="A calm night.", suffix="P5MF")
    code = _seed_moderation(app_db, fx["team_id"])
    _FailingOutputModeration.calls = 0
    monkeypatch.setitem(ADAPTERS, "moderation_mock", _FailingOutputModeration)
    resp = _post_structure(client, fx)
    expect(resp, 202)
    task_id = resp.json()["task_id"]
    assert _FailingOutputModeration.calls == 1
    assert _script(client, fx)["script_status"] == "structuring"

    _run_worker(task_id)

    _assert_failed_cleanly(
        client, app_db, fx, task_id=task_id,
        error_code="moderation_failed", error="Moderation provider failed",
    )
    assert _records(app_db, fx["episode_id"], "output") == []
    in_recs = _records(app_db, fx["episode_id"], "input")
    assert len(in_recs) == 1
    assert (in_recs[0]["status"], in_recs[0]["provider"]) == ("passed", code)


def test_worker_consume_time_insufficient_credits_is_contained(
    project_client: TestClient, app_db: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = project_client
    fx = _seed_episode(
        client, app_db, script="A calm night.", balance="20.00", suffix="P5MC"
    )
    resp = _post_structure(client, fx)
    expect(resp, 202)
    task_id = resp.json()["task_id"]
    monkeypatch.setitem(
        ADAPTERS, "llm_mock", _adapter([_structured_payload()], cost="5.00")
    )

    _run_worker(task_id)

    _assert_failed_cleanly(
        client, app_db, fx, task_id=task_id,
        error_code="insufficient_credits", error="Insufficient credits",
        balance="20.00",
    )
    assert _records(app_db, fx["episode_id"], "output") == []


def test_worker_credit_precheck_fails_task_without_provider_call(
    project_client: TestClient, app_db: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = project_client
    fx = _seed_episode(
        client, app_db, script="A calm night.", balance="10.00", suffix="P5MP"
    )
    resp = _post_structure(client, fx)
    expect(resp, 202)
    task_id = resp.json()["task_id"]
    adapter_cls = _adapter([_structured_payload()])
    monkeypatch.setitem(ADAPTERS, "llm_mock", adapter_cls)

    _run_worker(task_id)

    assert adapter_cls.calls == 0
    _assert_failed_cleanly(
        client, app_db, fx, task_id=task_id,
        error_code="insufficient_credits", error="Insufficient credits",
        balance="10.00",
    )


def test_worker_unexpected_exception_is_contained(
    project_client: TestClient, app_db: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = project_client
    fx = _seed_episode(client, app_db, script="A calm night.", suffix="P5MU")
    resp = _post_structure(client, fx)
    expect(resp, 202)
    task_id = resp.json()["task_id"]
    monkeypatch.setitem(ADAPTERS, "llm_mock", _RaisingLLM)

    _run_worker(task_id)

    _assert_failed_cleanly(
        client, app_db, fx, task_id=task_id,
        error_code="internal", error="Unexpected worker error",
    )
