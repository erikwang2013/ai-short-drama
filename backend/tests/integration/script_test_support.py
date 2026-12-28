# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Shared seeding and payload helpers for P5 script/moderation integration tests."""

import json
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from types import ModuleType
from typing import Any

from fastapi.testclient import TestClient
from project_test_support import expect, headers, owner_team, project
from sqlalchemy import text
from storyboard_test_support import make_episode

from app.providers.base import ProviderError, ProviderResult

P5_PREFIX = "p5-"


def fetch_all(app_db: ModuleType, sql: str, **params: Any) -> list[dict[str, Any]]:
    with app_db.engine.connect() as conn:
        return [dict(r) for r in conn.execute(text(sql), params).mappings().all()]


def fetch_one(app_db: ModuleType, sql: str, **params: Any) -> dict[str, Any] | None:
    found = fetch_all(app_db, sql, **params)
    return found[0] if found else None


def task_row(app_db: ModuleType, task_id: str) -> dict[str, Any]:
    row = fetch_one(app_db, "SELECT * FROM erik_generation_task WHERE id = :id", id=task_id)
    assert row is not None
    return row


def attempts(app_db: ModuleType, task_id: str) -> list[dict[str, Any]]:
    return fetch_all(
        app_db,
        "SELECT * FROM erik_generation_attempt WHERE task_id = :id ORDER BY attempt_no",
        id=task_id,
    )


def ledgers(app_db: ModuleType, task_id: str) -> list[dict[str, Any]]:
    return fetch_all(app_db, "SELECT * FROM erik_credit_ledger WHERE task_id = :id", id=task_id)


def records(
    app_db: ModuleType, episode_id: str, direction: str | None = None
) -> list[dict[str, Any]]:
    if direction is None:
        return fetch_all(
            app_db,
            "SELECT * FROM erik_moderation_record WHERE target_id = :tid ORDER BY created_at, id",
            tid=episode_id,
        )
    return fetch_all(
        app_db,
        "SELECT * FROM erik_moderation_record WHERE target_id = :tid AND direction = :d",
        tid=episode_id,
        d=direction,
    )


def seed_llm(app_db: ModuleType, tenant_id: str, *, second: bool = False) -> dict[str, Any]:
    from app.core.db import with_tenant
    from app.modules.v1.generation.models import (
        ModelPrice,
        ModelRoute,
        Provider,
        ProviderModel,
    )

    tid = uuid.UUID(tenant_id)
    out: dict[str, Any] = {}
    with with_tenant(tid) as session:
        for idx in range(2 if second else 1):
            provider = Provider(
                code=f"{P5_PREFIX}{uuid.uuid4().hex[:12]}", name=f"P5 LLM {idx}",
                adapter="llm_mock", config={"timeout_s": 5},
            )
            session.add(provider)
            session.flush()
            model = ProviderModel(
                provider_id=provider.id, model_key=f"p5-llm-{idx}", display_name="P5 LLM",
                kind="llm", defaults={}, capabilities={},
            )
            session.add(model)
            session.flush()
            session.add(
                ModelPrice(
                    provider_model_id=model.id, unit="request", unit_price=Decimal("1.5"),
                    credit_rate=Decimal("10"), currency="CNY",
                    effective_from=datetime(2020, 1, 1, tzinfo=timezone.utc),
                )
            )
            session.add(
                ModelRoute(
                    tenant_id=tid, kind="llm", purpose="script_structure",
                    provider_model_id=model.id, params={}, priority=10 + idx * 10,
                    enabled=True,
                )
            )
            prefix = "fallback_" if idx == 1 else ""
            out[f"{prefix}provider_code"] = provider.code
            out[f"{prefix}model_id"] = str(model.id)
            out[f"{prefix}model_key"] = model.model_key
    return out


def seed_moderation(app_db: ModuleType, tenant_id: str) -> str:
    from app.core.db import with_tenant
    from app.modules.v1.generation.models import (
        ModelPrice,
        ModelRoute,
        Provider,
        ProviderModel,
    )

    tid = uuid.UUID(tenant_id)
    code = f"{P5_PREFIX}mod-{uuid.uuid4().hex[:8]}"
    with with_tenant(tid) as session:
        provider = Provider(
            code=code, name="P5 Moderation", adapter="moderation_mock",
            config={"timeout_s": 5},
        )
        session.add(provider)
        session.flush()
        model = ProviderModel(
            provider_id=provider.id, model_key="p5-mod", display_name="P5 Moderation",
            kind="moderation", defaults={}, capabilities={},
        )
        session.add(model)
        session.flush()
        session.add(
            ModelPrice(
                provider_model_id=model.id, unit="request", unit_price=Decimal("0"),
                credit_rate=Decimal("0"), currency="CNY",
                effective_from=datetime(2020, 1, 1, tzinfo=timezone.utc),
            )
        )
        session.add(
            ModelRoute(
                tenant_id=tid, kind="moderation", purpose="moderation_text",
                provider_model_id=model.id, params={}, priority=10, enabled=True,
            )
        )
    return code


