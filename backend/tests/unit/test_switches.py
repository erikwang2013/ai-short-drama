# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Unit tests for the feature switch registry definitions (no database)."""

import pytest

from app.core import switches
from app.core.errors import AppError

EXPECTED_KEYS = [
    "registration",
    "tenant_creation",
    "member_invite",
    "file_upload",
    "llm_generation",
    "asr_captions",
    "video_export",
    "billing_hold",
]


def test_registry_has_eight_unique_ordered_definitions() -> None:
    assert [item.key for item in switches.SWITCHES] == EXPECTED_KEYS
    assert len({item.key for item in switches.SWITCHES}) == 8
    for item in switches.SWITCHES:
        assert item.name and item.name_en and item.category and item.description
        assert item.default_enabled is True


def test_get_definition_unknown_raises_switch_not_found() -> None:
    assert switches.get_definition("registration").key == "registration"
    with pytest.raises(AppError) as exc_info:
        switches.get_definition("nope")
    assert (exc_info.value.code, exc_info.value.status_code) == ("SWITCH_NOT_FOUND", 404)
    assert exc_info.value.message == "Unknown feature switch"


def test_is_enabled_unknown_key_is_caller_bug() -> None:
    with pytest.raises(ValueError, match="Unknown feature switch"):
        switches.is_enabled(None, "nope")  # type: ignore[arg-type]
