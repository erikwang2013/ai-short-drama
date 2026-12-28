# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Pure unit-aware price estimation helpers shared by resolution and text calls."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Any

_CENT = Decimal("0.01")
_MICRO = Decimal("0.000001")


def _positive_number(value: Any, default: Decimal) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return default
    number = Decimal(str(value))
    return number if number > 0 else default


def estimate_units(unit: str, params: dict[str, Any] | None) -> Decimal:
    """Return billable units for a price unit using merged request params."""
    values = params or {}
    if unit == "image":
        for key in ("n", "count", "num_images", "image_count"):
            if key in values:
                return _positive_number(values[key], Decimal(1))
        return Decimal(1)
    if unit == "second":
        for key in ("duration_s", "duration", "duration_sec"):
            if key in values:
                return _positive_number(values[key], Decimal(1))
        return Decimal(1)
    if unit == "1k_tokens":
        for key in (
            "tokens",
            "max_tokens",
            "max_output_tokens",
            "max_completion_tokens",
            "maxTokens",
            "maxOutputTokens",
        ):
            if key in values:
                return _positive_number(values[key], Decimal(1000)) / Decimal(1000)
        return Decimal(1)
    # shortcut: unknown/request units estimate as one request unit; upgrade when unit is an enum.
    return Decimal(1)


def estimate_amount(
    unit_price: Decimal | int | str,
    unit: str,
    params: dict[str, Any] | None = None,
) -> Decimal:
    """Estimated provider amount (6dp) for one candidate."""
    amount = Decimal(str(unit_price)) * estimate_units(unit, params)
    return amount.quantize(_MICRO, rounding=ROUND_HALF_UP)


def estimate_credits(
    unit_price: Decimal | int | str,
    credit_rate: Decimal | int | str,
    unit: str,
    params: dict[str, Any] | None = None,
) -> Decimal:
    """Estimated billed credits (2dp) matching actual settlement rounding."""
    amount = estimate_amount(unit_price, unit, params)
    credits = amount * Decimal(str(credit_rate))
    return credits.quantize(_CENT, rounding=ROUND_HALF_UP)


def _decimal_value(value: Any) -> Decimal | None:
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        return None
    number = Decimal(str(value))
    return number if number >= 0 else None


def _usage_total_tokens(*sources: Any) -> Decimal | None:
    for source in sources:
        if not isinstance(source, dict):
            continue
        for key in ("usage", "usageMetadata", "usage_metadata", "tokens"):
            usage = source.get(key)
            if isinstance(usage, dict):
                for total_key in ("total_tokens", "totalTokens", "totalTokenCount"):
                    total = _decimal_value(usage.get(total_key))
                    if total is not None:
                        return total
                for keys in (
                    ("prompt_tokens", "completion_tokens"),
                    ("input_tokens", "output_tokens"),
                    ("promptTokenCount", "candidatesTokenCount"),
                ):
                    parts = [_decimal_value(usage.get(name)) for name in keys]
                    if all(part is not None for part in parts):
                        return sum((part for part in parts if part is not None), Decimal(0))
            total = _decimal_value(source.get("usage_total_tokens"))
            if total is not None:
                return total
    return None


def _usage_duration_s(
    *sources: Any, explicit: float | int | Decimal | None = None
) -> Decimal | None:
    duration = _decimal_value(explicit)
    if duration is not None and duration > 0:
        return duration
    for source in sources:
        if not isinstance(source, dict):
            continue
        for key in ("duration_s", "duration", "duration_sec", "audio_duration_s"):
            value = _decimal_value(source.get(key))
            if value is not None and value > 0:
                return value
    return None


def settled_amount(
    unit_price: Decimal | int | str,
    unit: str,
    *,
    params: dict[str, Any] | None = None,
    raw: Any = None,
    meta: Any = None,
    duration_s: float | int | Decimal | None = None,
    reported_cost: Decimal | int | str = Decimal("0"),
) -> Decimal:
    """Actual provider cost from reported cost or provider usage, falling back to estimate.

    Mock/placeholder adapters historically report 0 without usage; callers decide whether to
    use this helper for those. Real adapters expose usage in raw/meta and are billed by the
    actual units; anything missing falls back to the original estimate so cost is never 0
    merely because an adapter omitted usage.
    """
    reported = Decimal(str(reported_cost or 0))
    if reported > 0:
        return reported.quantize(_MICRO, rounding=ROUND_HALF_UP)
    if unit == "1k_tokens":
        tokens = _usage_total_tokens(raw, meta)
        if tokens is not None:
            return (
                Decimal(str(unit_price)) * (tokens / Decimal(1000))
            ).quantize(_MICRO, rounding=ROUND_HALF_UP)
    elif unit == "second":
        duration = _usage_duration_s(raw, meta, explicit=duration_s)
        if duration is not None:
            return (Decimal(str(unit_price)) * duration).quantize(
                _MICRO, rounding=ROUND_HALF_UP
            )
    return estimate_amount(unit_price, unit, params)
