# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Model-route resolution, params merge/validation, preview and route-chain cache.

Top-level imports stay env-free so unit tests can import the pure helpers
without DATABASE_URL; DB models/services are imported lazily inside functions.
Route references (not provider/model/price data) are cached for 60s in Redis;
any Redis failure falls back to the database.
"""

from __future__ import annotations

import json
import logging
import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.cache import CACHE_MISS, CacheMiss, cache_aside
from app.core.config import get_settings
from app.core.errors import AppError
from app.modules.v1.generation.params_merge import (
    capabilities_ok,
    merge_params,
    validate_request_params,
)

if TYPE_CHECKING:
    from app.modules.v1.generation.models import ModelRoute

__all__ = [
    "CACHE_TTL_S",
    "RouteCandidate",
    "capabilities_ok",
    "invalidate_route_cache",
    "merge_params",
    "preview_route",
    "resolve_candidates",
    "validate_request_params",
]

logger = logging.getLogger(__name__)

CACHE_TTL_S = 60
GLOBAL_VERSION_KEY = "routes:ver:global"

_clients: dict[str, Redis] = {}


@dataclass(frozen=True)
class RouteCandidate:
    provider_id: uuid.UUID
    provider_model_id: uuid.UUID
    provider_code: str
    adapter: str
    provider_config: dict[str, Any]
    model_key: str
    params: dict[str, Any]
    capabilities: dict[str, Any]
    unit_price: Decimal
    credit_rate: Decimal
    currency: str
    credential_id: uuid.UUID | None


@dataclass(frozen=True)
class _RouteRef:
    id: uuid.UUID
    tenant_id: uuid.UUID | None
    provider_model_id: uuid.UUID
    params: dict[str, Any]
    priority: int


@dataclass
class _Evaluated:
    ref: _RouteRef
    candidate: RouteCandidate | None
    reason: str | None = None
    model_key: str | None = None
    provider_code: str | None = None
    adapter: str | None = None
    provider_id: uuid.UUID | None = None
    merged_params: dict[str, Any] | None = None
    credential_source: str | None = None


# --------------------------------------------------------------------------
# Route chain cache (Redis, fail-open)
# --------------------------------------------------------------------------


def _redis() -> Redis:
    url = get_settings().REDIS_URL
    client = _clients.get(url)
    if client is None:
        client = Redis.from_url(
            url, decode_responses=True, socket_connect_timeout=0.5, socket_timeout=0.5
        )
        _clients[url] = client
    return client


def _cache_key(tenant_id: uuid.UUID | None, kind: str, purpose: str) -> str:
    scope = str(tenant_id) if tenant_id is not None else "global"
    return f"routes:{scope}:{kind}:{purpose}"


def _version_text(value: str | bytes | None) -> str:
    if isinstance(value, bytes):
        return value.decode()
    return value if value is not None else "0"


def _cache_version(client: Redis, tenant_id: uuid.UUID | None) -> str:
    """Version tag captured before the DB read; any bump makes cached entries stale."""
    global_ver = _version_text(client.get(GLOBAL_VERSION_KEY))
    if tenant_id is None:
        return f"g{global_ver}"
    tenant_ver = _version_text(client.get(f"routes:ver:{tenant_id}"))
    return f"t{tenant_ver}:g{global_ver}"


def invalidate_route_cache(tenant_id: uuid.UUID | str | None = None) -> None:
    """Bump the global (None) or tenant route-chain cache version."""
    key = (
        GLOBAL_VERSION_KEY
        if tenant_id is None
        else f"routes:ver:{uuid.UUID(str(tenant_id))}"
    )
    try:
        _redis().incr(key)
    except (RedisError, OSError):
        logger.warning("route cache invalidation failed", extra={"tenant_id": str(tenant_id)})


def _ref_json(ref: _RouteRef) -> dict[str, Any]:
    return {
        "id": str(ref.id),
        "tenant_id": str(ref.tenant_id) if ref.tenant_id is not None else None,
        "provider_model_id": str(ref.provider_model_id),
        "params": ref.params,
        "priority": ref.priority,
    }


def _parse_cached(raw: str | bytes) -> tuple[str, list[_RouteRef]] | None:
    try:
        data = json.loads(raw)
        if not isinstance(data, dict) or not isinstance(data.get("v"), str):
            return None
        items = data.get("routes")
        if not isinstance(items, list):
            return None
        refs: list[_RouteRef] = []
        for item in items:
            if not isinstance(item, dict):
                return None
            priority = item["priority"]
            params = item["params"]
            tenant = item["tenant_id"]
            if isinstance(priority, bool) or not isinstance(priority, int):
                return None
            if not isinstance(params, dict) or not (tenant is None or isinstance(tenant, str)):
                return None
            refs.append(
                _RouteRef(
                    id=uuid.UUID(str(item["id"])),
                    tenant_id=uuid.UUID(tenant) if tenant is not None else None,
                    provider_model_id=uuid.UUID(str(item["provider_model_id"])),
                    params=params,
                    priority=priority,
                )
            )
    except (ValueError, TypeError, KeyError):
        return None
    return data["v"], refs


def _as_uuid(value: uuid.UUID | str | None) -> uuid.UUID | None:
    if value is None or isinstance(value, uuid.UUID):
        return value
    return uuid.UUID(str(value))


def _load_chain_rows(
    session: Session, tenant_id: uuid.UUID | None, kind: str, purpose: str
) -> list[ModelRoute]:
    from app.modules.v1.generation.models import ModelRoute

    base = select(ModelRoute).where(
        ModelRoute.kind == kind,
        ModelRoute.purpose == purpose,
        ModelRoute.enabled.is_(True),
    )
    order = (ModelRoute.priority.asc(), ModelRoute.created_at.asc(), ModelRoute.id.asc())
    if tenant_id is not None:
        rows = list(
            session.scalars(
                base.where(ModelRoute.tenant_id == tenant_id).order_by(*order)
            ).all()
        )
        if rows:
            return rows
    return list(
        session.scalars(
            base.where(ModelRoute.tenant_id.is_(None)).order_by(*order)
        ).all()
    )


def _refs_from_rows(rows: list[ModelRoute]) -> list[_RouteRef]:
    return [
        _RouteRef(r.id, r.tenant_id, r.provider_model_id, dict(r.params or {}), r.priority)
        for r in rows
    ]


def _route_chain(
    session: Session, tenant_id: uuid.UUID | None, kind: str, purpose: str
) -> list[_RouteRef]:
    """Enabled route chain: tenant-only chain if the tenant has any, else global.

    Only route references are cached; params/capabilities/pricing/credentials run
    fresh. Empty chains are cached briefly as misses with the version tag checked.
    """
    client: Redis | None = None
    version: str | None = None
    try:
        client = _redis()
        version = _cache_version(client, tenant_id)
    except (RedisError, OSError):
        client = None
    if client is None or version is None:
        return _refs_from_rows(_load_chain_rows(session, tenant_id, kind, purpose))

    cache_key = _cache_key(tenant_id, kind, purpose)
    version_tag = version

    def _decode(raw: str) -> list[_RouteRef] | CacheMiss | None:
        try:
            data = json.loads(raw)
        except (ValueError, TypeError):
            return None
        if isinstance(data, dict) and data.get("v") == version_tag and data.get("miss") is True:
            return CACHE_MISS
        cached = _parse_cached(raw)
        return cached[1] if cached is not None and cached[0] == version_tag else None

    def _encode(refs: list[_RouteRef]) -> str:
        return json.dumps({"v": version_tag, "routes": [_ref_json(r) for r in refs]})

    def _encode_miss() -> str:
        return json.dumps({"v": version_tag, "miss": True})

    def _loader() -> list[_RouteRef] | CacheMiss:
        refs = _refs_from_rows(_load_chain_rows(session, tenant_id, kind, purpose))
        return refs or CACHE_MISS

    result = cache_aside(
        cache_key, _loader, ttl_s=CACHE_TTL_S, redis=client,
        decode=_decode, encode=_encode, encode_miss=_encode_miss,
    )
    return [] if isinstance(result, CacheMiss) else result


# --------------------------------------------------------------------------
# Resolution and preview
# --------------------------------------------------------------------------


def _first_error_message(exc: AppError) -> str:
    errors = (exc.details or {}).get("errors")
    if isinstance(errors, list) and errors and isinstance(errors[0], dict):
        return str(errors[0].get("message", exc.message))
    return exc.message


def _evaluate_routes(
    session: Session,
    tenant_id: uuid.UUID | str | None,
    kind: str,
    purpose: str,
    request_params: dict[str, Any],
) -> tuple[list[_Evaluated], AppError | None]:
    tenant_uuid = _as_uuid(tenant_id)
    chain = _route_chain(session, tenant_uuid, kind, purpose)
    if not chain:
        return [], None

    from app.modules.v1.generation import credential_service, service
    from app.modules.v1.generation.models import Provider, ProviderModel

    pm_ids = {ref.provider_model_id for ref in chain}
    pms = {
        pm.id: pm
        for pm in session.scalars(
            select(ProviderModel).where(ProviderModel.id.in_(pm_ids))
        ).all()
    }
    provider_ids = {pm.provider_id for pm in pms.values()}
    providers = {
        provider.id: provider
        for provider in session.scalars(
            select(Provider).where(Provider.id.in_(provider_ids))
        ).all()
    }

    results: list[_Evaluated] = []
    first_invalid: AppError | None = None
    for ref in chain:
        pm = pms.get(ref.provider_model_id)
        if pm is None:
            results.append(_Evaluated(ref, None, "provider_model not found"))
            continue
        provider = providers.get(pm.provider_id)
        if provider is None:
            results.append(_Evaluated(ref, None, "provider not found", model_key=pm.model_key))
            continue
        if not pm.enabled:
            results.append(
                _Evaluated(
                    ref,
                    None,
                    "provider_model disabled",
                    model_key=pm.model_key,
                    provider_code=provider.code,
                    adapter=provider.adapter,
                    provider_id=provider.id,
                )
            )
            continue
        if not provider.enabled:
            results.append(
                _Evaluated(
                    ref,
                    None,
                    "provider disabled",
                    model_key=pm.model_key,
                    provider_code=provider.code,
                    adapter=provider.adapter,
                    provider_id=provider.id,
                )
            )
            continue
        try:
            merged = merge_params(pm.defaults, ref.params, request_params, pm.params_schema)
        except AppError as exc:
            if first_invalid is None:
                first_invalid = exc
            results.append(
                _Evaluated(
                    ref,
                    None,
                    f"invalid request params: {_first_error_message(exc)}",
                    model_key=pm.model_key,
                    provider_code=provider.code,
                    adapter=provider.adapter,
                    provider_id=provider.id,
                    merged_params=dict(ref.params or {}),
                )
            )
            continue
        reason = capabilities_ok(dict(pm.capabilities or {}), merged)
        if reason is not None:
            results.append(
                _Evaluated(
                    ref,
                    None,
                    reason,
                    model_key=pm.model_key,
                    provider_code=provider.code,
                    adapter=provider.adapter,
                    provider_id=provider.id,
                    merged_params=merged,
                )
            )
            continue
        price = service.effective_price(session, pm.id)
        cred = credential_service.get_active_credential(session, tenant_uuid, provider.id)
        source: str | None = None
        if cred is not None:
            source = (
                "tenant"
                if tenant_uuid is not None and cred.tenant_id == tenant_uuid
                else "platform"
            )
        candidate = RouteCandidate(
            provider_id=provider.id,
            provider_model_id=pm.id,
            provider_code=provider.code,
            adapter=provider.adapter,
            provider_config=dict(provider.config or {}),
            model_key=pm.model_key,
            params=merged,
            capabilities=dict(pm.capabilities or {}),
            unit_price=price.unit_price,
            credit_rate=price.credit_rate,
            currency=price.currency,
            credential_id=cred.id if cred is not None else None,
        )
        results.append(
            _Evaluated(
                ref,
                candidate,
                None,
                model_key=pm.model_key,
                provider_code=provider.code,
                adapter=provider.adapter,
                provider_id=provider.id,
                merged_params=merged,
                credential_source=source,
            )
        )
    return results, first_invalid


def resolve_candidates(
    session: Session,
    tenant_id: uuid.UUID | str,
    kind: str,
    purpose: str,
    request_params: dict[str, Any] | None = None,
) -> list[RouteCandidate]:
    """Resolve usable candidates in priority order; raise NO_ROUTE/INVALID_PARAMS."""
    results, first_invalid = _evaluate_routes(
        session, tenant_id, kind, purpose, request_params or {}
    )
    candidates = [ev.candidate for ev in results if ev.candidate is not None]
    if candidates:
        return candidates
    if first_invalid is not None:
        raise first_invalid
    raise AppError("NO_ROUTE", f"No model route for {kind}/{purpose}", 409)


def _entry(ev: _Evaluated) -> dict[str, Any]:
    ref = ev.ref
    entry: dict[str, Any] = {
        "route_id": str(ref.id),
        "tenant_id": str(ref.tenant_id) if ref.tenant_id is not None else None,
        "priority": ref.priority,
        "provider_model_id": str(ref.provider_model_id),
        "provider_id": str(ev.provider_id) if ev.provider_id is not None else None,
        "provider_code": ev.provider_code,
        "adapter": ev.adapter,
        "model_key": ev.model_key,
    }
    if ev.candidate is None:
        entry.update(
            {
                "status": "skipped",
                "params": (
                    ev.merged_params if ev.merged_params is not None else dict(ref.params)
                ),
                "skip_reason": ev.reason,
            }
        )
    else:
        candidate = ev.candidate
        entry.update(
            {
                "status": "candidate",
                "capabilities": candidate.capabilities,
                "params": candidate.params,
                "unit_price": str(candidate.unit_price),
                "credit_rate": str(candidate.credit_rate),
                "currency": candidate.currency,
                "credential_id": (
                    str(candidate.credential_id)
                    if candidate.credential_id is not None
                    else None
                ),
                "credential_source": ev.credential_source,
                "skip_reason": None,
            }
        )
    return entry


def preview_route(
    session: Session,
    tenant_id: uuid.UUID | str | None,
    kind: str,
    purpose: str,
    request_params: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Chain entries (candidate + skipped with reason) in priority order.

    Never raises NO_ROUTE: an empty chain returns ``[]`` and all-skipped chains
    return only skipped entries with their reasons. A usable candidate without
    an effective price still propagates ``NO_PRICE`` from ``effective_price``.
    """
    results, _ = _evaluate_routes(session, tenant_id, kind, purpose, request_params or {})
    return [_entry(ev) for ev in results]
