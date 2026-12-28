# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Provider/model/price admin CRUD, effective pricing and model snapshots."""

import uuid
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlsplit

import httpx
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, object_session

from app.core.audit import audit
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.errors import AppError
from app.modules.v1.generation import credential_service, schemas
from app.modules.v1.generation.models import ModelPrice, Provider, ProviderModel
from app.providers.base import ProviderRuntime
from app.providers.http import SafeHttpClient, host_allowlisted
from app.providers.registry import adapter_is_mock, get_adapter_class

_PROVIDER_CONFLICT = "Provider code already exists"
_PROVIDER_MODEL_CONFLICT = "Model key already exists for this provider"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _utc(value: datetime | None) -> datetime:
    if value is None:
        return _now()
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _commit_or_conflict(session: Session, message: str) -> None:
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise AppError("CONFLICT", message, 409) from exc


def list_providers() -> list[schemas.ProviderOut]:
    with SessionLocal() as session:
        rows = session.scalars(select(Provider).order_by(Provider.code)).all()
        return [schemas.ProviderOut.model_validate(row) for row in rows]


def _check_base_url_allowlist(base_url: str | None) -> None:
    allowlist = get_settings().PROVIDER_BASE_URL_ALLOWLIST
    if base_url and not host_allowlisted(base_url, allowlist):
        host = urlsplit(base_url).hostname or base_url
        message = f"base_url host {host!r} is not allowed by PROVIDER_BASE_URL_ALLOWLIST"
        raise AppError("VALIDATION_ERROR", message, 422)


def create_provider(
    tenant_id: uuid.UUID, actor_id: uuid.UUID, payload: schemas.ProviderCreate
) -> schemas.ProviderOut:
    get_adapter_class(payload.adapter)
    _check_base_url_allowlist(payload.base_url)
    with SessionLocal() as session:
        duplicate = session.scalar(
            select(Provider.id).where(Provider.code == payload.code)
        )
        if duplicate is not None:
            raise AppError("CONFLICT", _PROVIDER_CONFLICT, 409)
        provider = Provider(
            code=payload.code,
            name=payload.name,
            adapter=payload.adapter,
            base_url=payload.base_url,
            credential_ref=payload.credential_ref,
            config=payload.config,
            enabled=payload.enabled,
        )
        session.add(provider)
        session.flush()
        session.refresh(provider)
        audit(
            session,
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="model.provider.create",
            target_type="provider",
            target_id=provider.id,
            meta={
                "code": provider.code,
                "adapter": provider.adapter,
                "enabled": provider.enabled,
            },
        )
        _commit_or_conflict(session, _PROVIDER_CONFLICT)
        return schemas.ProviderOut.model_validate(provider)


def update_provider(
    tenant_id: uuid.UUID,
    actor_id: uuid.UUID,
    provider_id: uuid.UUID,
    payload: schemas.ProviderUpdate,
) -> schemas.ProviderOut:
    updates = payload.model_dump(exclude_unset=True)
    with SessionLocal() as session:
        provider = session.get(Provider, provider_id)
        if provider is None:
            raise AppError("NOT_FOUND", "Provider not found", 404)
        if "adapter" in updates:
            get_adapter_class(updates["adapter"])
        if "base_url" in updates:
            _check_base_url_allowlist(updates["base_url"])
        if "code" in updates and updates["code"] != provider.code:
            duplicate = session.scalar(
                select(Provider.id).where(
                    Provider.code == updates["code"], Provider.id != provider.id
                )
            )
            if duplicate is not None:
                raise AppError("CONFLICT", _PROVIDER_CONFLICT, 409)
        for field, value in updates.items():
            setattr(provider, field, value)
        provider.updated_at = _now()
        session.flush()
        session.refresh(provider)
        audit(
            session,
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="model.provider.update",
            target_type="provider",
            target_id=provider.id,
            meta={
                "code": provider.code,
                "adapter": provider.adapter,
                "fields": sorted(updates),
            },
        )
        _commit_or_conflict(session, _PROVIDER_CONFLICT)
        return schemas.ProviderOut.model_validate(provider)


def _upstream_message(response: httpx.Response) -> str:
    try:
        body: Any = response.json()
    except ValueError:
        body = None
    if isinstance(body, dict):
        error = body.get("error")
        if isinstance(error, dict) and isinstance(error.get("message"), str):
            return f"HTTP {response.status_code}: {error['message']}"
        for key in ("message", "detail", "error"):
            value = body.get(key)
            if isinstance(value, str) and value:
                return f"HTTP {response.status_code}: {value}"
    snippet = response.text.strip()[:200]
    if snippet:
        return f"HTTP {response.status_code}: {snippet}"
    return f"HTTP {response.status_code}"


def _probe_error(message: str, secret: str | None) -> str:
    for value in (secret, (secret or "").strip()):
        if value:
            message = message.replace(value, "***")
    return message[:500]


