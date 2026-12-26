# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Shared fixtures/helpers for billing integration tests (G1)."""

import json
import os
import uuid
from collections.abc import Iterator
from datetime import datetime, timezone
from decimal import Decimal
from types import ModuleType
from typing import Any

import pytest
from redis import Redis
from sqlalchemy import text
from sqlalchemy.orm import Session as OrmSession

from app.core.config import get_settings

REDIS_DB15 = "redis://127.0.0.1:6379/15"
TENANT_NAME_PREFIX = "billing-test-"
PROVIDER_CODE_PREFIX = "m4-"  # shared with route_test_support cleanup
USER_EMAIL_PREFIX = "billing-"
TEST_EMAIL_DOMAIN = "@example.test"

ENV = {
    "APP_ENV": "test",
    "REDIS_URL": REDIS_DB15,
    "RABBITMQ_URL": "amqp://guest:guest@127.0.0.1:5672//",
    "S3_ENDPOINT": "http://127.0.0.1:9000",
    "S3_ACCESS_KEY": "test",
    "S3_SECRET_KEY": "test",
    "S3_BUCKET": "media",
    "MEDIA_SIGN_SECRET": "test-sign-secret",
    "JWT_SECRET": "test-jwt-secret-0123456789abcdef0123456789abcdef",
    "APP_BASE_URL": "https://drama.example.test",
}


def _clear_redis_keys() -> None:
    client = Redis.from_url(REDIS_DB15, decode_responses=True)
    try:
        keys = list(client.scan_iter(match="routes:*"))
        keys += list(client.scan_iter(match="ent:*"))
        if keys:
            client.delete(*keys)
    finally:
        client.close()


def cleanup_billing(app_db: ModuleType) -> None:
    with app_db.engine.begin() as conn:
        conn.execute(
            text("DELETE FROM erik_tenant WHERE name LIKE :prefix"),
            {"prefix": f"{TENANT_NAME_PREFIX}%"},
        )
        conn.execute(
            text("DELETE FROM erik_app_user WHERE email LIKE :prefix"),
            {"prefix": f"{USER_EMAIL_PREFIX}%{TEST_EMAIL_DOMAIN}"},
        )
        conn.execute(
            text("DELETE FROM erik_provider WHERE code LIKE :prefix"),
            {"prefix": f"{PROVIDER_CODE_PREFIX}%"},
        )


@pytest.fixture()
def billing_env(pg_url: str, app_db: ModuleType) -> Iterator[ModuleType]:
    saved = {key: os.environ.get(key) for key in ENV}
    saved_db = os.environ.get("DATABASE_URL")
    os.environ.update(ENV)
    os.environ["DATABASE_URL"] = pg_url
    get_settings.cache_clear()
    _clear_redis_keys()
    try:
        yield app_db
    finally:
        cleanup_billing(app_db)
        _clear_redis_keys()
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        if saved_db is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = saved_db
        get_settings.cache_clear()


def seed_billing_fixture(
    app_db: ModuleType,
    *,
    balance: str = "100.00",
    owners: int = 1,
    project_budget: str | None = None,
    episode_budget: str | None = None,
    shot_budget: str | None = None,
    daily_cap: int | None = None,
    tenant_status: str = "active",
    duration_sec: str = "3",
) -> dict[str, Any]:
    """Create a tenant with owner user(s), billing account, project/episode/scene/shot."""
    from app.core.db import with_tenant
    from app.modules.v1.auth.models import AppUser
    from app.modules.v1.project.models import Episode, Project
    from app.modules.v1.storyboard.models import Scene, Shot
    from app.modules.v1.tenant.models import BillingAccount, Tenant, TenantMember

    tid, pid, eid, scene_id, shot_id = (uuid.uuid4() for _ in range(5))
    owner_ids = [uuid.uuid4() for _ in range(owners)]

    def _budget(value: str | None) -> Decimal | None:
        return None if value is None else Decimal(value)

    settings: dict[str, Any] = {}
    if daily_cap is not None:
        settings = {"limits": {"daily_credit_cap": daily_cap}}
    with with_tenant(tid) as session:
        session.add(
            Tenant(
                id=tid,
                name=f"{TENANT_NAME_PREFIX}{tid.hex[:12]}",
                type="team",
                plan_code="team_studio",
                settings=settings,
                status=tenant_status,
            )
        )
        session.flush()
        for uid in owner_ids:
            session.add(
                AppUser(
                    id=uid,
                    email=f"{USER_EMAIL_PREFIX}{uid.hex[:12]}{TEST_EMAIL_DOMAIN}",
                    password_hash="x",
                    display_name="Billing Owner",
                )
            )
        session.flush()
        session.add(BillingAccount(tenant_id=tid, credit_balance=Decimal(balance)))
        session.add(Project(id=pid, tenant_id=tid, name="Billing Project",
                            budget_credits=_budget(project_budget)))
        session.flush()
        session.add(Episode(id=eid, tenant_id=tid, project_id=pid, order_no=1,
                            budget_credits=_budget(episode_budget)))
        session.flush()
        session.add(Scene(id=scene_id, tenant_id=tid, episode_id=eid, order_no=1))
        session.flush()
        session.add(Shot(id=shot_id, tenant_id=tid, project_id=pid, episode_id=eid,
                         scene_id=scene_id, order_no=1, duration_sec=Decimal(duration_sec),
                         budget_credits=_budget(shot_budget)))
        session.flush()
        for uid in owner_ids:
            session.add(TenantMember(tenant_id=tid, user_id=uid, role="owner"))
    return {
        "tenant_id": tid,
        "project_id": pid,
        "episode_id": eid,
        "scene_id": scene_id,
        "shot_id": shot_id,
        "owner_ids": owner_ids,
        "owner_id": owner_ids[0],
    }


