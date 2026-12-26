# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Shared fixtures for generation task/text-call integration tests."""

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
PROVIDER_CODE_PREFIX = "m5-"
TENANT_NAME_PREFIX = "m5-tenant-"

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
        if keys:
            client.delete(*keys)
    finally:
        client.close()


def _cleanup(app_db: ModuleType) -> None:
    with app_db.engine.begin() as conn:
        conn.execute(
            text("DELETE FROM erik_tenant WHERE name LIKE :prefix"),
            {"prefix": f"{TENANT_NAME_PREFIX}%"},
        )
        conn.execute(
            text("DELETE FROM erik_provider WHERE code LIKE :prefix"),
            {"prefix": f"{PROVIDER_CODE_PREFIX}%"},
        )


@pytest.fixture()
def task_env_pg(pg_url: str, app_db: ModuleType) -> Iterator[ModuleType]:
    saved = {key: os.environ.get(key) for key in ENV}
    saved_db = os.environ.get("DATABASE_URL")
    os.environ.update(ENV)
    os.environ["DATABASE_URL"] = pg_url
    get_settings.cache_clear()
    _clear_redis_keys()
    try:
        yield app_db
    finally:
        _cleanup(app_db)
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


def seed_task_fixture(
    app_db: ModuleType,
    *,
    balance: str = "1000.00",
    purpose: str = "script_structure",
    fallback: bool = False,
    unit: str = "request",
    unit_price: str = "1.5",
    credit_rate: str = "10",
) -> dict[str, Any]:
    """Create a tenant/project/episode/shot plus one (or two) llm route candidates."""
    from app.core.db import with_tenant
    from app.modules.v1.generation.models import (
        ModelPrice,
        ModelRoute,
        Provider,
        ProviderModel,
    )
    from app.modules.v1.project.models import Episode, Project
    from app.modules.v1.storyboard.models import Scene, Shot
    from app.modules.v1.tenant.models import BillingAccount, Tenant

    tenant_id = uuid.uuid4()
    project_id = uuid.uuid4()
    episode_id = uuid.uuid4()
    scene_id = uuid.uuid4()
    shot_id = uuid.uuid4()
    with with_tenant(tenant_id) as session:
        session.add(
            Tenant(
                id=tenant_id,
                name=f"{TENANT_NAME_PREFIX}{tenant_id.hex}",
                type="team",
                plan_code="team_studio",
            )
        )
        # No ORM relationships between these models, so UoW flush order is not FK-ordered.
        session.flush()
        session.add(BillingAccount(tenant_id=tenant_id, credit_balance=Decimal(balance)))
        session.flush()
        session.add(Project(id=project_id, tenant_id=tenant_id, name="M5 Project"))
        session.flush()
        session.add(
            Episode(
                id=episode_id,
                tenant_id=tenant_id,
                project_id=project_id,
                order_no=1,
            )
        )
        session.flush()
        session.add(
            Scene(id=scene_id, tenant_id=tenant_id, episode_id=episode_id, order_no=1)
        )
        session.flush()
        session.add(
            Shot(
                id=shot_id,
                tenant_id=tenant_id,
                project_id=project_id,
                episode_id=episode_id,
                scene_id=scene_id,
                order_no=1,
            )
        )

    fixture: dict[str, Any] = {
        "tenant_id": tenant_id,
        "project_id": project_id,
        "episode_id": episode_id,
        "scene_id": scene_id,
        "shot_id": shot_id,
    }
    with OrmSession(app_db.engine) as session:
        for idx in range(2 if fallback else 1):
            provider = Provider(
                code=f"{PROVIDER_CODE_PREFIX}{uuid.uuid4().hex[:12]}",
                name=f"M5 Mock {idx}",
                adapter="llm_mock",
                config={"timeout_s": 5},
            )
            session.add(provider)
            session.flush()
            model = ProviderModel(
                provider_id=provider.id,
                model_key=f"m5-llm-{idx}",
                display_name=f"M5 LLM {idx}",
                kind="llm",
                defaults={},
                capabilities={},
            )
            session.add(model)
            session.flush()
            session.add(
                ModelPrice(
                    provider_model_id=model.id,
                    unit=unit,
                    unit_price=Decimal(unit_price if idx == 0 else "0.5"),
                    credit_rate=Decimal(credit_rate),
                    currency="CNY",
                    effective_from=datetime(2020, 1, 1, tzinfo=timezone.utc),
                )
            )
            session.add(
                ModelRoute(
                    kind="llm",
                    purpose=purpose,
                    provider_model_id=model.id,
                    params={},
                    priority=10 + idx * 10,
                    enabled=True,
                )
            )
            prefix = "fallback_" if idx == 1 else ""
            fixture[f"{prefix}provider_id"] = provider.id
            fixture[f"{prefix}provider_code"] = provider.code
            fixture[f"{prefix}model_id"] = model.id
            fixture[f"{prefix}model_key"] = model.model_key
        session.commit()
    return fixture
