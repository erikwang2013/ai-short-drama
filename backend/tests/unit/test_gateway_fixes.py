# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Unit regression tests for gateway pricing, capabilities, allowlist and adapters."""

from decimal import Decimal

import pytest

from app.core.errors import AppError
from app.modules.v1.generation.params_merge import capabilities_ok
from app.modules.v1.generation.pricing import (
    estimate_amount,
    estimate_credits,
    estimate_units,
)
from app.modules.v1.generation.route_resolver import normalize_purpose
from app.providers import registry
from app.providers.base import ProviderError, ProviderRuntime
from app.providers.http import host_allowlisted


def _runtime(adapter: str, config: dict[str, object] | None = None) -> ProviderRuntime:
    return ProviderRuntime(
        provider_code="test",
        adapter=adapter,
        base_url="https://api.example.com",
        config=dict(config or {}),
        model_key="m",
        secret="s",
        http=None,  # type: ignore[arg-type]
    )


@pytest.mark.parametrize(
    ("unit", "params", "expected"),
    [
        ("request", {"n": 5, "tokens": 500}, Decimal("1")),
        ("image", {"n": 3}, Decimal("3")),
        ("image", {"count": 2}, Decimal("2")),
        ("image", {"num_images": 4}, Decimal("4")),
        ("image", {"image_count": 5}, Decimal("5")),
        ("image", {"n": 0}, Decimal("1")),
        ("image", {"n": True}, Decimal("1")),
        ("image", {}, Decimal("1")),
        ("second", {"duration_s": 4.5}, Decimal("4.5")),
        ("second", {"duration": 6}, Decimal("6")),
        ("second", {"duration_sec": 2}, Decimal("2")),
        ("second", {"duration_s": -3}, Decimal("1")),
        ("1k_tokens", {"tokens": 2500}, Decimal("2.5")),
        ("1k_tokens", {"max_tokens": 500}, Decimal("0.5")),
        ("1k_tokens", {"max_output_tokens": 1500}, Decimal("1.5")),
        ("1k_tokens", {}, Decimal("1")),
        ("1k_tokens", {"tokens": "2500"}, Decimal("1")),
        ("unknown", {"n": 10}, Decimal("1")),
    ],
)
def test_estimate_units_applies_price_unit(
    unit: str, params: dict[str, object], expected: Decimal
) -> None:
    assert estimate_units(unit, params) == expected


def test_estimate_rounding_uses_six_dp_amount_and_two_dp_half_up_credits() -> None:
    assert estimate_amount("0.2", "image", {"n": 3}) == Decimal("0.600000")
    assert estimate_amount("0.0000005", "request", {}) == Decimal("0.000001")
    assert estimate_credits("0.2", "100", "image", {"n": 3}) == Decimal("60.00")
    assert estimate_credits("0.005", "1", "request", {}) == Decimal("0.01")
    assert estimate_credits("0.004", "1", "request", {}) == Decimal("0.00")
    assert estimate_credits("0.1", "3.333", "request", {}) == Decimal("0.33")


@pytest.mark.parametrize(
    ("url", "allowlist", "expected"),
    [
        ("https://api.example.com/v1", "", True),
        ("https://api.example.com/v1", "api.example.com", True),
        ("https://api.example.com./v1", " API.Example.COM. ", True),
        ("https://sub.api.example.com/v1", "api.example.com", False),
        ("https://api.example.com/v1", ".example.com", True),
        ("https://example.com/v1", ".example.com", True),
        ("https://notexample.com/v1", ".example.com", False),
        ("https://api.example.com/v1", "other.test, .example.com", True),
        ("https://api.example.com/v1", "other.test", False),
        ("https://api.example.com/v1", " , ", True),
        ("https://[::1]/v1", "[::1]", True),
        ("https://api.example.com/v1", "[::1]", False),
        ("https:///no-host", "example.com", False),
        ("http://[::1", "example.com", False),
    ],
)
def test_host_allowlisted(url: str, allowlist: str, expected: bool) -> None:
    assert host_allowlisted(url, allowlist) is expected