def _probe(
    *,
    provider_code: str,
    adapter: str,
    base_url: str | None,
    credential_ref: str | None,
    config: dict[str, Any],
    secret: str | None = None,
) -> dict[str, Any]:
    try:
        adapter_cls = get_adapter_class(adapter)
    except AppError as exc:
        return {"ok": False, "error": exc.message}
    # Mock adapters need no network or credential; real ones do, even if mock-backed.
    if adapter_is_mock(adapter):
        return {"ok": True}
    if secret is None and credential_ref:
        secret = credential_service.resolve_credential_ref(credential_ref)
        if secret is None:
            return {"ok": False, "error": f"Missing credential: {credential_ref}"}
    if not base_url:
        return {"ok": False, "error": "base_url is required"}
    if secret is None:
        return {"ok": False, "error": "Missing credential"}
    try:
        with SafeHttpClient(timeout_s=5.0) as http:
            runtime = ProviderRuntime(
                provider_code=provider_code,
                adapter=adapter,
                base_url=base_url,
                config=config,
                model_key="",
                secret=secret,
                http=http,
            )
            instance = adapter_cls(runtime)
            ping = getattr(instance, "ping", None)
            if callable(ping):
                ping()
                return {"ok": True}
            response = http.get(base_url)
            if response.status_code >= 400:
                error_message = _probe_error(_upstream_message(response), secret)
                return {"ok": False, "error": error_message}
            return {"ok": True}
    except Exception as exc:  # noqa: BLE001 - probe failures are reported, not raised
        return {"ok": False, "error": _probe_error(str(exc), secret)}


def test_provider(
    tenant_id: uuid.UUID, actor_id: uuid.UUID, provider_id: uuid.UUID
) -> dict[str, Any]:
    secret: str | None = None
    decrypt_error: str | None = None
    with SessionLocal() as session:
        provider = session.get(Provider, provider_id)
        if provider is None:
            raise AppError("NOT_FOUND", "Provider not found", 404)
        code = provider.code
        adapter = provider.adapter
        base_url = provider.base_url
        credential_ref = provider.credential_ref
        config = dict(provider.config or {})
        if not adapter_is_mock(adapter):
            cred = credential_service.get_active_credential(session, None, provider.id)
            if cred is not None:
                try:
                    secret = credential_service.decrypt_credential(cred)
                except AppError:
                    decrypt_error = "Stored credential could not be decrypted"
    if decrypt_error is not None:
        result: dict[str, Any] = {"ok": False, "error": decrypt_error}
    else:
        result = _probe(
            provider_code=code,
            adapter=adapter,
            base_url=base_url,
            credential_ref=credential_ref,
            config=config,
            secret=secret,
        )
    with SessionLocal() as session:
        audit(
            session,
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="model.provider.test",
            target_type="provider",
            target_id=provider_id,
            meta={"adapter": adapter, "ok": result["ok"]},
        )
        session.commit()
    return result


def list_provider_models(provider_id: uuid.UUID) -> list[schemas.ProviderModelOut]:
    with SessionLocal() as session:
        if session.get(Provider, provider_id) is None:
            raise AppError("NOT_FOUND", "Provider not found", 404)
        rows = session.scalars(
            select(ProviderModel)
            .where(ProviderModel.provider_id == provider_id)
            .order_by(ProviderModel.model_key, ProviderModel.id)
        ).all()
        return [schemas.ProviderModelOut.model_validate(row) for row in rows]


def create_provider_model(
    tenant_id: uuid.UUID,
    actor_id: uuid.UUID,
    provider_id: uuid.UUID,
    payload: schemas.ProviderModelCreate,
) -> schemas.ProviderModelOut:
    with SessionLocal() as session:
        if session.get(Provider, provider_id) is None:
            raise AppError("NOT_FOUND", "Provider not found", 404)
        duplicate = session.scalar(
            select(ProviderModel.id).where(
                ProviderModel.provider_id == provider_id,
                ProviderModel.model_key == payload.model_key,
            )
        )
        if duplicate is not None:
            raise AppError("CONFLICT", _PROVIDER_MODEL_CONFLICT, 409)
        provider_model = ProviderModel(
            provider_id=provider_id,
            model_key=payload.model_key,
            display_name=payload.display_name,
            kind=payload.kind,
            capabilities=payload.capabilities,
            defaults=payload.defaults,
            params_schema=payload.params_schema,
            enabled=payload.enabled,
        )
        session.add(provider_model)
        session.flush()
        session.refresh(provider_model)
        audit(
            session,
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="model.provider_model.create",
            target_type="provider_model",
            target_id=provider_model.id,
            meta={
                "provider_id": str(provider_id),
                "model_key": provider_model.model_key,
                "kind": provider_model.kind,
                "enabled": provider_model.enabled,
            },
        )
        _commit_or_conflict(session, _PROVIDER_MODEL_CONFLICT)
        return schemas.ProviderModelOut.model_validate(provider_model)


