# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Unit tests for actual-cost settlement from provider usage."""

from decimal import Decimal

from app.modules.v1.generation.pricing import settled_amount


def test_reported_cost_wins() -> None:
    assert settled_amount(
        "1.5", "request", reported_cost=Decimal("2.00")
    ) == Decimal("2.000000")


def test_openai_total_tokens_are_billed_per_1k() -> None:
    amount = settled_amount(
        "0.01",
        "1k_tokens",
        raw={"usage": {"prompt_tokens": 1000, "completion_tokens": 500, "total_tokens": 1500}},
    )
    assert amount == Decimal("0.015000")


def test_anthropic_usage_split_tokens_are_summed() -> None:
    amount = settled_amount(
        "0.02",
        "1k_tokens",
        raw={},
        meta={"usage": {"input_tokens": 500, "output_tokens": 500}},
    )
    assert amount == Decimal("0.020000")


def test_gemini_usage_metadata_is_understood() -> None:
    amount = settled_amount(
        "0.03",
        "1k_tokens",
        raw={"usageMetadata": {"promptTokenCount": 600, "candidatesTokenCount": 400}},
    )
    assert amount == Decimal("0.030000")


def test_second_unit_uses_explicit_duration_or_raw_duration() -> None:
    assert settled_amount("0.5", "second", duration_s=12) == Decimal("6.000000")
    assert settled_amount(
        "0.5", "second", raw={"duration": 4}
    ) == Decimal("2.000000")


def test_missing_usage_falls_back_to_estimate() -> None:
    assert settled_amount(
        "1.5", "request", params={}
    ) == Decimal("1.500000")
    assert settled_amount(
        "0.01", "1k_tokens", params={"max_tokens": 2000}
    ) == Decimal("0.020000")
