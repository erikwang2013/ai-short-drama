# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Unit tests for billing estimate helpers (unit awareness and 2dp rounding)."""

import os
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest

from app.core.config import get_settings
from app.core.errors import AppError

ENV = {
    "APP_ENV": "test",
    "DATABASE_URL": os.environ.get(
        "TEST_DATABASE_URL", "postgresql+psycopg://app:app@127.0.0.1:6432/postgres"
    ),
    "REDIS_URL": "redis://127.0.0.1:6379/15",
    "RABBITMQ_URL": "amqp://guest:guest@127.0.0.1:5672//",
    "S3_ENDPOINT": "http://127.0.0.1:9000",
    "S3_ACCESS_KEY": "test",
    "S3_SECRET_KEY": "test",
    "S3_BUCKET": "media",
    "MEDIA_SIGN_SECRET": "test-sign-secret",
    "JWT_SECRET": "test-jwt-secret-0123456789abcdef0123456789abcdef",
}


@pytest.fixture(autouse=True)
def _billing_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    for key, value in ENV.items():
        monkeypatch.setenv(key, value)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _service() -> Any:
    from app.modules.v1.billing import service

    return service


def test_request_unit() -> None:
    service = _service()
    assert service.estimate_units("request", {"n": 9}) == Decimal(1)
    assert service.estimate_credits("1.5", "10", "request") == Decimal("15.00")
    assert service.estimate_credits("0.333333", "10", "request") == Decimal("3.33")


def test_image_unit_count_keys_and_default() -> None:
    service = _service()
    assert service.estimate_units("image") == Decimal(1)
    assert service.estimate_units("image", {}) == Decimal(1)
    assert service.estimate_units("image", {"n": 3}) == Decimal(3)
    assert service.estimate_units("image", {"count": 2}) == Decimal(2)
    assert service.estimate_units("image", {"num_images": 4}) == Decimal("4")
    assert service.estimate_units("image", {"image_count": 2}) == Decimal(2)
    assert service.estimate_units("image", {"n": 0, "count": 2}) == Decimal(1)
    assert service.estimate_units("image", {"num_images": -2}) == Decimal(1)
    assert service.estimate_units("image", {"n": True}) == Decimal(1)
    assert service.estimate_units("image", {"n": "3"}) == Decimal(1)
    assert service.estimate_credits("0.5", "10", "image", params={"n": 3}) == Decimal("15.00")


def test_second_unit_duration_keys_and_half_up_rounding() -> None:
    service = _service()
    assert service.estimate_units("second") == Decimal(1)
    assert service.estimate_units("second", {"duration_s": 2.5}) == Decimal("2.5")
    assert service.estimate_units("second", {"duration_s": "2.5"}) == Decimal(1)
    assert service.estimate_units("second", {"duration": 4}) == Decimal(4)
    assert service.estimate_units("second", {"duration_sec": 3}) == Decimal(3)
    assert service.estimate_units("second", {"duration": -1}) == Decimal(1)
    assert service.estimate_credits("0.05", "10", "second", params={"duration_s": 5}) == Decimal(
        "2.50"
    )
    # 0.333333 * 3 = 0.999999 -> * 10 = 9.99999 -> 2dp HALF_UP -> 10.00
    assert service.estimate_credits("0.333333", "10", "second", params={"duration": 3}) == Decimal(
        "10.00"
    )
    # exact tie at the 3rd decimal rounds up: 0.0005 * 10 = 0.005 -> 0.01
    assert service.estimate_credits("0.0005", "10", "request") == Decimal("0.01")
    assert service.estimate_credits("0.0004", "10", "request") == Decimal("0.00")


def test_1k_tokens_unit_and_rounding() -> None:
    service = _service()
    assert service.estimate_units("1k_tokens") == Decimal(1)
    assert service.estimate_units("1k_tokens", {"tokens": 1500}) == Decimal("1.5")
    assert service.estimate_units("1k_tokens", {"max_tokens": 2500}) == Decimal("2.5")
    assert service.estimate_units("1k_tokens", {"max_output_tokens": 500}) == Decimal("0.5")
    assert service.estimate_units("1k_tokens", {"max_completion_tokens": 750}) == Decimal("0.75")
    assert service.estimate_units("1k_tokens", {"maxTokens": 2000}) == Decimal(2)
    assert service.estimate_units("1k_tokens", {"maxOutputTokens": 1000}) == Decimal(1)
    credits = service.estimate_credits(
        "0.002", "1000", "1k_tokens", params={"tokens": 1500}
    )
    assert credits == Decimal("3.00")
    assert service.estimate_credits("0.002", "1000", "1k_tokens") == Decimal("2.00")
    assert service.estimate_credits("0.001", "10", "1k_tokens", params={"tokens": 1234}) == (
        Decimal("0.01")
    )


def test_explicit_quantity_overrides_params_and_validation() -> None:
    service = _service()
    assert service.estimate_units("image", {"n": 3}, quantity=5) == Decimal(5)
    assert service.estimate_credits("0.1", "10", "image", quantity=4, params={"n": 9}) == (
        Decimal("4.00")
    )
    assert service.estimate_credits("0.1", "10", "image", quantity=0) == Decimal("0.00")
    with pytest.raises(AppError) as negative_qty:
        service.estimate_units("image", quantity=-1)
    assert negative_qty.value.code == "VALIDATION_ERROR"
    assert negative_qty.value.status_code == 422
    with pytest.raises(AppError) as negative_price:
        service.estimate_credits("-1", "10", "request")
    assert negative_price.value.status_code == 422
    with pytest.raises(AppError) as negative_rate:
        service.estimate_credits("1", "-1", "request")
    assert negative_rate.value.status_code == 422


def test_unknown_unit_falls_back_to_one_request() -> None:
    service = _service()
    assert service.estimate_units("token", {"tokens": 900}) == Decimal(1)
    assert service.estimate_credits("2", "10", "token") == Decimal("20.00")
