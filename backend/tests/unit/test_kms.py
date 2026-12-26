# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Unit tests for credential encryption (AES-256-GCM, versioned ciphertext)."""

import base64
from collections.abc import Callable, Iterator

import pytest

from app.core import kms
from app.core.config import get_settings
from app.core.errors import AppError

KEY_A = base64.b64encode(bytes(range(32))).decode("ascii")
KEY_B = base64.b64encode(bytes(range(1, 33))).decode("ascii")

ENV = {
    "APP_ENV": "test",
    "DATABASE_URL": "postgresql+psycopg://app:app@127.0.0.1:6432/postgres",
    "REDIS_URL": "redis://127.0.0.1:6379/15",
    "RABBITMQ_URL": "amqp://guest:guest@127.0.0.1:5672//",
    "S3_ENDPOINT": "http://127.0.0.1:9000",
    "S3_ACCESS_KEY": "test",
    "S3_SECRET_KEY": "test",
    "S3_BUCKET": "media",
    "MEDIA_SIGN_SECRET": "test-sign-secret",
    "JWT_SECRET": "test-jwt-secret-0123456789abcdef0123456789abcdef",
}


@pytest.fixture()
def kms_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    for key, value in ENV.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("CREDENTIAL_ENC_KEY", KEY_A)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _rewrite(cipher: str, mutate: Callable[[bytearray], None]) -> str:
    prefix, payload = cipher.split(":", 1)
    raw = bytearray(base64.b64decode(payload))
    mutate(raw)
    return f"{prefix}:{base64.b64encode(bytes(raw)).decode('ascii')}"


def test_encrypt_decrypt_roundtrip_and_tamper_fails(
    kms_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    for plain in ("", "sk-test-123", "密钥-🔐-unicode", "x" * 5000):
        cipher = kms.encrypt_secret(plain)
        assert kms.decrypt_secret(cipher) == plain
        if plain:
            assert plain not in cipher

    plain = "sk-live-very-secret-0123456789abcdef"
    cipher = kms.encrypt_secret(plain)
    assert plain not in cipher
    assert kms.encrypt_secret(plain) != cipher  # fresh random nonce each time

    tampered = [
        _rewrite(cipher, lambda b: b.__setitem__(len(b) - 1, b[-1] ^ 0x01)),
        _rewrite(cipher, lambda b: b.__setitem__(0, b[0] ^ 0x01)),
        "v1:" + base64.b64encode(b"short").decode("ascii"),
        "v1:not base64!!",
        "v2:" + cipher.split(":", 1)[1],
        cipher.split(":", 1)[1],
        "not-a-cipher",
        "",
    ]
    for bad in tampered:
        with pytest.raises(AppError) as exc_info:
            kms.decrypt_secret(bad)
        assert exc_info.value.code.startswith("KMS_")
        assert plain not in str(exc_info.value)
        assert cipher not in str(exc_info.value)

    monkeypatch.setenv("CREDENTIAL_ENC_KEY", KEY_B)
    get_settings.cache_clear()
    with pytest.raises(AppError) as wrong_key:
        kms.decrypt_secret(cipher)
    assert wrong_key.value.code == "KMS_DECRYPT_FAILED"

    monkeypatch.delenv("CREDENTIAL_ENC_KEY")
    get_settings.cache_clear()
    with pytest.raises(AppError) as missing:
        kms.encrypt_secret("x")
    assert missing.value.code == "KMS_UNAVAILABLE"

    monkeypatch.setenv("CREDENTIAL_ENC_KEY", base64.b64encode(b"too-short").decode())
    get_settings.cache_clear()
    with pytest.raises(AppError) as short_key:
        kms.encrypt_secret("x")
    assert short_key.value.code == "KMS_UNAVAILABLE"


def test_key_version_prefix(kms_env: None) -> None:
    assert kms.key_version() == 1
    cipher = kms.encrypt_secret("abc")
    assert cipher.startswith("v1:")
    explicit = kms.encrypt_secret("abc", key_version=1)
    assert explicit.startswith("v1:")
    assert kms.decrypt_secret(explicit) == "abc"
    with pytest.raises(AppError) as unsupported:
        kms.encrypt_secret("abc", key_version=2)
    assert unsupported.value.code == "KMS_UNSUPPORTED_VERSION"