def test_structured_output_capability_rules() -> None:
    assert capabilities_ok({"structured_output": True}, {"structured_output": True}) is None
    assert capabilities_ok({}, {"structured_output": True}) == "structured_output not supported"
    assert capabilities_ok({}, {"structured_output": False}) is None
    assert capabilities_ok({"structured_output": True}, {}, require_structured_output=True) is None
    assert (
        capabilities_ok({"structured_output": False}, {}, require_structured_output=True)
        == "structured_output not supported"
    )
    assert (
        capabilities_ok({"max_chars": 10}, {}, require_structured_output=True)
        == "structured_output not supported"
    )
    assert capabilities_ok({}, {}, require_structured_output=True) is None


def test_normalize_purpose_trims_and_rejects_malformed() -> None:
    assert normalize_purpose("  script_structure  ") == "script_structure"
    for bad in ("", "   ", "x" * 101):
        with pytest.raises(AppError) as exc_info:
            normalize_purpose(bad)
        assert exc_info.value.code == "VALIDATION_ERROR"
        assert exc_info.value.status_code == 422


def test_adapter_is_mock_uses_class_metadata() -> None:
    assert registry.adapter_is_mock("llm_mock") is True
    assert registry.adapter_is_mock("image_default") is True
    assert registry.adapter_is_mock("openai_compatible") is False
    assert registry.adapter_is_mock("anthropic") is False
    assert registry.adapter_is_mock("gemini") is False
    assert registry.adapter_is_mock("missing_adapter") is False


def test_build_adapter_classifies_malformed_constructor_failure() -> None:
    class BrokenAdapter:
        is_mock = False

        def __init__(self, runtime: ProviderRuntime) -> None:
            raise RuntimeError(f"bad config secret={runtime.secret}")

    original = registry.ADAPTERS.get("broken")
    registry.ADAPTERS["broken"] = BrokenAdapter  # type: ignore[assignment]
    try:
        with pytest.raises(ProviderError) as exc_info:
            registry.build_adapter(_runtime("broken"))
        assert exc_info.value.code == "invalid"
        assert exc_info.value.retryable is False
        assert "RuntimeError" in exc_info.value.message
        assert "super-secret" not in exc_info.value.message
    finally:
        registry.ADAPTERS.pop("broken", None)
        if original is not None:
            registry.ADAPTERS["broken"] = original


@pytest.mark.parametrize("exc_type", [TimeoutError, ConnectionError])
def test_build_adapter_classifies_transient_failure(exc_type: type[Exception]) -> None:
    class FlakyAdapter:
        is_mock = False

        def __init__(self, runtime: ProviderRuntime) -> None:
            raise exc_type("temporary outage")

    original = registry.ADAPTERS.get("flaky")
    registry.ADAPTERS["flaky"] = FlakyAdapter  # type: ignore[assignment]
    try:
        with pytest.raises(ProviderError) as exc_info:
            registry.build_adapter(_runtime("flaky"))
        assert exc_info.value.code == "transient"
        assert exc_info.value.retryable is True
    finally:
        registry.ADAPTERS.pop("flaky", None)
        if original is not None:
            registry.ADAPTERS["flaky"] = original


def test_build_adapter_preserves_provider_error_and_rejects_unknown_adapter() -> None:
    class TypedFailure:
        is_mock = False

        def __init__(self, runtime: ProviderRuntime) -> None:
            raise ProviderError("content", "bad prompt", retryable=False)

    original = registry.ADAPTERS.get("typed")
    registry.ADAPTERS["typed"] = TypedFailure  # type: ignore[assignment]
    try:
        with pytest.raises(ProviderError) as exc_info:
            registry.build_adapter(_runtime("typed"))
        assert exc_info.value.code == "content"
        assert exc_info.value.message == "bad prompt"
    finally:
        registry.ADAPTERS.pop("typed", None)
        if original is not None:
            registry.ADAPTERS["typed"] = original

    with pytest.raises(ProviderError) as missing:
        registry.build_adapter(_runtime("missing_adapter"))
    assert missing.value.code == "invalid"
    assert missing.value.retryable is False
