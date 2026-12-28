# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Provider credential storage (platform + tenant BYOK) and secret resolution."""

import os
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core import kms
from app.core.audit import audit
from app.core.db import SessionLocal, with_tenant
from app.core.entitlements import resolve_entitlements
from app.core.errors import AppError
from app.modules.v1.generation import schemas
from app.modules.v1.generation.models import Provider, ProviderCredential


def _now() -> datetime:
    return datetime.now(timezone.utc)


def get_active_credential(
    session: Session, tenant_id: uuid.UUID | None, provider_id: uuid.UUID
) -> ProviderCredential | None:
    """Active credential for provider; tenant-owned beats platform, newest wins ties."""
    query = select(ProviderCredential).where(
        ProviderCredential.provider_id == provider_id,
        ProviderCredential.status == "active",
    )
    if tenant_id is None:
        query = query.where(ProviderCredential.tenant_id.is_(None))
    else:
        query = query.where(
            or_(
                ProviderCredential.tenant_id == tenant_id,
                ProviderCredential.tenant_id.is_(None),
            )
        )
    query = query.order_by(
        ProviderCredential.tenant_id.is_(None),
        ProviderCredential.created_at.desc(),
        ProviderCredential.id.desc(),
    )
    return session.scalars(query.limit(1)).first()


def decrypt_credential(cred: ProviderCredential) -> str:
    return kms.decrypt_secret(cred.secret_cipher)


def resolve_credential_ref(ref: str | None) -> str | None:
    """Resolve a provider-level reference; only ``env:NAME`` is supported today."""
    if not ref:
        return None
    scheme, _, target = ref.partition(":")
    if scheme == "env":
        value = os.environ.get(target.strip())
        return value if value else None
    return None


def resolve_credential_secret(
    session: Session, tenant_id: uuid.UUID | None, provider: Provider
) -> str | None:
    """Resolve the provider secret: active BYOK/platform row first, else credential_ref.

    Caller owns the transaction; when a credential row resolves, its ``last_used_at``
    is updated and flushed in ``session`` (persisted when the caller commits).
    """
    cred = get_active_credential(session, tenant_id, provider.id)
    if cred is not None:
        secret = decrypt_credential(cred)
        cred.last_used_at = _now()
        session.flush()
        return secret
    return resolve_credential_ref(provider.credential_ref)


def credential_masked(row: ProviderCredential) -> dict[str, Any]:
    """Write-only view: ids/name/status plus at most a 4-char suffix."""
    try:
        secret = decrypt_credential(row)
        last4 = secret[-4:] if len(secret) >= 8 else "****"
    except AppError:
        last4 = "****"
    return {
        "id": row.id,
        "name": row.name,
        "status": row.status,
        "provider_id": row.provider_id,
        "last4": last4,
    }


def _require_provider(session: Session, provider_id: uuid.UUID) -> Provider:
    provider = session.get(Provider, provider_id)
    if provider is None:
        raise AppError("NOT_FOUND", "Provider not found", 404)
    return provider


def _audit_meta(row: ProviderCredential) -> dict[str, Any]:
    # Free-text name is omitted: audit hygiene rejects email/URL/token-like strings.
    return {
        "credential_id": str(row.id),
        "provider_id": str(row.provider_id),
        "status": row.status,
    }


def _new_credential(
    *,
    tenant_id: uuid.UUID | None,
    actor_id: uuid.UUID,
    payload: schemas.CredentialCreate,
) -> ProviderCredential:
    return ProviderCredential(
        tenant_id=tenant_id,
        provider_id=payload.provider_id,
        name=payload.name,
        secret_cipher=kms.encrypt_secret(payload.secret),
        key_version=kms.key_version(),
        extra=payload.extra,
        status="active",
        created_by=actor_id,
    )


def list_platform_credentials() -> list[dict[str, Any]]:
    with SessionLocal() as session:
        rows = session.scalars(
            select(ProviderCredential)
            .where(ProviderCredential.tenant_id.is_(None))
            .order_by(
                ProviderCredential.created_at.desc(), ProviderCredential.id.desc()
            )
        ).all()
        return [credential_masked(row) for row in rows]


def create_platform_credential(
    audit_tenant_id: uuid.UUID,
    actor_id: uuid.UUID,
    payload: schemas.CredentialCreate,
) -> dict[str, Any]:
    with SessionLocal() as session:
        _require_provider(session, payload.provider_id)
        row = _new_credential(tenant_id=None, actor_id=actor_id, payload=payload)
        session.add(row)
        session.flush()
        audit(
            session,
            tenant_id=audit_tenant_id,
            actor_id=actor_id,
            action="model.credential.create",
            target_type="provider_credential",
            target_id=row.id,
            meta=_audit_meta(row),
        )
        session.commit()
        return credential_masked(row)


def revoke_platform_credential(
    audit_tenant_id: uuid.UUID, actor_id: uuid.UUID, credential_id: uuid.UUID
) -> None:
    with SessionLocal() as session:
        row = session.get(ProviderCredential, credential_id)
        if row is None or row.tenant_id is not None:
            raise AppError("NOT_FOUND", "Credential not found", 404)
        if row.status == "revoked":
            return
        row.status = "revoked"
        session.flush()
        audit(
            session,
            tenant_id=audit_tenant_id,
            actor_id=actor_id,
            action="model.credential.revoke",
            target_type="provider_credential",
            target_id=row.id,
            meta=_audit_meta(row),
        )
        session.commit()


def list_tenant_credentials(tenant_id: uuid.UUID) -> list[dict[str, Any]]:
    with with_tenant(tenant_id) as session:
        rows = session.scalars(
            select(ProviderCredential)
            .where(ProviderCredential.tenant_id == tenant_id)
            .order_by(
                ProviderCredential.created_at.desc(), ProviderCredential.id.desc()
            )
        ).all()
        return [credential_masked(row) for row in rows]


def create_tenant_credential(
    tenant_id: uuid.UUID,
    actor_id: uuid.UUID,
    payload: schemas.CredentialCreate,
) -> dict[str, Any]:
    with with_tenant(tenant_id) as session:
        if not resolve_entitlements(session, tenant_id).features.byok:
            raise AppError("FORBIDDEN", "BYOK is not enabled for this tenant", 403)
        _require_provider(session, payload.provider_id)
        row = _new_credential(tenant_id=tenant_id, actor_id=actor_id, payload=payload)
        session.add(row)
        session.flush()
        audit(
            session,
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="model.credential.create",
            target_type="provider_credential",
            target_id=row.id,
            meta=_audit_meta(row),
        )
        return credential_masked(row)


def revoke_tenant_credential(
    tenant_id: uuid.UUID, actor_id: uuid.UUID, credential_id: uuid.UUID
) -> None:
    with with_tenant(tenant_id) as session:
        row = session.get(ProviderCredential, credential_id)
        if row is None or row.tenant_id != tenant_id:
            raise AppError("NOT_FOUND", "Credential not found", 404)
        if row.status == "revoked":
            return
        row.status = "revoked"
        session.flush()
        audit(
            session,
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="model.credential.revoke",
            target_type="provider_credential",
            target_id=row.id,
            meta=_audit_meta(row),
        )
