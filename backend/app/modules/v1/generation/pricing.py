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
