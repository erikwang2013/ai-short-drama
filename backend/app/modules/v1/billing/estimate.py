# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Pure unit-aware credit estimation helpers for billing."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from app.core.errors import AppError

__all__ = ["estimate_credits", "estimate_units"]

_CENT = Decimal("0.01")
_MICRO = Decimal("0.000001")


# --------------------------------------------------------------------------
# Unit-aware price estimate (pure helpers)
# --------------------------------------------------------------------------


def _positive_number(value: Any, default: Decimal) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        return default
    number = Decimal(str(value))
    return number if number > 0 else default


def estimate_units(
    unit: str,
    params: dict[str, Any] | None = None,
    *,
    quantity: Decimal | int | str | None = None,
) -> Decimal:
    """Billable units for a model_price.unit; an explicit quantity wins."""
    if quantity is not None:
        value = Decimal(str(quantity))
        if value < 0:
            raise AppError("VALIDATION_ERROR", "quantity must not be negative", 422)
        return value
    values = params or {}
    if unit == "request":
        return Decimal(1)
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
    # shortcut: unknown units bill as one request unit; upgrade when units become an enum.
    return Decimal(1)


def estimate_credits(
    unit_price: Decimal | int | str,
    credit_rate: Decimal | int | str,
    unit: str,
    *,
    quantity: Decimal | int | str | None = None,
    params: dict[str, Any] | None = None,
) -> Decimal:
    """Estimated billed credits (2dp, ROUND_HALF_UP) matching settlement rounding."""
    price = Decimal(str(unit_price))
    rate = Decimal(str(credit_rate))
    if price < 0 or rate < 0:
        raise AppError("VALIDATION_ERROR", "unit_price and credit_rate must not be negative", 422)
    units = estimate_units(unit, params, quantity=quantity)
    amount = (price * units).quantize(_MICRO, rounding=ROUND_HALF_UP)
    return (amount * rate).quantize(_CENT, rounding=ROUND_HALF_UP)


