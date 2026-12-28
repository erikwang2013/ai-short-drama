# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Credential encryption at rest: AES-256-GCM with a versioned key provider."""

from __future__ import annotations

import base64
import binascii
import os
import re
from typing import Protocol

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import get_settings
from app.core.errors import AppError

_NONCE_BYTES = 12
_TAG_BYTES = 16
_LOCAL_KEY_VERSION = 1
_CIPHER_RE = re.compile(r"^v(\d+):([A-Za-z0-9+/]+={0,2})$")


class KmsError(AppError):
    """Encryption/decryption failure; never carries key or plaintext material."""

    def __init__(self, code: str, message: str, status_code: int = 500) -> None:
        super().__init__(code, message, status_code)


class KeyProvider(Protocol):
    """Seam for a future KMS/Vault-backed key store."""

    def current_version(self) -> int:
        """Version written into newly encrypted ciphertexts."""
        ...

    def key_for(self, version: int) -> bytes:
        """Raw 32-byte AES key for a supported version."""
        ...


class LocalKeyProvider:
    """Single local key from CREDENTIAL_ENC_KEY (base64 of 32 raw bytes)."""

    def current_version(self) -> int:
        return _LOCAL_KEY_VERSION

    def key_for(self, version: int) -> bytes:
        if version != _LOCAL_KEY_VERSION:
            raise KmsError(
                "KMS_UNSUPPORTED_VERSION",
                f"Unsupported credential key version: {version}",
            )
        raw = get_settings().CREDENTIAL_ENC_KEY.strip()
        if not raw:
            raise KmsError(
                "KMS_UNAVAILABLE", "CREDENTIAL_ENC_KEY is not configured", 503
            )
        try:
            key = base64.b64decode(raw, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise KmsError(
                "KMS_UNAVAILABLE", "CREDENTIAL_ENC_KEY is not valid base64", 503
            ) from exc
        if len(key) != 32:
            raise KmsError(
                "KMS_UNAVAILABLE", "CREDENTIAL_ENC_KEY must decode to 32 bytes", 503
            )
        return key


def _provider() -> KeyProvider:
    return LocalKeyProvider()


def key_version() -> int:
    """Current key version for newly written ciphertexts."""
    return _provider().current_version()


def encrypt_secret(plaintext: str, key_version: int = 1) -> str:
    """Encrypt plaintext as ``v{version}:{base64(nonce + ciphertext + tag)}``."""
    key = _provider().key_for(key_version)
    nonce = os.urandom(_NONCE_BYTES)
    sealed = AESGCM(key).encrypt(nonce, plaintext.encode("utf-8"), None)
    payload = base64.b64encode(nonce + sealed).decode("ascii")
    return f"v{key_version}:{payload}"


def decrypt_secret(cipher: str) -> str:
    """Authentication-decrypt a ciphertext; any corruption raises KmsError."""
    match = _CIPHER_RE.fullmatch(cipher) if isinstance(cipher, str) else None
    if match is None:
        raise KmsError("KMS_DECRYPT_FAILED", "Malformed credential ciphertext")
    version = int(match.group(1))
    try:
        raw = base64.b64decode(match.group(2), validate=True)
    except (binascii.Error, ValueError) as exc:
        raise KmsError(
            "KMS_DECRYPT_FAILED", "Malformed credential ciphertext"
        ) from exc
    if len(raw) < _NONCE_BYTES + _TAG_BYTES:
        raise KmsError("KMS_DECRYPT_FAILED", "Malformed credential ciphertext")
    key = _provider().key_for(version)
    nonce, sealed = raw[:_NONCE_BYTES], raw[_NONCE_BYTES:]
    try:
        plain = AESGCM(key).decrypt(nonce, sealed, None)
    except InvalidTag as exc:
        raise KmsError(
            "KMS_DECRYPT_FAILED", "Credential ciphertext authentication failed"
        ) from exc
    try:
        return plain.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise KmsError(
            "KMS_DECRYPT_FAILED", "Credential plaintext is not valid UTF-8"
        ) from exc
