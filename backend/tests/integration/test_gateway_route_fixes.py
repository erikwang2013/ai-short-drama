# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Integration regression tests for gateway route resolution fixes."""

import uuid
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from route_test_support import (
    _admin,
    _create_model,
    _create_price,
    _create_provider,
    _create_route,
    _create_team,
    _preview,
    _resolve,
)

from app.core.errors import AppError


def test_unpriced_candidates_skipped_then_no_price_when_all_unpriced(
    route_client: TestClient,
) -> None:
    headers, _ = _admin(route_client)
    provider = _create_provider(route_client, headers)
    unpriced = _create_model(route_client, headers, provider["id"], model_key="unpriced-llm")
    priced = _create_model(route_client, headers, provider["id"], model_key="priced-llm")
    _create_price(
        route_client,
        headers,
        priced["id"],
        unit="image",
        unit_price="0.2",
        credit_rate="100",
    )
    tenant = _create_team(route_client, headers)
    purpose = f"priced_skip_{uuid.uuid4().hex[:8]}"
    _create_route(route_client, headers, unpriced["id"], kind="llm", purpose=purpose, priority=10)
    _create_route(route_client, headers, priced["id"], kind="llm", purpose=purpose, priority=20)

    candidates = _resolve(tenant, "llm", purpose, {"n": 3})
    assert [str(c.provider_model_id) for c in candidates] == [priced["id"]]
    assert candidates[0].unit == "image"
    entries = _preview(tenant, "llm", purpose, {"n": 3})
    assert [e["status"] for e in entries] == ["skipped", "candidate"]
    assert entries[0]["skip_reason"] == "no_price"
    assert entries[1]["unit"] == "image"
    assert Decimal(entries[1]["estimated_amount"]) == Decimal("0.600000")
    assert Decimal(entries[1]["estimated_credits"]) == Decimal("60.00")

    http_preview = route_client.get(
        "/api/v1/admin/model-routes/preview",
        params={"kind": "llm", "purpose": purpose, "tenant_id": tenant},
        headers=headers,
    )
    assert http_preview.status_code == 200, http_preview.text
    assert http_preview.json()[0]["skip_reason"] == "no_price"

    unpriced_only = f"unpriced_only_{uuid.uuid4().hex[:8]}"
    _create_route(
        route_client,
        headers,
        unpriced["id"],
        kind="llm",
        purpose=unpriced_only,
        priority=10,
    )
    one = _preview(tenant, "llm", unpriced_only, {})
    assert [(e["status"], e["skip_reason"]) for e in one] == [("skipped", "no_price")]
    with pytest.raises(AppError) as exc_info:
        _resolve(tenant, "llm", unpriced_only, {})
    assert exc_info.value.code == "NO_PRICE"
    assert exc_info.value.status_code == 409


def test_invalid_candidate_params_skipped_and_request_invalid_is_422(
    route_client: TestClient,
) -> None:
    headers, _ = _admin(route_client)
    provider = _create_provider(route_client, headers)
    schema: dict[str, Any] = {
        "type": "object",
        "properties": {"temperature": {"type": "number", "minimum": 0, "maximum": 2}},
    }
    bad_default = _create_model(
        route_client,
        headers,
        provider["id"],
        model_key="bad-default",
        defaults={"temperature": 5},
        params_schema=schema,
    )
    bad_route = _create_model(
        route_client,
        headers,
        provider["id"],
        model_key="bad-route",
        params_schema=schema,
    )
    good = _create_model(
        route_client,
        headers,
        provider["id"],
        model_key="good-default",
        defaults={"temperature": 0.5},
        params_schema=schema,
    )
    for model in (bad_default, bad_route, good):
        _create_price(route_client, headers, model["id"])
    tenant = _create_team(route_client, headers)
    purpose = f"merged_{uuid.uuid4().hex[:8]}"
    _create_route(
        route_client, headers, bad_default["id"], kind="llm", purpose=purpose, priority=10
    )
    _create_route(
        route_client,
        headers,
        bad_route["id"],
        kind="llm",
        purpose=purpose,
        priority=20,
        params={"temperature": 7},
    )
    _create_route(route_client, headers, good["id"], kind="llm", purpose=purpose, priority=30)

    candidates = _resolve(tenant, "llm", purpose, {})
    assert [str(c.provider_model_id) for c in candidates] == [good["id"]]
    entries = _preview(tenant, "llm", purpose, {})
    assert [e["status"] for e in entries] == ["skipped", "skipped", "candidate"]
    assert entries[0]["skip_reason"].startswith("invalid candidate params")
    assert entries[1]["skip_reason"].startswith("invalid candidate params")
    assert entries[0]["params"] == {"temperature": 5}
    assert entries[1]["params"] == {"temperature": 7}

    with pytest.raises(AppError) as request_invalid:
        _resolve(tenant, "llm", purpose, {"temperature": 99})
    assert request_invalid.value.code == "INVALID_PARAMS"
    assert request_invalid.value.status_code == 422
    invalid_entries = _preview(tenant, "llm", purpose, {"temperature": 99})
    assert [e["status"] for e in invalid_entries] == ["skipped", "skipped", "skipped"]
    assert all("invalid request params" in e["skip_reason"] for e in invalid_entries)

    config_only = f"bad_config_{uuid.uuid4().hex[:8]}"
    _create_route(
        route_client,
        headers,
        bad_default["id"],
        kind="llm",
        purpose=config_only,
        priority=10,
    )
    with pytest.raises(AppError) as no_route:
        _resolve(tenant, "llm", config_only, {})
    assert no_route.value.code == "NO_ROUTE"
    assert no_route.value.status_code == 409


