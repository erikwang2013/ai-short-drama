# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Model-route resolution, params merge/validation, preview and route-chain cache.

Top-level imports stay env-free so unit tests can import the pure helpers
without DATABASE_URL; DB models/services are imported lazily inside functions.
Route references (not provider/model/price data) are cached for 60s in Redis;
any Redis failure falls back to the database.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.v1.generation.params_merge import (
    capabilities_ok,
    merge_params,
    validate_request_params,
)
from app.modules.v1.generation.pricing import estimate_amount, estimate_credits
from app.modules.v1.generation.route_cache import (
    CACHE_TTL_S,
    _route_chain,
    _RouteRef,
    invalidate_route_cache,
)

__all__ = [
    "CACHE_TTL_S",
    "normalize_purpose",
    "RouteCandidate",
    "capabilities_ok",
    "invalidate_route_cache",
    "merge_params",
    "preview_route",
    "resolve_candidates",
    "validate_request_params",
]

_STRUCTURED_OUTPUT_PURPOSES = frozenset({"script_structure", "storyboard"})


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
    unit: str = "request"


def normalize_purpose(purpose: str) -> str:
    """Trim route purpose and reject blank/oversized values with a 422 error."""
    normalized = purpose.strip() if isinstance(purpose, str) else ""
    if not normalized or len(normalized) > 100:
        raise AppError(
            "VALIDATION_ERROR",
            "purpose must be 1-100 non-blank characters",
            422,
        )
    return normalized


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


def _as_uuid(value: uuid.UUID | str | None) -> uuid.UUID | None:
    if value is None or isinstance(value, uuid.UUID):
        return value
    return uuid.UUID(str(value))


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
    purpose = normalize_purpose(purpose)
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
            candidate_config = (exc.details or {}).get("source") == "candidate"
            if candidate_config:
                preview_params: dict[str, Any] = {}
                for layer in (pm.defaults, ref.params, request_params):
                    if layer:
                        preview_params.update(layer)
                skip_reason = f"invalid candidate params: {_first_error_message(exc)}"
            else:
                if first_invalid is None:
                    first_invalid = exc
                preview_params = dict(ref.params or {})
                skip_reason = f"invalid request params: {_first_error_message(exc)}"
            results.append(
                _Evaluated(
                    ref,
                    None,
                    skip_reason,
                    model_key=pm.model_key,
                    provider_code=provider.code,
                    adapter=provider.adapter,
                    provider_id=provider.id,
                    merged_params=preview_params,
                )
            )
            continue
        reason = capabilities_ok(
            dict(pm.capabilities or {}),
            merged,
            require_structured_output=purpose in _STRUCTURED_OUTPUT_PURPOSES,
        )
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
        try:
            price = service.effective_price(session, pm.id)
        except AppError as exc:
            if exc.code != "NO_PRICE":
                raise
            results.append(
                _Evaluated(
                    ref,
                    None,
                    "no_price",
                    model_key=pm.model_key,
                    provider_code=provider.code,
                    adapter=provider.adapter,
                    provider_id=provider.id,
                    merged_params=merged,
                )
            )
            continue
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
            unit=price.unit,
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
    purpose = normalize_purpose(purpose)
    results, first_invalid = _evaluate_routes(
        session, tenant_id, kind, purpose, request_params or {}
    )
    candidates = [ev.candidate for ev in results if ev.candidate is not None]
    if candidates:
        return candidates
    if first_invalid is not None:
        raise first_invalid
    if any(ev.reason == "no_price" for ev in results):
        raise AppError("NO_PRICE", "No effective price for provider model", 409)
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
                "unit": candidate.unit,
                "unit_price": str(candidate.unit_price),
                "credit_rate": str(candidate.credit_rate),
                "currency": candidate.currency,
                "estimated_amount": str(
                    estimate_amount(candidate.unit_price, candidate.unit, candidate.params)
                ),
                "estimated_credits": str(
                    estimate_credits(
                        candidate.unit_price,
                        candidate.credit_rate,
                        candidate.unit,
                        candidate.params,
                    )
                ),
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

    Never raises NO_ROUTE or NO_PRICE: an empty chain returns ``[]`` and
    all-skipped chains return only skipped entries with their reasons,
    including candidates skipped as ``no_price``. Blank purposes are rejected.
    """
    purpose = normalize_purpose(purpose)
    results, _ = _evaluate_routes(session, tenant_id, kind, purpose, request_params or {})
    return [_entry(ev) for ev in results]
