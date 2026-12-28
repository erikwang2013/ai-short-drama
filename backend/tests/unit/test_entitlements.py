# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Unit tests for plan/entitlement resolution, validation and cache invalidation."""

import os
import uuid
from collections.abc import Iterator
from types import ModuleType, SimpleNamespace

import pytest
from redis import Redis
from sqlalchemy import text

from app.core.config import get_settings
from app.core.entitlements import (
    FlowSettings,
    ModerationSettings,
    PlanFeatures,
    PlanLimits,
    TenantSettings,
    UISettings,
    build_entitlements,
    invalidate_entitlements,
    resolve_entitlements,
)
from app.core.errors import AppError

REDIS_DB15 = "redis://127.0.0.1:6379/15"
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
}


def _plan(
    code: str = "team_studio",
    tenant_type: str = "team",
    features: dict[str, object] | None = None,
    limits: dict[str, object] | None = None,
) -> SimpleNamespace:
    # build_entitlements only reads plan.features/plan.limits; avoid importing models
    # at collection time because app.core.db builds an engine on import.
    return SimpleNamespace(
        code=code,
        tenant_type=tenant_type,
        features=features or {},
        limits=limits or {},
    )


def _clear_redis_for(tenant_id: uuid.UUID) -> None:
    client = Redis.from_url(REDIS_DB15, decode_responses=True)
    try:
        keys = list(client.scan_iter(match=f"ent:*{tenant_id}*"))
        if keys:
            client.delete(*keys)
    finally:
        client.close()


@pytest.fixture()
def entitlements_env(app_db: ModuleType) -> Iterator[None]:
    saved = {key: os.environ.get(key) for key in ENV}
    os.environ.update(ENV)
    get_settings.cache_clear()
    try:
        yield
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        get_settings.cache_clear()


@pytest.fixture()
def tenant_row(app_db: ModuleType, entitlements_env: None) -> Iterator[uuid.UUID]:
    with app_db.engine.connect() as conn:
        tenant_id = conn.execute(text("SELECT uuidv7()")).scalar_one()
        conn.execute(
            text(
                "INSERT INTO erik_tenant (id, name, type, plan_code, settings) "
                "VALUES (:id, 'Ent Test', 'team', 'team_studio', CAST(:s AS jsonb))"
            ),
            {"id": tenant_id, "s": '{"limits": {"seats": 20}}'},
        )
        conn.commit()
    try:
        yield tenant_id
    finally:
        with app_db.engine.begin() as conn:
            conn.execute(text("DELETE FROM erik_tenant WHERE id = :id"), {"id": tenant_id})
        _clear_redis_for(tenant_id)


def test_plan_model_defaults_and_seed_aliases() -> None:
    features = PlanFeatures()
    assert all(getattr(features, name) is False for name in PlanFeatures.model_fields)
    assert PlanLimits().model_dump() == {
        "seats": 10,
        "concurrency": 4,
        "storage_gb": 200,
        "max_upload_mb": 200,
        "max_shots_per_episode": 80,
        "max_script_chars": 30000,
        "max_queued_tasks": 20,
        "daily_credit_cap": 3000,
        "api_rpm": 0,
    }
    # Seeded plan rows use legacy key names; they map onto the canonical fields.
    legacy = PlanFeatures.model_validate({"version_history": True, "audit_export": True})
    assert legacy.version_compare is True
    assert legacy.export_audit is True


def test_flow_and_settings_defaults_per_tenant_type() -> None:
    personal = build_entitlements(
        _plan(tenant_type="personal", code="personal_free", features={"quick_mode": True}),
        "personal",
        {},
    )
    assert personal.features.quick_mode is True
    assert personal.flow == FlowSettings(
        checkpoints=["final_review"],
        approval_levels=1,
        auto_advance=True,
        auto_pass_on_review_timeout=False,
    )
    assert personal.settings.ui.wizard is True
    assert personal.settings.ui.hide_state_machine is True
    team = build_entitlements(
        _plan(features={"studio_mode": True}, limits={"seats": 10}), "team", {}
    )
    assert team.flow == FlowSettings(
        checkpoints=["keyframe_review", "final_review"],
        approval_levels=1,
        auto_advance=False,
        auto_pass_on_review_timeout=False,
    )
    assert team.settings == TenantSettings()
    assert team.settings == TenantSettings(
        moderation=ModerationSettings(),
        ui=UISettings(),
    )
    assert team.features.studio_mode is True
    assert team.features.quick_mode is False
    assert team.limits.concurrency == 4
    enterprise = build_entitlements(
        _plan(tenant_type="enterprise", code="enterprise", features={"api": True}),
        "enterprise",
        {},
    )
    assert enterprise.flow.checkpoints == [
        "script_confirm",
        "storyboard_confirm",
        "keyframe_review",
        "video_review",
        "final_review",
    ]


