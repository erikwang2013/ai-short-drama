# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Admin and tenant CRUD for model_route chains (audit + cache invalidation)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.v1.generation.route_resolver import invalidate_route_cache

if TYPE_CHECKING:
    from app.modules.v1.generation import schemas
    from app.modules.v1.generation.models import ModelRoute


def _route_meta(row: ModelRoute) -> dict[str, Any]:
    return {
        "route_id": str(row.id),
        "tenant_id": str(row.tenant_id) if row.tenant_id is not None else None,
        "kind": row.kind,
        "provider_model_id": str(row.provider_model_id),
        "priority": row.priority,
        "enabled": row.enabled,
    }


def _require_model_for_kind(
    session: Session, provider_model_id: uuid.UUID, kind: str
) -> None:
    from app.modules.v1.generation.models import ProviderModel

    pm = session.get(ProviderModel, provider_model_id)
    if pm is None:
        raise AppError("NOT_FOUND", "Provider model not found", 404)
    if pm.kind != kind:
        raise AppError(
            "VALIDATION_ERROR", "Provider model kind does not match route kind", 422
        )


def _check_duplicate(
    session: Session,
    tenant_id: uuid.UUID | None,
    kind: str,
    purpose: str,
    priority: int,
    exclude_id: uuid.UUID | None = None,
) -> None:
    from app.modules.v1.generation.models import ModelRoute

    query = select(ModelRoute.id).where(
        ModelRoute.kind == kind,
        ModelRoute.purpose == purpose,
        ModelRoute.priority == priority,
    )
    if tenant_id is None:
        query = query.where(ModelRoute.tenant_id.is_(None))
    else:
        query = query.where(ModelRoute.tenant_id == tenant_id)
    if exclude_id is not None:
        query = query.where(ModelRoute.id != exclude_id)
    if session.scalar(query) is not None:
        raise AppError("CONFLICT", "Route priority already exists for this chain", 409)


def _commit(session: Session) -> None:
    from sqlalchemy.exc import IntegrityError

    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise AppError("CONFLICT", "Model route conflict", 409) from exc


def list_model_routes() -> list[schemas.ModelRouteOut]:
    from app.core.db import SessionLocal
    from app.modules.v1.generation import schemas
    from app.modules.v1.generation.models import ModelRoute

    with SessionLocal() as session:
        rows = session.scalars(
            select(ModelRoute).order_by(
                ModelRoute.kind,
                ModelRoute.purpose,
                ModelRoute.priority,
                ModelRoute.created_at,
                ModelRoute.id,
            )
        ).all()
        return [schemas.ModelRouteOut.model_validate(row) for row in rows]


def create_model_route(
    audit_tenant_id: uuid.UUID,
    actor_id: uuid.UUID,
    payload: schemas.ModelRouteCreate,
) -> schemas.ModelRouteOut:
    from app.core.audit import audit
    from app.core.db import SessionLocal
    from app.modules.v1.generation import schemas
    from app.modules.v1.generation.models import ModelRoute

    with SessionLocal() as session:
        _require_model_for_kind(session, payload.provider_model_id, payload.kind)
        _check_duplicate(
            session, payload.tenant_id, payload.kind, payload.purpose, payload.priority
        )
        row = ModelRoute(
            tenant_id=payload.tenant_id,
            kind=payload.kind,
            purpose=payload.purpose,
            provider_model_id=payload.provider_model_id,
            params=payload.params,
            priority=payload.priority,
            enabled=payload.enabled,
        )
        session.add(row)
        session.flush()
        session.refresh(row)
        audit(
            session,
            tenant_id=audit_tenant_id,
            actor_id=actor_id,
            action="model.route.create",
            target_type="model_route",
            target_id=row.id,
            meta=_route_meta(row),
        )
        _commit(session)
        out = schemas.ModelRouteOut.model_validate(row)
    invalidate_route_cache(payload.tenant_id)
    return out


