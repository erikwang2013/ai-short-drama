# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Pure params schema validation, merge and capability checks for model routes."""

from __future__ import annotations

from typing import Any

import jsonschema

from app.core.errors import AppError


def _effective_schema(schema: dict[str, Any]) -> dict[str, Any]:
    effective = dict(schema)
    effective.setdefault("properties", {})
    effective.setdefault("additionalProperties", False)
    try:
        jsonschema.validators.validator_for(effective).check_schema(effective)
    except jsonschema.exceptions.SchemaError as exc:
        raise AppError("INVALID_PARAMS", "Invalid params schema", 422) from exc
    return effective


def _validate_instance(
    instance: dict[str, Any],
    effective: dict[str, Any],
    *,
    message: str,
    details: dict[str, Any] | None = None,
) -> None:
    try:
        jsonschema.validate(instance=instance, schema=effective)
    except jsonschema.exceptions.ValidationError as exc:
        error = {
            "path": [str(part) for part in exc.absolute_path],
            "message": exc.message,
        }
        payload = dict(details or {})
        payload["errors"] = [error]
        raise AppError(
            "INVALID_PARAMS", message, 422, details=payload
        ) from exc


def validate_request_params(
    params: dict[str, Any] | None, schema: dict[str, Any] | None
) -> None:
    """Validate request params against a provider-model JSON Schema.

    ``None`` schema disables validation. A dict schema is treated as an object
    whitelist: ``additionalProperties: false`` and empty ``properties`` are
    injected when absent so unknown request params are rejected.
    """
    if schema is None:
        return
    if not isinstance(schema, dict):
        raise AppError("INVALID_PARAMS", "Invalid params schema", 422)
    effective = _effective_schema(schema)
    _validate_instance(params or {}, effective, message="Invalid request params")


def merge_params(
    defaults: dict[str, Any] | None,
    route_params: dict[str, Any] | None,
    request_params: dict[str, Any] | None,
    schema: dict[str, Any] | None,
) -> dict[str, Any]:
    """Validate request params, merge defaults <- route <- request, then validate merged.

    Request errors keep the request-level INVALID_PARAMS details. Invalid
    defaults or route params raise INVALID_PARAMS with ``source: candidate`` so
    route resolution can skip the misconfigured candidate instead of blaming
    the caller.
    """
    validate_request_params(request_params, schema)
    merged: dict[str, Any] = {}
    for layer in (defaults, route_params, request_params):
        if layer:
            merged.update(layer)
    if isinstance(schema, dict):
        _validate_instance(
            merged,
            _effective_schema(schema),
            message="Invalid candidate params",
            details={"source": "candidate"},
        )
    return merged


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def capabilities_ok(
    capabilities: dict[str, Any],
    params: dict[str, Any],
    *,
    require_structured_output: bool = False,
) -> str | None:
    """Return a skip reason when requested params exceed model capabilities.

    A request requires structured output either explicitly via
    ``params["structured_output"] is True`` or implicitly for JSON-task
    purposes. Explicit requests require the capability to be true; implicit
    purpose checks only reject models that declare capabilities without it
    (empty capabilities means undeclared/legacy and stays permissive).
    """
    explicit_structured = params.get("structured_output") is True
    if explicit_structured or (require_structured_output and capabilities):
        if capabilities.get("structured_output") is not True:
            return "structured_output not supported"
    max_duration = _number(capabilities.get("max_duration_s"))
    if max_duration is not None:
        raw = params.get("duration_s")
        if raw is None:
            raw = params.get("duration")
        duration = _number(raw)
        if duration is not None and duration > max_duration:
            return f"duration {raw} exceeds max_duration_s {capabilities['max_duration_s']}"

    aspects = capabilities.get("aspects")
    aspect = params.get("aspect")
    if isinstance(aspects, list) and aspect is not None and aspect not in aspects:
        return f"aspect {aspect!r} not in allowed aspects {aspects}"

    max_refs = _number(capabilities.get("max_ref_images"))
    if max_refs is not None:
        refs = params.get("ref_images")
        count: int | None
        if isinstance(refs, list):
            count = len(refs)
        else:
            n_refs = _number(params.get("n_ref_images"))
            count = int(n_refs) if n_refs is not None else None
        if count is not None and count > max_refs:
            return f"ref_images {count} exceeds max_ref_images {capabilities['max_ref_images']}"

    max_chars = _number(capabilities.get("max_chars"))
    text = params.get("text")
    if max_chars is not None and isinstance(text, str) and len(text) > max_chars:
        return f"text length {len(text)} exceeds max_chars {capabilities['max_chars']}"
    return None
