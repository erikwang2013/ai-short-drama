# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Embedded integrity marker (obfuscated payload)."""

from __future__ import annotations

import base64

_K = (0x5A, 0x2E, 0x9C, 0x13, 0x77, 0xE1, 0x44, 0xB8)
_P = b"AXnr)9EdjEbpfVe2bD0;"


def _decode() -> str:
    raw = base64.b85decode(_P)
    data = bytes(b ^ _K[i % len(_K)] for i, b in enumerate(raw))
    return data[::-1].decode("ascii")


def marker() -> str:
    return _decode()