def test_structured_output_capability_filters_candidates(
    route_client: TestClient,
) -> None:
    headers, _ = _admin(route_client)
    provider = _create_provider(route_client, headers)
    missing = _create_model(
        route_client,
        headers,
        provider["id"],
        model_key="structured-missing",
        capabilities={"max_chars": 100},
    )
    disabled = _create_model(
        route_client,
        headers,
        provider["id"],
        model_key="structured-false",
        capabilities={"structured_output": False},
    )
    supported = _create_model(
        route_client,
        headers,
        provider["id"],
        model_key="structured-true",
        capabilities={"structured_output": True},
    )
    for model in (missing, disabled, supported):
        _create_price(route_client, headers, model["id"])
    tenant = _create_team(route_client, headers)
    purpose = "storyboard"
    _create_route(route_client, headers, missing["id"], kind="llm", purpose=purpose, priority=10)
    _create_route(route_client, headers, disabled["id"], kind="llm", purpose=purpose, priority=20)
    _create_route(route_client, headers, supported["id"], kind="llm", purpose=purpose, priority=30)
    candidates = _resolve(tenant, "llm", purpose, {})
    assert [str(c.provider_model_id) for c in candidates] == [supported["id"]]
    entries = _preview(tenant, "llm", purpose, {})
    assert [e["status"] for e in entries] == ["skipped", "skipped", "candidate"]
    assert "structured_output" in entries[0]["skip_reason"]
    assert "structured_output" in entries[1]["skip_reason"]

    plain = _create_model(
        route_client, headers, provider["id"], model_key="plain-llm", capabilities={}
    )
    _create_price(route_client, headers, plain["id"])
    plain_purpose = f"plain_{uuid.uuid4().hex[:8]}"
    _create_route(
        route_client, headers, plain["id"], kind="llm", purpose=plain_purpose, priority=10
    )
    explicit = _preview(tenant, "llm", plain_purpose, {"structured_output": True})
    assert explicit[0]["status"] == "skipped"
    assert "structured_output" in explicit[0]["skip_reason"]
    with pytest.raises(AppError) as exc_info:
        _resolve(tenant, "llm", plain_purpose, {"structured_output": True})
    assert exc_info.value.code == "NO_ROUTE"
    assert exc_info.value.status_code == 409


def test_preview_purpose_normalized_and_malformed_rejected(
    route_client: TestClient,
) -> None:
    headers, _ = _admin(route_client)
    provider = _create_provider(route_client, headers)
    model = _create_model(route_client, headers, provider["id"], model_key="norm-llm")
    _create_price(route_client, headers, model["id"])
    tenant = _create_team(route_client, headers)
    purpose = f"purpose_norm_{uuid.uuid4().hex[:8]}"
    _create_route(route_client, headers, model["id"], kind="llm", purpose=purpose, priority=10)

    entries = _preview(tenant, "llm", f"  {purpose}  ")
    assert [e["status"] for e in entries] == ["candidate"]
    resolved = _resolve(tenant, "llm", f"\t{purpose}\n", {})
    assert [str(c.provider_model_id) for c in resolved] == [model["id"]]

    http_preview = route_client.get(
        "/api/v1/admin/model-routes/preview",
        params={"kind": "llm", "purpose": f"  {purpose}  ", "tenant_id": tenant},
        headers=headers,
    )
    assert http_preview.status_code == 200, http_preview.text
    assert http_preview.json()[0]["status"] == "candidate"

    for bad_purpose in ("   ", ""):
        bad = route_client.get(
            "/api/v1/admin/model-routes/preview",
            params={"kind": "llm", "purpose": bad_purpose, "tenant_id": tenant},
            headers=headers,
        )
        assert bad.status_code == 422, bad.text
    too_long = route_client.get(
        "/api/v1/admin/model-routes/preview",
        params={"kind": "llm", "purpose": "x" * 101, "tenant_id": tenant},
        headers=headers,
    )
    assert too_long.status_code == 422

    with pytest.raises(AppError) as blank_preview:
        _preview(tenant, "llm", "   ")
    assert blank_preview.value.code == "VALIDATION_ERROR"
    assert blank_preview.value.status_code == 422
    with pytest.raises(AppError) as blank_resolve:
        _resolve(tenant, "llm", "   ", {})
    assert blank_resolve.value.code == "VALIDATION_ERROR"