def update_model_route(
    audit_tenant_id: uuid.UUID,
    actor_id: uuid.UUID,
    route_id: uuid.UUID,
    payload: schemas.ModelRouteUpdate,
) -> schemas.ModelRouteOut:
    from app.core.audit import audit
    from app.core.db import SessionLocal
    from app.modules.v1.generation import schemas
    from app.modules.v1.generation.models import ModelRoute

    updates = payload.model_dump(exclude_unset=True)
    with SessionLocal() as session:
        row = session.get(ModelRoute, route_id)
        if row is None:
            raise AppError("NOT_FOUND", "Model route not found", 404)
        old_tenant = row.tenant_id
        new_tenant = updates["tenant_id"] if "tenant_id" in updates else row.tenant_id
        new_kind = updates.get("kind", row.kind)
        new_purpose = updates.get("purpose", row.purpose)
        new_priority = updates.get("priority", row.priority)
        new_pm = updates.get("provider_model_id", row.provider_model_id)
        if "provider_model_id" in updates or "kind" in updates:
            _require_model_for_kind(session, new_pm, new_kind)
        if any(k in updates for k in ("tenant_id", "kind", "purpose", "priority")):
            _check_duplicate(
                session,
                new_tenant,
                new_kind,
                new_purpose,
                new_priority,
                exclude_id=row.id,
            )
        for field, value in updates.items():
            setattr(row, field, value)
        session.flush()
        session.refresh(row)
        meta = _route_meta(row)
        meta["fields"] = sorted(updates)
        audit(
            session,
            tenant_id=audit_tenant_id,
            actor_id=actor_id,
            action="model.route.update",
            target_type="model_route",
            target_id=row.id,
            meta=meta,
        )
        _commit(session)
        out = schemas.ModelRouteOut.model_validate(row)
        final_tenant = row.tenant_id
    for scope in {old_tenant, final_tenant}:
        invalidate_route_cache(scope)
    return out


def delete_model_route(
    audit_tenant_id: uuid.UUID, actor_id: uuid.UUID, route_id: uuid.UUID
) -> None:
    from app.core.audit import audit
    from app.core.db import SessionLocal
    from app.modules.v1.generation.models import ModelRoute

    with SessionLocal() as session:
        row = session.get(ModelRoute, route_id)
        if row is None:
            raise AppError("NOT_FOUND", "Model route not found", 404)
        tenant_id = row.tenant_id
        meta = _route_meta(row)
        session.delete(row)
        session.flush()
        audit(
            session,
            tenant_id=audit_tenant_id,
            actor_id=actor_id,
            action="model.route.delete",
            target_type="model_route",
            target_id=route_id,
            meta=meta,
        )
        _commit(session)
    invalidate_route_cache(tenant_id)


def _require_custom_route_feature(session: Session, tenant_id: uuid.UUID) -> None:
    from app.core.entitlements import resolve_entitlements

    if not resolve_entitlements(session, tenant_id).features.custom_model_route:
        raise AppError("FORBIDDEN", "Custom model route is not enabled for this tenant", 403)


def list_model_catalog(kind: str | None = None) -> list[schemas.ModelCatalogItem]:
    """Enabled models under enabled providers with a currently effective price."""
    from app.core.db import SessionLocal
    from app.modules.v1.generation import schemas
    from app.modules.v1.generation.models import ModelPrice, Provider, ProviderModel

    now = datetime.now(timezone.utc)
    latest_price_id = (
        select(ModelPrice.id)
        .where(
            ModelPrice.provider_model_id == ProviderModel.id,
            ModelPrice.effective_from <= now,
        )
        .order_by(
            ModelPrice.effective_from.desc(),
            ModelPrice.created_at.desc(),
            ModelPrice.id.desc(),
        )
        .limit(1)
        .correlate(ProviderModel)
        .scalar_subquery()
    )
    stmt = (
        select(ProviderModel, Provider, ModelPrice)
        .join(Provider, Provider.id == ProviderModel.provider_id)
        .join(ModelPrice, ModelPrice.id == latest_price_id)
        .where(Provider.enabled.is_(True), ProviderModel.enabled.is_(True))
        .order_by(Provider.code, ProviderModel.model_key)
    )
    if kind is not None:
        stmt = stmt.where(ProviderModel.kind == kind)
    with SessionLocal() as session:
        rows = session.execute(stmt).all()
    return [
        schemas.ModelCatalogItem(
            provider_code=provider.code,
            provider_name=provider.name,
            model_key=pm.model_key,
            display_name=pm.display_name,
            kind=pm.kind,
            capabilities=dict(pm.capabilities or {}),
            defaults=dict(pm.defaults or {}),
            unit_price=price.unit_price,
            credit_rate=price.credit_rate,
            currency=price.currency,
            price_effective_from=price.effective_from,
        )
        for pm, provider, price in rows
    ]


