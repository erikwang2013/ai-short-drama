# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Unit tests for route params merge, schema validation and capability checks."""

from typing import Any

import pytest

from app.core.errors import AppError
from app.modules.v1.generation.route_resolver import (
    capabilities_ok,
    merge_params,
    validate_request_params,
)

VIDEO_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "size": {"type": "string", "enum": ["16:9", "9:16"]},
        "duration": {"type": "integer", "minimum": 1, "maximum": 30},
        "temperature": {"type": "number", "minimum": 0, "maximum": 2},
        "aspect": {"type": "string"},
        "ref_images": {"type": "array"},
        "n_ref_images": {"type": "integer"},
        "text": {"type": "string"},
    },
}


def test_merge_order_defaults_then_route_then_request() -> None:
    merged = merge_params(
        {"size": "16:9", "duration": 5, "temperature": 0.7},
        {"duration": 8, "temperature": 0.5},
        {"temperature": 0.1},
        VIDEO_SCHEMA,
    )
    assert merged == {"size": "16:9", "duration": 8, "temperature": 0.1}
    assert merge_params(
        {"size": "16:9"}, {"size": "9:16"}, {"size": "16:9"}, VIDEO_SCHEMA
    ) == {"size": "16:9"}
    assert merge_params(None, None, None, None) == {}


def test_unknown_request_param_is_rejected_with_422() -> None:
    with pytest.raises(AppError) as exc_info:
        merge_params({}, {}, {"size": "16:9", "provider": "evil"}, VIDEO_SCHEMA)
    assert exc_info.value.code == "INVALID_PARAMS"
    assert exc_info.value.status_code == 422
    assert "provider" in str(exc_info.value.details)


def test_schema_without_additional_properties_is_a_whitelist() -> None:
    schema = {"type": "object", "properties": {"size": {"type": "string"}}}
    assert merge_params({}, {}, {"size": "16:9"}, schema) == {"size": "16:9"}
    with pytest.raises(AppError) as exc_info:
        merge_params({}, {}, {"unknown": 1}, schema)
    assert exc_info.value.code == "INVALID_PARAMS"
    assert exc_info.value.status_code == 422


def test_absent_schema_allows_arbitrary_request_params() -> None:
    assert merge_params({"a": 1}, {"b": 2}, {"c": 3}, None) == {"a": 1, "b": 2, "c": 3}
    validate_request_params({"free": "form"}, None)


def test_empty_object_schema_allows_no_request_params() -> None:
    schema = {"type": "object"}
    assert merge_params({}, {}, {}, schema) == {}
    with pytest.raises(AppError) as exc_info:
        merge_params({}, {}, {"size": "16:9"}, schema)
    assert exc_info.value.code == "INVALID_PARAMS"
    assert exc_info.value.status_code == 422
    assert (exc_info.value.details or {}).get("source") is None
    for defaults, route_params in (({"k": 1}, {}), ({}, {"k": 1})):
        with pytest.raises(AppError) as candidate_exc:
            merge_params(defaults, route_params, {}, schema)
        assert candidate_exc.value.code == "INVALID_PARAMS"
        assert candidate_exc.value.status_code == 422
        assert candidate_exc.value.details == {
            "source": "candidate",
            "errors": candidate_exc.value.details["errors"],
        }


@pytest.mark.parametrize(
    "params",
    [
        {"size": "4:3"},
        {"size": 16},
        {"duration": 0},
        {"duration": 31},
        {"duration": "20"},
        {"temperature": 3},
        {"size": "16:9", "ref_images": "not-a-list"},
    ],
)
def test_params_schema_rejects_enum_type_and_range_violations(
    params: dict[str, object],
) -> None:
    with pytest.raises(AppError) as exc_info:
        merge_params({"size": "16:9"}, {}, params, VIDEO_SCHEMA)
    assert exc_info.value.code == "INVALID_PARAMS"
    assert exc_info.value.status_code == 422


def test_params_schema_accepts_valid_request_params() -> None:
    validate_request_params(
        {"size": "9:16", "duration": 30, "temperature": 2, "aspect": "9:16"},
        VIDEO_SCHEMA,
    )


@pytest.mark.parametrize(
    ("capabilities", "params", "expected"),
    [
        ({}, {}, None),
        ({"max_duration_s": 10}, {"duration": 10}, None),
        ({"max_duration_s": 10}, {"duration": 11}, "duration"),
        ({"max_duration_s": 10}, {"duration_s": 10.5}, "duration"),
        ({"aspects": ["16:9", "9:16"]}, {"aspect": "9:16"}, None),
        ({"aspects": ["16:9"]}, {"aspect": "1:1"}, "aspect"),
        ({"aspects": ["16:9"]}, {}, None),
        ({"max_ref_images": 2}, {"ref_images": ["a", "b"]}, None),
        ({"max_ref_images": 2}, {"ref_images": ["a", "b", "c"]}, "ref_images"),
        ({"max_ref_images": 2}, {"n_ref_images": 3}, "ref_images"),
        ({"max_chars": 5}, {"text": "12345"}, None),
        ({"max_chars": 5}, {"text": "123456"}, "max_chars"),
    ],
)
def test_capabilities_ok_returns_skip_reason_or_none(
    capabilities: dict[str, Any],
    params: dict[str, Any],
    expected: str | None,
) -> None:
    reason = capabilities_ok(capabilities, params)
    if expected is None:
        assert reason is None
    else:
        assert reason is not None
        assert expected in reason