def seed_episode(
    client: TestClient, app_db: ModuleType, *,
    script: str | None = "INT. ROOM - NIGHT\nA calm conversation.",
    seed: bool = True, second_route: bool = False, balance: str = "100.00",
    suffix: str = "P5",
) -> dict[str, Any]:
    owner, tokens, team_id = owner_team(client, suffix)
    hdrs = headers(tokens, team_id)
    pid = project(client, hdrs, f"{suffix} Drama")["id"]
    ep = make_episode(client, hdrs, pid, title="Episode 1")
    if script is not None:
        resp = client.post(
            f"/api/v1/episodes/{ep['id']}/script", json={"text": script}, headers=hdrs
        )
        expect(resp, 200)
    route = seed_llm(app_db, team_id, second=second_route) if seed else {}
    with app_db.engine.begin() as conn:
        conn.execute(
            text("UPDATE erik_billing_account SET credit_balance = :b WHERE tenant_id = :t"),
            {"b": Decimal(balance), "t": team_id},
        )
    return {
        "owner": owner, "tokens": tokens, "team_id": team_id, "hdrs": hdrs,
        "project_id": pid, "episode_id": ep["id"], "script": script, "route": route,
    }


def post_structure(
    client: TestClient, fx: dict[str, Any], hdrs: dict[str, str] | None = None,
    idem: str | None = None,
) -> Any:
    extra = {"Idempotency-Key": idem} if idem else {}
    return client.post(
        f"/api/v1/episodes/{fx['episode_id']}/script/structure",
        headers={**(hdrs or fx["hdrs"]), **extra},
    )


def run_worker(task_id: str) -> None:
    from app.modules.v1.script import structure_service

    structure_service.run_structure_task(uuid.UUID(task_id))


def script_state(client: TestClient, fx: dict[str, Any]) -> dict[str, Any]:
    resp = client.get(f"/api/v1/episodes/{fx['episode_id']}/script", headers=fx["hdrs"])
    expect(resp, 200)
    out: dict[str, Any] = resp.json()
    return out


def structured_payload(title: str = "Scene A") -> dict[str, Any]:
    return {
        "scenes": [{
            "title": title, "location": "Rooftop", "time_of_day": "night",
            "summary": "Hero watches the city.", "characters": ["Hero"],
            "actions": ["Hero steps forward."],
            "dialogues": [{"character": "Hero", "text": "The city never sleeps."}],
        }]
    }


def blocked_payload() -> dict[str, Any]:
    payload = structured_payload()
    payload["scenes"][0]["summary"] = "A BLOCK appears in the output."
    return payload


def adapter(outputs: list[Any], *, cost: str = "1.00") -> type[Any]:
    class _Adapter:
        supported_kinds = {"llm"}
        calls = 0

        def __init__(self, runtime: Any) -> None:
            self.runtime = runtime

        def generate_text(self, req: Any) -> Any:
            idx = min(type(self).calls, len(outputs) - 1)
            type(self).calls += 1
            item = outputs[idx]
            if isinstance(item, Exception):
                raise item
            content = item if isinstance(item, str) else json.dumps(item)
            return ProviderResult(
                content=content, raw={"usage": idx + 1}, duration_ms=5,
                cost_amount=Decimal(cost),
            )

    return _Adapter


class TransientPrimaryAdapter:
    supported_kinds = {"llm"}
    calls = 0

    def __init__(self, runtime: Any) -> None:
        self.runtime = runtime

    def generate_text(self, req: Any) -> Any:
        type(self).calls += 1
        if self.runtime.model_key.endswith("-0"):
            raise ProviderError("transient", "upstream 503")
        return ProviderResult(
            content=json.dumps(structured_payload()), raw={"usage": 1},
            duration_ms=5, cost_amount=Decimal("1.00"),
        )
