# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Plan features/limits resolution with tenant.settings overrides and Redis caching."""

from __future__ import annotations

import logging
import uuid
from typing import TYPE_CHECKING, Any, TypeVar

from pydantic import (
    AliasChoices,
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    ValidationError,
)
from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy.orm import Session

from app.core.cache import CACHE_MISS, CacheMiss, cache_aside
from app.core.config import get_settings
from app.core.errors import AppError

if TYPE_CHECKING:
    from app.modules.v1.tenant.models import Plan

logger = logging.getLogger(__name__)

CACHE_TTL_S = 60

_M = TypeVar("_M", bound=BaseModel)


class PlanFeatures(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    quick_mode: StrictBool = False
    studio_mode: StrictBool = False
    storyboard_edit: StrictBool = False
    asset_library: StrictBool = False
    batch_rerun: StrictBool = False
    # Seeded plan rows use the legacy names version_history / audit_export.
    version_compare: StrictBool = Field(
        default=False,
        validation_alias=AliasChoices("version_compare", "version_history"),
    )
    cost_dashboard: StrictBool = False
    review_flow: StrictBool = False
    byok: StrictBool = False
    custom_model_route: StrictBool = False
    export_audit: StrictBool = Field(
        default=False,
        validation_alias=AliasChoices("export_audit", "audit_export"),
    )
    api: StrictBool = False
    sso: StrictBool = False
    private_deploy: StrictBool = False


class PlanLimits(BaseModel):
    model_config = ConfigDict(extra="forbid")

    seats: StrictInt = Field(default=10, ge=-1)
    concurrency: StrictInt = Field(default=4, ge=-1)
    storage_gb: StrictInt = Field(default=200, ge=-1)
    max_upload_mb: StrictInt = Field(default=200, ge=-1)
    max_shots_per_episode: StrictInt = Field(default=80, ge=-1)
    max_script_chars: StrictInt = Field(default=30000, ge=-1)
    max_queued_tasks: StrictInt = Field(default=20, ge=-1)
    daily_credit_cap: StrictInt = Field(default=3000, ge=-1)
    api_rpm: StrictInt = Field(default=0, ge=-1)


class FlowSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    checkpoints: list[str] = Field(default_factory=lambda: ["final_review"])
    approval_levels: StrictInt = Field(default=1, ge=1, le=3)
    auto_advance: StrictBool = False
    auto_pass_on_review_timeout: StrictBool = False


class ModerationSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    level: str = Field(default="standard", min_length=1, max_length=32)
    manual_review: StrictBool = True
    review_sla_hours: StrictInt = Field(default=24, ge=1, le=168)


class UISettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hide_state_machine: StrictBool = False
    hide_versions: StrictBool = False
    wizard: StrictBool = False


class TenantSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    moderation: ModerationSettings = Field(default_factory=ModerationSettings)
    ui: UISettings = Field(default_factory=UISettings)


class Entitlements(BaseModel):
    model_config = ConfigDict(extra="forbid")

    features: PlanFeatures
    limits: PlanLimits
    settings: TenantSettings
    flow: FlowSettings


_DEFAULT_FLOWS: dict[str, dict[str, Any]] = {
    "personal": {
        "checkpoints": ["final_review"],
        "approval_levels": 1,
        "auto_advance": True,
        "auto_pass_on_review_timeout": False,
    },
    "team": {
        "checkpoints": ["keyframe_review", "final_review"],
        "approval_levels": 1,
        "auto_advance": False,
        "auto_pass_on_review_timeout": False,
    },
    "enterprise": {
        "checkpoints": [
            "script_confirm",
            "storyboard_confirm",
            "keyframe_review",
            "video_review",
            "final_review",
        ],
        "approval_levels": 1,
        "auto_advance": False,
        "auto_pass_on_review_timeout": False,
    },
}
_DEFAULT_UI: dict[str, dict[str, Any]] = {
    "personal": {"hide_state_machine": True, "hide_versions": False, "wizard": True},
    "team": {},
    "enterprise": {},
}
_SETTINGS_SECTIONS = frozenset({"features", "limits", "flow", "moderation", "ui"})


def _validation_error(exc: ValidationError) -> AppError:
    details = {
        "errors": [
            {
                "loc": [str(part) for part in err["loc"]],
                "type": err["type"],
                "msg": err["msg"],
            }
            for err in exc.errors(include_url=False, include_context=False, include_input=False)
        ]
    }
    return AppError("VALIDATION_ERROR", "Invalid settings override", 422, details=details)


def _parse_partial(model: type[_M], raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise AppError("VALIDATION_ERROR", "Settings section must be an object", 422)
    try:
        parsed = model.model_validate(raw)
    except ValidationError as exc:
        raise _validation_error(exc) from exc
    return parsed.model_dump(exclude_unset=True)


def plan_defaults(plan: Plan) -> tuple[PlanFeatures, PlanLimits]:
    try:
        return (
            PlanFeatures.model_validate(plan.features),
            PlanLimits.model_validate(plan.limits),
        )
    except ValidationError as exc:
        raise _validation_error(exc) from exc


def build_entitlements(
    plan: Plan, tenant_type: str, settings: dict[str, Any]
) -> Entitlements:
    """Merge plan defaults with whitelisted tenant.settings overrides."""
    if not isinstance(settings, dict):
        raise AppError("VALIDATION_ERROR", "Tenant settings must be an object", 422)
    unknown = set(settings) - _SETTINGS_SECTIONS
    if unknown:
        raise AppError(
            "VALIDATION_ERROR",
            f"Unknown settings section(s): {', '.join(sorted(unknown))}",
            422,
        )
    base_features, base_limits = plan_defaults(plan)
    features_override = _parse_partial(PlanFeatures, settings.get("features", {}))
    limits_override = _parse_partial(PlanLimits, settings.get("limits", {}))
    flow_override = _parse_partial(FlowSettings, settings.get("flow", {}))
    moderation_override = _parse_partial(ModerationSettings, settings.get("moderation", {}))
    ui_override = _parse_partial(UISettings, settings.get("ui", {}))
    flow_base = FlowSettings.model_validate(
        _DEFAULT_FLOWS.get(tenant_type, _DEFAULT_FLOWS["team"])
    )
    ui_base = UISettings.model_validate(_DEFAULT_UI.get(tenant_type, {}))
    return Entitlements(
        features=base_features.model_copy(update=features_override),
        limits=base_limits.model_copy(update=limits_override),
        settings=TenantSettings(
            moderation=ModerationSettings().model_copy(update=moderation_override),
            ui=ui_base.model_copy(update=ui_override),
        ),
        flow=flow_base.model_copy(update=flow_override),
    )


_clients: dict[str, Redis] = {}


def _redis() -> Redis:
    url = get_settings().REDIS_URL
    client = _clients.get(url)
    if client is None:
        client = Redis.from_url(
            url, decode_responses=True, socket_connect_timeout=0.5, socket_timeout=0.5
        )
        _clients[url] = client
    return client


def _version_key(tenant_id: uuid.UUID) -> str:
    return f"ent:ver:{tenant_id}"


def _cache_key(tenant_id: uuid.UUID, version: str) -> str:
    return f"ent:{tenant_id}:v{version}"


def _decode_entitlements(raw: str) -> Entitlements | None:
    try:
        return Entitlements.model_validate_json(raw)
    except ValidationError:
        logger.warning("discarding corrupt entitlements cache entry")
        return None


def _load_entitlements(session: Session, tenant_id: uuid.UUID) -> Entitlements | CacheMiss:
    from app.modules.v1.tenant.models import Plan, Tenant

    tenant = session.get(Tenant, tenant_id)
    if tenant is None:
        return CACHE_MISS
    plan = session.get(Plan, tenant.plan_code)
    if plan is None:
        return CACHE_MISS
    return build_entitlements(plan, tenant.type, tenant.settings)


def _encode_entitlements(ent: Entitlements) -> str:
    return ent.model_dump_json()


def resolve_entitlements(session: Session, tenant_id: uuid.UUID) -> Entitlements:
    """Effective entitlements for a tenant; Redis cached 60s, DB fallback on failure."""
    client: Redis | None = None
    cache_key: str | None = None
    try:
        client = _redis()
        version = client.get(_version_key(tenant_id)) or "0"
        cache_key = _cache_key(tenant_id, str(version))
    except (RedisError, OSError):
        client = None
    if client is None or cache_key is None:
        ent: Entitlements | CacheMiss = _load_entitlements(session, tenant_id)
    else:
        ent = cache_aside(
            cache_key,
            lambda: _load_entitlements(session, tenant_id),
            ttl_s=CACHE_TTL_S,
            redis=client,
            decode=_decode_entitlements,
            encode=_encode_entitlements,
        )
    if isinstance(ent, CacheMiss):
        raise AppError("NOT_FOUND", "Tenant not found", 404)
    return ent


def tenant_api_rpm(tenant_id: uuid.UUID) -> int:
    """Plan api_rpm for a tenant (0 = no tenant cap); lookup errors fall back to 0."""
    try:
        from app.core.db import SessionLocal

        with SessionLocal() as session:
            return int(resolve_entitlements(session, tenant_id).limits.api_rpm)
    except Exception:
        logger.warning("tenant api_rpm lookup failed", extra={"tenant_id": str(tenant_id)})
        return 0


def invalidate_entitlements(tenant_id: uuid.UUID | str) -> None:
    """Bump the tenant cache version so the next resolve reads fresh settings."""
    try:
        _redis().incr(_version_key(uuid.UUID(str(tenant_id))))
    except (RedisError, OSError):
        logger.warning(
            "entitlements cache invalidation failed", extra={"tenant_id": str(tenant_id)}
        )
