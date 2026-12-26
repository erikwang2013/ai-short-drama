# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Redis-backed route-chain cache with versioned invalidation and DB fallback."""

from __future__ import annotations

import json
import logging
import uuid
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.cache import CACHE_MISS, CacheMiss, cache_aside
from app.core.config import get_settings

if TYPE_CHECKING:
    from app.modules.v1.generation.models import ModelRoute

logger = logging.getLogger(__name__)

CACHE_TTL_S = 60
GLOBAL_VERSION_KEY = "routes:ver:global"

_clients: dict[str, Redis] = {}


@dataclass(frozen=True)
class _RouteRef:
    id: uuid.UUID
    tenant_id: uuid.UUID | None
    provider_model_id: uuid.UUID
    params: dict[str, Any]
    priority: int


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