def list_tenant_routes(tenant_id: uuid.UUID) -> list[schemas.ModelRouteOut]:
    from app.core.db import with_tenant
    from app.modules.v1.generation import schemas
    from app.modules.v1.generation.models import ModelRoute

    with with_tenant(tenant_id) as session:
        _require_custom_route_feature(session, tenant_id)
        rows = session.scalars(
            select(ModelRoute)
            .where(ModelRoute.tenant_id == tenant_id)
            .order_by(
                ModelRoute.kind,
                ModelRoute.purpose,
                ModelRoute.priority,
                ModelRoute.created_at,
                ModelRoute.id,
            )
        ).all()
        return [schemas.ModelRouteOut.model_validate(row) for row in rows]


def set_tenant_routes(
    tenant_id: uuid.UUID,
    actor_id: uuid.UUID,
    payload: schemas.ModelRouteChainPut,
) -> list[schemas.ModelRouteOut]:
    from app.core.audit import audit
    from app.core.db import with_tenant
    from app.modules.v1.generation import schemas
    from app.modules.v1.generation.models import ModelRoute, ProviderModel

    outs: list[schemas.ModelRouteOut] = []
    with with_tenant(tenant_id) as session:
        # Serialize chain replacement per tenant; validation and replace share this tx.
        session.execute(
            text("SELECT id FROM erik_tenant WHERE id = :tid FOR UPDATE"), {"tid": tenant_id}
        )
        _require_custom_route_feature(session, tenant_id)
        priorities = [item.priority for item in payload.routes]
        if len(set(priorities)) != len(priorities):
            raise AppError("CONFLICT", "Duplicate route priority in chain", 409)
        pm_ids = {item.provider_model_id for item in payload.routes}
        if pm_ids:
            pms = {
                pm.id: pm
                for pm in session.scalars(
                    select(ProviderModel).where(ProviderModel.id.in_(pm_ids))
                ).all()
            }
            for item in payload.routes:
                pm = pms.get(item.provider_model_id)
                if pm is None:
                    raise AppError("NOT_FOUND", "Provider model not found", 404)
                if pm.kind != payload.kind:
                    raise AppError(
                        "VALIDATION_ERROR",
                        "Provider model kind does not match route kind",
                        422,
                    )
        session.execute(
            delete(ModelRoute).where(
                ModelRoute.tenant_id == tenant_id,
                ModelRoute.kind == payload.kind,
                ModelRoute.purpose == payload.purpose,
            )
        )
        rows = [
            ModelRoute(
                tenant_id=tenant_id,
                kind=payload.kind,
                purpose=payload.purpose,
                provider_model_id=item.provider_model_id,
                params=item.params,
                priority=item.priority,
                enabled=item.enabled,
            )
            for item in payload.routes
        ]
        session.add_all(rows)
        session.flush()
        for row in rows:
            session.refresh(row)
        ordered = sorted(rows, key=lambda row: row.priority)
        audit(
            session,
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="model.route.tenant_update",
            target_type="model_route",
            target_id=None,
            meta={
                "kind": payload.kind,
                "count": len(ordered),
                "route_ids": [str(row.id) for row in ordered],
            },
        )
        outs = [schemas.ModelRouteOut.model_validate(row) for row in ordered]
    invalidate_route_cache(tenant_id)
    return outs
