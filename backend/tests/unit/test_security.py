# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Unit tests for password hashing, JWT handling, rate limiting and login delay."""

import time
import uuid

import jwt
import pytest
from redis import Redis

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.ratelimit import hit, progressive_delay, reset
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)

REDIS_DB15 = "redis://127.0.0.1:6379/15"

REQUIRED_ENV = {
    "APP_ENV": "test",
    "DATABASE_URL": "postgresql+psycopg://app:app@127.0.0.1:6432/postgres",
    "REDIS_URL": REDIS_DB15,
    "RABBITMQ_URL": "amqp://guest:guest@127.0.0.1:5672//",
    "S3_ENDPOINT": "http://127.0.0.1:9000",
    "S3_ACCESS_KEY": "test",
    "S3_SECRET_KEY": "test",
    "S3_BUCKET": "media",
    "MEDIA_SIGN_SECRET": "test-sign-secret",
    "JWT_SECRET": "test-jwt-secret-0123456789abcdef0123456789abcdef",
}


@pytest.fixture(autouse=True)
def auth_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    for key, value in REQUIRED_ENV.items():
        monkeypatch.setenv(key, value)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture()
def redis_db15() -> Redis:
    client = Redis.from_url(REDIS_DB15, decode_responses=True, socket_timeout=1)
    yield client
    client.close()


def test_password_is_argon2id() -> None:
    hashed = hash_password("correct horse battery staple")
    assert hashed.startswith("$argon2id$")
    assert verify_password("correct horse battery staple", hashed) is True
    assert verify_password("wrong password", hashed) is False
    assert hash_password("correct horse battery staple") != hashed


def test_verify_password_handles_malformed_hash() -> None:
    assert verify_password("anything", "not-an-argon2-hash") is False


def _access_claims(**overrides: object) -> dict[str, object]:
    now = int(time.time())
    claims: dict[str, object] = {
        "sub": str(uuid.uuid4()),
        "tid": str(uuid.uuid4()),
        "typ": "access",
        "av": 1,
        "iss": "ai-short-drama",
        "aud": "api",
        "iat": now,
        "exp": now + 900,
    }
    claims.update(overrides)
    return claims


def test_access_token_claims_and_kid() -> None:
    user_id, tenant_id = uuid.uuid4(), uuid.uuid4()
    token = create_access_token(user_id, tenant_id, auth_version=3)
    header = jwt.get_unverified_header(token)
    assert header["alg"] == "HS256"
    assert header["kid"] == get_settings().JWT_KID

    raw = jwt.decode(
        token,
        "test-jwt-secret-0123456789abcdef0123456789abcdef",
        algorithms=["HS256"],
        audience="api",
        issuer="ai-short-drama",
    )
    assert raw["sub"] == str(user_id)
    assert raw["tid"] == str(tenant_id)
    assert raw["typ"] == "access"
    assert raw["av"] == 3
    assert raw["exp"] - raw["iat"] == 900

    payload = decode_token(token, "access")
    assert payload.sub == user_id
    assert payload.tid == tenant_id
    assert payload.av == 3
    assert payload.sid is None
    assert payload.typ == "access"


def test_refresh_token_roundtrip_requires_sid() -> None:
    user_id, session_id = uuid.uuid4(), uuid.uuid4()
    token = create_refresh_token(user_id, session_id)
    payload = decode_token(token, "refresh")
    assert payload.sub == user_id
    assert payload.sid == session_id
    assert payload.tid is None
    assert payload.typ == "refresh"

    with pytest.raises(AppError) as exc:
        decode_token(token, "access")
    assert exc.value.status_code == 401


def test_decode_rejects_alg_none_wrong_audience_missing_kid_and_other_alg() -> None:
    settings = get_settings()
    none_token = jwt.encode(
        _access_claims(), key="", algorithm="none", headers={"kid": settings.JWT_KID}
    )
    wrong_audience = jwt.encode(
        _access_claims(aud="other-service"),
        settings.JWT_SECRET,
        algorithm="HS256",
        headers={"kid": settings.JWT_KID},
    )
    missing_kid = jwt.encode(_access_claims(), settings.JWT_SECRET, algorithm="HS256")
    wrong_alg = jwt.encode(
        _access_claims(),
        settings.JWT_SECRET,
        algorithm="HS512",
        headers={"kid": settings.JWT_KID},
    )
    expired = jwt.encode(
        _access_claims(iat=int(time.time()) - 1000, exp=int(time.time()) - 10),
        settings.JWT_SECRET,
        algorithm="HS256",
        headers={"kid": settings.JWT_KID},
    )
    for token in (none_token, wrong_audience, missing_kid, wrong_alg, expired):
        with pytest.raises(AppError) as exc:
            decode_token(token, "access")
        assert exc.value.status_code == 401
        assert exc.value.code == "INVALID_TOKEN"


def test_ratelimit_sliding_window_blocks_and_recovers(redis_db15: Redis) -> None:
    key = f"unit-window-{uuid.uuid4().hex}"
    try:
        first = hit(key, 2, 1, redis=redis_db15)
        second = hit(key, 2, 1, redis=redis_db15)
        third = hit(key, 2, 1, redis=redis_db15)
        assert (first.allowed, first.remaining) == (True, 1)
        assert (second.allowed, second.remaining) == (True, 0)
        assert third.allowed is False
        assert third.retry_after_s > 0

        reset(key, redis=redis_db15)
        after_reset = hit(key, 2, 1, redis=redis_db15)
        assert after_reset.allowed is True and after_reset.remaining == 1

        hit(key, 2, 1, redis=redis_db15)
        time.sleep(1.1)
        after_window = hit(key, 2, 1, redis=redis_db15)
        assert after_window.allowed is True
    finally:
        redis_db15.delete(f"rl:{key}")


def test_ratelimit_fails_open_when_redis_unavailable() -> None:
    broken = Redis.from_url(
        "redis://127.0.0.1:1/15", socket_connect_timeout=0.1, socket_timeout=0.1
    )
    result = hit(f"unit-down-{uuid.uuid4().hex}", 1, 60, redis=broken)
    assert result.allowed is True
    assert result.remaining == 1
    assert result.retry_after_s == 0.0


def test_ratelimit_fails_closed_when_redis_unavailable() -> None:
    broken = Redis.from_url(
        "redis://127.0.0.1:1/15", socket_connect_timeout=0.1, socket_timeout=0.1
    )
    result = hit(
        f"unit-down-{uuid.uuid4().hex}", 5, 60, redis=broken, fail_closed=True
    )
    assert result.allowed is False
    assert result.limit == 5
    assert result.remaining == 0
    assert result.retry_after_s == 60.0


def test_login_unknown_email_still_verifies_dummy_argon2_hash(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.modules.v1.auth import service

    seen: list[str] = []
    real_verify = service.verify_password

    def spy(password: str, hash_: str) -> bool:
        seen.append(hash_)
        return real_verify(password, hash_)

    monkeypatch.setattr(service, "verify_password", spy)
    assert service._dummy_hash().startswith("$argon2id$")
    assert service._verify_login_password("CorrectHorse!1", None) is False
    assert seen and seen[0].startswith("$argon2id$")


def test_progressive_delay_increases_and_caps() -> None:
    assert progressive_delay(0) == 0.0
    delays = [progressive_delay(n) for n in range(1, 7)]
    assert delays[0] > 0
    assert delays == sorted(delays)
    assert delays[0] < delays[1] < delays[2]
    assert delays[-1] == 2.0