_UNSET: Any = object()


def make_task(
    app_db: ModuleType,
    fx: dict[str, Any],
    *,
    episode_id: Any = _UNSET,
    shot_id: Any = _UNSET,
) -> uuid.UUID:
    """Insert a minimal generation task; scope ids default to the fixture's."""
    from app.core.db import with_tenant
    from app.modules.v1.generation.models import GenerationTask

    task_id = uuid.uuid4()
    eid = fx["episode_id"] if episode_id is _UNSET else episode_id
    sid = fx["shot_id"] if shot_id is _UNSET else shot_id
    task = GenerationTask(
        id=task_id,
        tenant_id=fx["tenant_id"],
        project_id=fx["project_id"],
        episode_id=eid,
        shot_id=sid,
        kind="keyframe",
        status="succeeded",
    )
    with with_tenant(fx["tenant_id"]) as session:
        session.add(task)
    return task_id


def set_balance(app_db: ModuleType, tenant_id: uuid.UUID, balance: str) -> None:
    with app_db.engine.begin() as conn:
        conn.execute(
            text("UPDATE erik_billing_account SET credit_balance = :b WHERE tenant_id = :t"),
            {"b": Decimal(balance), "t": tenant_id},
        )


def set_budget(
    app_db: ModuleType, scope: str, scope_id: uuid.UUID, budget: str | None
) -> None:
    table = {"project": "erik_project", "episode": "erik_episode", "shot": "erik_shot"}[scope]
    with app_db.engine.begin() as conn:
        conn.execute(
            text(f"UPDATE {table} SET budget_credits = :b WHERE id = :id"),
            {"b": None if budget is None else Decimal(budget), "id": scope_id},
        )


def set_daily_cap(app_db: ModuleType, tenant_id: uuid.UUID, cap: int) -> None:
    from app.core.entitlements import invalidate_entitlements

    with app_db.engine.begin() as conn:
        conn.execute(
            text("UPDATE erik_tenant SET settings = CAST(:s AS jsonb) WHERE id = :t"),
            {"s": json.dumps({"limits": {"daily_credit_cap": cap}}), "t": tenant_id},
        )
    invalidate_entitlements(tenant_id)


def make_model(
    app_db: ModuleType,
    *,
    kind: str = "llm",
    unit: str = "request",
    unit_price: str | None = "1.5",
    credit_rate: str = "10",
    tenant_id: uuid.UUID | None = None,
    purpose: str = "script_structure",
    route_params: dict[str, Any] | None = None,
    model_key: str | None = None,
) -> dict[str, Any]:
    """Create provider/model/(price)/(route) rows directly; returns ids."""
    from app.modules.v1.generation.models import (
        ModelPrice,
        ModelRoute,
        Provider,
        ProviderModel,
    )

    suffix = uuid.uuid4().hex[:12]
    code = f"{PROVIDER_CODE_PREFIX}{suffix}"
    with OrmSession(app_db.engine) as session:
        provider = Provider(code=code, name=f"Billing Mock {suffix}", adapter="llm_mock")
        session.add(provider)
        session.flush()
        model = ProviderModel(
            provider_id=provider.id,
            model_key=model_key or f"billing-{kind}-{suffix}",
            display_name=f"Billing {kind}",
            kind=kind,
            defaults={},
            capabilities={},
        )
        session.add(model)
        session.flush()
        if unit_price is not None:
            session.add(
                ModelPrice(
                    provider_model_id=model.id,
                    unit=unit,
                    unit_price=Decimal(unit_price),
                    credit_rate=Decimal(credit_rate),
                    currency="CNY",
                    effective_from=datetime(2020, 1, 1, tzinfo=timezone.utc),
                )
            )
        session.add(
            ModelRoute(
                tenant_id=tenant_id,
                kind=kind,
                purpose=purpose,
                provider_model_id=model.id,
                params=route_params or {},
                priority=10,
                enabled=True,
            )
        )
        session.commit()
        return {
            "provider_id": provider.id,
            "provider_code": code,
            "model_id": model.id,
            "model_key": model.model_key,
        }


def add_attempt(
    app_db: ModuleType,
    *,
    tenant_id: uuid.UUID,
    task_id: uuid.UUID,
    provider_model_id: uuid.UUID,
    cost_amount: str,
    attempt_no: int = 1,
) -> None:
    from app.modules.v1.generation.models import GenerationAttempt

    with OrmSession(app_db.engine) as session:
        session.add(
            GenerationAttempt(
                tenant_id=tenant_id,
                task_id=task_id,
                attempt_no=attempt_no,
                provider_model_id=provider_model_id,
                status="succeeded",
                cost_amount=Decimal(cost_amount),
            )
        )
        session.commit()
