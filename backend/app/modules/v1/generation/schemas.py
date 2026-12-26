# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Pydantic request/response schemas for provider, model and price admin CRUD."""

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Annotated, Any, Literal

import jsonschema
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.providers.base import ProviderError
from app.providers.http import validate_public_url

ModelKind = Literal["llm", "keyframe", "video", "tts", "moderation", "asr"]

Code = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Unit = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)]
Currency = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=8)]


def _validate_base_url(value: str | None) -> str | None:
    if value is None:
        return None
    url = value.strip()
    if not url:
        return None
    try:
        validate_public_url(url)
    except ProviderError as exc:
        raise ValueError(exc.message) from exc
    return url


def _validate_params_schema(value: dict[str, Any] | None) -> dict[str, Any] | None:
    if value is None:
        return None
    try:
        jsonschema.validators.validator_for(value).check_schema(value)
    except jsonschema.exceptions.SchemaError as exc:
        raise ValueError(f"Invalid JSON Schema: {exc.message}") from exc
    return value


def _normalize_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


class _Request(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _PatchRequest(_Request):
    @model_validator(mode="after")
    def _require_fields(self) -> "_PatchRequest":
        if not self.model_fields_set:
            raise ValueError("at least one field is required")
        return self

    def _reject_null(self, *fields: str) -> None:
        for field in fields:
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} must not be null")


class ProviderCreate(_Request):
    code: Code
    name: Name
    adapter: Code
    base_url: str | None = None
    credential_ref: str | None = Field(default=None, max_length=200)
    config: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = True

    @field_validator("base_url")
    @classmethod
    def _check_base_url(cls, value: str | None) -> str | None:
        return _validate_base_url(value)

    @field_validator("credential_ref")
    @classmethod
    def _empty_credential_ref(cls, value: str | None) -> str | None:
        return value if value else None


class ProviderUpdate(_PatchRequest):
    code: Code | None = None
    name: Name | None = None
    adapter: Code | None = None
    base_url: str | None = None
    credential_ref: str | None = Field(default=None, max_length=200)
    config: dict[str, Any] | None = None
    enabled: bool | None = None

    @field_validator("base_url")
    @classmethod
    def _check_base_url(cls, value: str | None) -> str | None:
        return _validate_base_url(value)

    @field_validator("credential_ref")
    @classmethod
    def _empty_credential_ref(cls, value: str | None) -> str | None:
        return value if value else None

    @model_validator(mode="after")
    def _check_nullable(self) -> "ProviderUpdate":
        self._reject_null("code", "name", "adapter", "config", "enabled")
        return self


class ProviderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    name: str
    adapter: str
    base_url: str | None
    credential_ref: str | None
    config: dict[str, Any]
    enabled: bool
    created_at: datetime
    updated_at: datetime


class ProviderPresetModel(BaseModel):
    model_key: str
    display_name: str
    kind: ModelKind


class ProviderPresetOut(BaseModel):
    code: str
    name: str
    name_zh: str | None = None
    adapter: str
    base_url: str
    credential_ref: str
    default_models: list[ProviderPresetModel]
    docs_url: str
    notes: str


class ProviderModelCreate(_Request):
    model_key: Name
    display_name: Name
    kind: ModelKind
    capabilities: dict[str, Any] = Field(default_factory=dict)
    defaults: dict[str, Any] = Field(default_factory=dict)
    params_schema: dict[str, Any] | None = None
    enabled: bool = True

    @field_validator("params_schema")
    @classmethod
    def _check_params_schema(
        cls, value: dict[str, Any] | None
    ) -> dict[str, Any] | None:
        return _validate_params_schema(value)


class ProviderModelUpdate(_PatchRequest):
    model_key: Name | None = None
    display_name: Name | None = None
    kind: ModelKind | None = None
    capabilities: dict[str, Any] | None = None
    defaults: dict[str, Any] | None = None
    params_schema: dict[str, Any] | None = None
    enabled: bool | None = None

    @field_validator("params_schema")
    @classmethod
    def _check_params_schema(
        cls, value: dict[str, Any] | None
    ) -> dict[str, Any] | None:
        return _validate_params_schema(value)

    @model_validator(mode="after")
    def _check_nullable(self) -> "ProviderModelUpdate":
        self._reject_null(
            "model_key", "display_name", "kind", "capabilities", "defaults", "enabled"
        )
        return self


class ProviderModelOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    provider_id: uuid.UUID
    model_key: str
    display_name: str
    kind: str
    capabilities: dict[str, Any]
    defaults: dict[str, Any]
    params_schema: dict[str, Any] | None
    enabled: bool
    created_at: datetime
    updated_at: datetime


class ModelPriceCreate(_Request):
    provider_model_id: uuid.UUID
    unit: Unit
    unit_price: Decimal = Field(ge=0, max_digits=18, decimal_places=6, allow_inf_nan=False)
    credit_rate: Decimal = Field(ge=0, max_digits=18, decimal_places=6, allow_inf_nan=False)
    currency: Currency = "CNY"
    effective_from: datetime | None = None

    @field_validator("effective_from")
    @classmethod
    def _utc_effective_from(cls, value: datetime | None) -> datetime | None:
        return _normalize_utc(value)


class ModelPriceUpdate(_PatchRequest):
    unit: Unit | None = None
    unit_price: Decimal | None = Field(
        default=None, ge=0, max_digits=18, decimal_places=6, allow_inf_nan=False
    )
    credit_rate: Decimal | None = Field(
        default=None, ge=0, max_digits=18, decimal_places=6, allow_inf_nan=False
    )
    currency: Currency | None = None
    effective_from: datetime | None = None

    @field_validator("effective_from")
    @classmethod
    def _utc_effective_from(cls, value: datetime | None) -> datetime | None:
        return _normalize_utc(value)

    @model_validator(mode="after")
    def _check_nullable(self) -> "ModelPriceUpdate":
        self._reject_null("unit", "unit_price", "credit_rate", "currency", "effective_from")
        return self


class ModelPriceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    provider_model_id: uuid.UUID
    unit: str
    unit_price: Decimal
    credit_rate: Decimal
    currency: str
    effective_from: datetime
    created_at: datetime


class ModelCatalogItem(BaseModel):
    provider_code: str
    provider_name: str
    model_key: str
    display_name: str
    kind: str
    capabilities: dict[str, Any]
    defaults: dict[str, Any]
    unit_price: Decimal
    credit_rate: Decimal
    currency: str
    price_effective_from: datetime


Secret = Annotated[str, StringConstraints(min_length=1, max_length=8192)]


class CredentialCreate(_Request):
    provider_id: uuid.UUID
    name: Name
    secret: Secret
    extra: dict[str, Any] = Field(default_factory=dict)

    @field_validator("secret")
    @classmethod
    def _non_blank_secret(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("secret must not be blank")
        return value


class CredentialMasked(BaseModel):
    id: uuid.UUID
    name: str
    status: str
    provider_id: uuid.UUID
    last4: str


Purpose = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Priority = Annotated[int, Field(ge=-2147483648, le=2147483647)]


class ModelRouteCreate(_Request):
    tenant_id: uuid.UUID | None = None
    kind: ModelKind
    purpose: Purpose
    provider_model_id: uuid.UUID
    params: dict[str, Any] = Field(default_factory=dict)
    priority: Priority = 100
    enabled: bool = True


class ModelRouteUpdate(_PatchRequest):
    tenant_id: uuid.UUID | None = None
    kind: ModelKind | None = None
    purpose: Purpose | None = None
    provider_model_id: uuid.UUID | None = None
    params: dict[str, Any] | None = None
    priority: Priority | None = None
    enabled: bool | None = None

    @model_validator(mode="after")
    def _check_nullable(self) -> "ModelRouteUpdate":
        self._reject_null(
            "kind", "purpose", "provider_model_id", "params", "priority", "enabled"
        )
        return self


class ModelRouteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID | None
    kind: str
    purpose: str
    provider_model_id: uuid.UUID
    params: dict[str, Any]
    priority: int
    enabled: bool
    created_at: datetime


class TenantRouteItem(_Request):
    provider_model_id: uuid.UUID
    params: dict[str, Any] = Field(default_factory=dict)
    priority: Priority = 100
    enabled: bool = True


class ModelRouteChainPut(_Request):
    kind: ModelKind
    purpose: Purpose
    routes: list[TenantRouteItem]