def update_provider_model(
    tenant_id: uuid.UUID,
    actor_id: uuid.UUID,
    model_id: uuid.UUID,
    payload: schemas.ProviderModelUpdate,
) -> schemas.ProviderModelOut:
    updates = payload.model_dump(exclude_unset=True)
    with SessionLocal() as session:
        provider_model = session.get(ProviderModel, model_id)
        if provider_model is None:
            raise AppError("NOT_FOUND", "Provider model not found", 404)
        if "model_key" in updates and updates["model_key"] != provider_model.model_key:
            duplicate = session.scalar(
                select(ProviderModel.id).where(
                    ProviderModel.provider_id == provider_model.provider_id,
                    ProviderModel.model_key == updates["model_key"],
                    ProviderModel.id != provider_model.id,
                )
            )
            if duplicate is not None:
                raise AppError("CONFLICT", _PROVIDER_MODEL_CONFLICT, 409)
        for field, value in updates.items():
            setattr(provider_model, field, value)
        provider_model.updated_at = _now()
        session.flush()
        session.refresh(provider_model)
        audit(
            session,
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="model.provider_model.update",
            target_type="provider_model",
            target_id=provider_model.id,
            meta={
                "provider_id": str(provider_model.provider_id),
                "model_key": provider_model.model_key,
                "fields": sorted(updates),
            },
        )
        _commit_or_conflict(session, _PROVIDER_MODEL_CONFLICT)
        return schemas.ProviderModelOut.model_validate(provider_model)


def provider_model_snapshot(
    provider_model: ProviderModel, provider: Provider | None = None
) -> dict[str, Any]:
    """Stable, JSON-serialisable provider/model fields for routing and task snapshots."""
    if provider is None:
        session = object_session(provider_model)
        if session is not None:
            provider = session.get(Provider, provider_model.provider_id)
    return {
        "provider_model_id": str(provider_model.id),
        "provider_id": str(provider_model.provider_id),
        "provider_code": provider.code if provider is not None else None,
        "adapter": provider.adapter if provider is not None else None,
        "model_key": provider_model.model_key,
        "display_name": provider_model.display_name,
        "kind": provider_model.kind,
        "capabilities": dict(provider_model.capabilities or {}),
        "defaults": dict(provider_model.defaults or {}),
        "params_schema": provider_model.params_schema,
        "enabled": provider_model.enabled,
    }


def effective_price(
    session: Session,
    provider_model_id: uuid.UUID | str,
    at: datetime | None = None,
) -> ModelPrice:
    pid = (
        provider_model_id
        if isinstance(provider_model_id, uuid.UUID)
        else uuid.UUID(str(provider_model_id))
    )
    moment = _utc(at)
    price = session.scalar(
        select(ModelPrice)
        .where(
            ModelPrice.provider_model_id == pid,
            ModelPrice.effective_from <= moment,
        )
        .order_by(
            ModelPrice.effective_from.desc(),
            ModelPrice.created_at.desc(),
            ModelPrice.id.desc(),
        )
        .limit(1)
    )
    if price is None:
        raise AppError("NO_PRICE", "No effective price for provider model", 409)
    return price


def list_model_prices(
    provider_model_id: uuid.UUID | None = None,
) -> list[schemas.ModelPriceOut]:
    query = select(ModelPrice)
    if provider_model_id is not None:
        query = query.where(ModelPrice.provider_model_id == provider_model_id)
    query = query.order_by(ModelPrice.effective_from.desc(), ModelPrice.id.desc())
    with SessionLocal() as session:
        rows = session.scalars(query).all()
        return [schemas.ModelPriceOut.model_validate(row) for row in rows]


def create_model_price(
    tenant_id: uuid.UUID, actor_id: uuid.UUID, payload: schemas.ModelPriceCreate
) -> schemas.ModelPriceOut:
    with SessionLocal() as session:
        if session.get(ProviderModel, payload.provider_model_id) is None:
            raise AppError("NOT_FOUND", "Provider model not found", 404)
        price = ModelPrice(
            provider_model_id=payload.provider_model_id,
            unit=payload.unit,
            unit_price=payload.unit_price,
            credit_rate=payload.credit_rate,
            currency=payload.currency,
            effective_from=_utc(payload.effective_from),
        )
        session.add(price)
        session.flush()
        session.refresh(price)
        audit(
            session,
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="model.price.create",
            target_type="model_price",
            target_id=price.id,
            meta={
                "provider_model_id": str(price.provider_model_id),
                "unit": price.unit,
                "currency": price.currency,
            },
        )
        session.commit()
        return schemas.ModelPriceOut.model_validate(price)


def update_model_price(
    tenant_id: uuid.UUID,
    actor_id: uuid.UUID,
    price_id: uuid.UUID,
    payload: schemas.ModelPriceUpdate,
) -> schemas.ModelPriceOut:
    updates = payload.model_dump(exclude_unset=True)
    if "effective_from" in updates:
        updates["effective_from"] = _utc(updates["effective_from"])
    with SessionLocal() as session:
        price = session.get(ModelPrice, price_id)
        if price is None:
            raise AppError("NOT_FOUND", "Model price not found", 404)
        for field, value in updates.items():
            setattr(price, field, value)
        session.flush()
        session.refresh(price)
        audit(
            session,
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="model.price.update",
            target_type="model_price",
            target_id=price.id,
            meta={
                "provider_model_id": str(price.provider_model_id),
                "fields": sorted(updates),
            },
        )
        session.commit()
        return schemas.ModelPriceOut.model_validate(price)
