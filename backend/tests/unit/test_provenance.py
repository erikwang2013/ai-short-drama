# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Unit tests for embedded integrity marker."""

from app.core._signature import marker


def test_embedded_marker_decodes() -> None:
    assert marker() == "https://erik.xyz"