def test_settings_overrides_merge_with_plan_defaults() -> None:
    plan = _plan(features={"studio_mode": True, "batch_rerun": True}, limits={"seats": 10})
    ent = build_entitlements(
        plan,
        "team",
        {
            "features": {"quick_mode": True, "studio_mode": False},
            "limits": {"seats": 20, "storage_gb": -1},
            "flow": {
                "checkpoints": ["final_review"],
                "approval_levels": 2,
                "auto_advance": True,
            },
            "moderation": {"level": "strict", "manual_review": False},
            "ui": {"wizard": True, "hide_versions": True},
        },
    )
    assert ent.features.quick_mode is True
    assert ent.features.studio_mode is False
    assert ent.features.batch_rerun is True
    assert ent.features.version_compare is False
    assert ent.limits.seats == 20
    assert ent.limits.storage_gb == -1
    assert ent.limits.concurrency == 4
    assert ent.limits.max_upload_mb == 200
    assert ent.flow == FlowSettings(
        checkpoints=["final_review"],
        approval_levels=2,
        auto_advance=True,
        auto_pass_on_review_timeout=False,
    )
    assert ent.settings.moderation == ModerationSettings(
        level="strict", manual_review=False, review_sla_hours=24
    )
    assert ent.settings.ui == UISettings(
        hide_state_machine=False, hide_versions=True, wizard=True
    )


@pytest.mark.parametrize(
    "settings",
    [
        {"unknown_section": {}},
        {"features": {"nope": True}},
        {"features": {"quick_mode": "yes"}},
        {"features": {"quick_mode": 1}},
        {"features": []},
        {"limits": {"seats": "ten"}},
        {"limits": {"seats": -2}},
        {"limits": {"seats": True}},
        {"flow": {"approval_levels": 9}},
        {"flow": {"approval_levels": 0}},
        {"flow": {"checkpoints": "final_review"}},
        {"flow": {"auto_advance": "true"}},
        {"moderation": {"level": ""}},
        {"ui": {"wizard": "yes"}},
    ],
)
def test_illegal_settings_overrides_raise_validation_error(
    settings: dict[str, object],
) -> None:
    with pytest.raises(AppError) as exc_info:
        build_entitlements(_plan(), "team", settings)
    assert exc_info.value.code == "VALIDATION_ERROR"
    assert exc_info.value.status_code == 422


def test_resolve_entitlements_caches_and_invalidates(
    app_db: ModuleType, tenant_row: uuid.UUID
) -> None:
    with app_db.SessionLocal() as session:
        ent = resolve_entitlements(session, tenant_row)
    assert ent.limits.seats == 20
    assert ent.features.studio_mode is True

    client = Redis.from_url(REDIS_DB15, decode_responses=True)
    try:
        keys = [key for key in client.scan_iter(match=f"ent:*{tenant_row}*") if ":v" in key]
        assert len(keys) == 1
        assert 0 < client.ttl(keys[0]) <= 60
    finally:
        client.close()

    with app_db.engine.begin() as conn:
        conn.execute(
            text("UPDATE erik_tenant SET settings = CAST(:s AS jsonb) WHERE id = :id"),
            {"id": tenant_row, "s": '{"limits": {"seats": 30}}'},
        )
    with app_db.SessionLocal() as session:
        stale = resolve_entitlements(session, tenant_row)
    assert stale.limits.seats == 20

    invalidate_entitlements(tenant_row)
    with app_db.SessionLocal() as session:
        fresh = resolve_entitlements(session, tenant_row)
    assert fresh.limits.seats == 30

    with app_db.engine.begin() as conn:
        conn.execute(
            text("UPDATE erik_tenant SET settings = CAST(:s AS jsonb) WHERE id = :id"),
            {"id": tenant_row, "s": '{"features": {"bogus": true}}'},
        )
    invalidate_entitlements(tenant_row)
    with app_db.SessionLocal() as session, pytest.raises(AppError) as exc_info:
        resolve_entitlements(session, tenant_row)
    assert exc_info.value.code == "VALIDATION_ERROR"
    assert exc_info.value.status_code == 422


def test_tenant_deps_are_importable_from_deps_and_permissions() -> None:
    from app.core import deps, permissions

    assert deps.get_tenant_id is permissions.get_tenant_id
    assert deps.require_permission is permissions.require_permission
    assert deps.TenantContext is permissions.TenantContext
    assert permissions.has_permission("tenant:admin", tenant_role="owner") is True
    assert permissions.has_permission("tenant:admin", tenant_role="editor") is False
    assert permissions.has_permission("unknown:action", tenant_role="owner") is False
    assert permissions.has_permission("model:admin", tenant_role="owner") is False
    assert (
        permissions.has_permission("project:write", tenant_role="viewer", project_roles=["editor"])
        is True
    )


def test_redis_unavailable_falls_back_to_db(
    app_db: ModuleType, tenant_row: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:1/0")
    get_settings.cache_clear()
    with app_db.SessionLocal() as session:
        ent = resolve_entitlements(session, tenant_row)
    assert ent.limits.seats == 20
    invalidate_entitlements(tenant_row)
    get_settings.cache_clear()
