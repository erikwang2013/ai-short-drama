# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Shared helpers for P6 storyboard generation integration tests."""

import json
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from types import ModuleType
from typing import Any

from fastapi.testclient import TestClient
from project_test_support import headers, owner_team, project
from sqlalchemy import text
from storyboard_test_support import make_episode, make_scene

from app.providers.base import ProviderResult

P6_PREFIX = "p6-"


def seed_storyboard_route(app_db: ModuleType, tenant_id: str) -> dict[str, str]:
    from app.core.db import with_tenant
    from app.modules.v1.generation.models import (
        ModelPrice,
        ModelRoute,
        Provider,
        ProviderModel,
    )

    tid = uuid.UUID(tenant_id)
    with with_tenant(tid) as session:
        provider = Provider(
            code=f"{P6_PREFIX}{uuid.uuid4().hex[:12]}",
            name="P6 LLM",
            adapter="llm_mock",
            config={"timeout_s": 5},
        )
        session.add(provider)
        session.flush()
        model = ProviderModel(
            provider_id=provider.id,
            model_key="p6-storyboard-llm",
            display_name="P6 Storyboard LLM",
            kind="llm",
            defaults={},
            capabilities={},
        )
        session.add(model)
        session.flush()
        session.add(
            ModelPrice(
                provider_model_id=model.id,
                unit="request",
                unit_price=Decimal("1.5"),
                credit_rate=Decimal("10"),
                currency="CNY",
                effective_from=datetime(2020, 1, 1, tzinfo=timezone.utc),
            )
        )
        session.add(
            ModelRoute(
                tenant_id=tid,
                kind="llm",
                purpose="storyboard",
                provider_model_id=model.id,
                params={},
                priority=10,
                enabled=True,
            )
        )
        return {
            "provider_code": provider.code,
            "model_id": str(model.id),
            "model_key": model.model_key,
        }


def default_scene() -> dict[str, Any]:
    return {
        "title": "Rooftop at Night",
        "location_desc": "City rooftop",
        "time_of_day": "night",
        "summary": "Hero watches the city.",
    }


def seed_episode(
    client: TestClient,
    app_db: ModuleType,
    *,
    scenes: list[dict[str, Any]] | None = None,
    seed: bool = True,
    balance: str = "100.00",
    suffix: str = "P6",
) -> dict[str, Any]:
    owner, tokens, team_id = owner_team(client, suffix)
    hdrs = headers(tokens, team_id)
    pid = project(client, hdrs, f"{suffix} Drama")["id"]
    ep = make_episode(client, hdrs, pid, title="Episode 1")
    route = seed_storyboard_route(app_db, team_id) if seed else {}
    with app_db.engine.begin() as conn:
        conn.execute(
            text("UPDATE erik_billing_account SET credit_balance = :b WHERE tenant_id = :t"),
            {"b": Decimal(balance), "t": team_id},
        )
    specs = scenes if scenes is not None else [default_scene()]
    scene_list = [
        make_scene(team_id, ep["id"], order_no=index, **spec)
        for index, spec in enumerate(specs, start=1)
    ]
    return {
        "owner": owner,
        "tokens": tokens,
        "team_id": team_id,
        "hdrs": hdrs,
        "project_id": pid,
        "episode_id": ep["id"],
        "route": route,
        "scenes": scene_list,
        "scene_id": scene_list[0]["id"] if scene_list else None,
    }


def post_scene_generate(
    client: TestClient,
    fx: dict[str, Any],
    scene_id: str | None = None,
    *,
    body: dict[str, Any] | None = None,
    hdrs: dict[str, str] | None = None,
) -> Any:
    sid = scene_id or fx["scene_id"]
    return client.post(
        f"/api/v1/scenes/{sid}/storyboard/generate",
        json=body if body is not None else {},
        headers=hdrs or fx["hdrs"],
    )


def post_episode_generate(
    client: TestClient,
    fx: dict[str, Any],
    *,
    episode_id: str | None = None,
    body: dict[str, Any] | None = None,
    hdrs: dict[str, str] | None = None,
) -> Any:
    eid = episode_id or fx["episode_id"]
    return client.post(
        f"/api/v1/episodes/{eid}/storyboard/generate",
        json=body if body is not None else {},
        headers=hdrs or fx["hdrs"],
    )


def run_worker(task_id: str) -> None:
    from app.modules.v1.storyboard import storyboard_gen

    storyboard_gen.run_generate_scene(uuid.UUID(task_id))


def balance(app_db: ModuleType, tenant_id: str) -> Decimal:
    with app_db.engine.connect() as conn:
        value = conn.execute(
            text("SELECT credit_balance FROM erik_billing_account WHERE tenant_id = :t"),
            {"t": tenant_id},
        ).scalar()
    assert value is not None
    return Decimal(str(value))


def valid_draft() -> dict[str, Any]:
    return {
        "shots": [
            {
                "shot_size": "wide",
                "camera_angle": "eye_level",
                "camera_move": "static",
                "action_desc": "Hero steps onto the rooftop.",
                "dialogue": "The city never sleeps.",
                "emotion": "calm",
                "duration_sec": 3,
                "character_names": ["Hero"],
            },
            {
                "shot_size": "close",
                "camera_angle": "over_shoulder",
                "camera_move": "push_in",
                "action_desc": "Hero looks out over the skyline.",
                "dialogue": "Let's begin.",
                "emotion": "determined",
                "duration_sec": 2.5,
                "character_names": ["Hero"],
            },
        ]
    }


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
                content=content,
                raw={"usage": idx + 1},
                duration_ms=5,
                cost_amount=Decimal(cost),
            )

    return _Adapter
