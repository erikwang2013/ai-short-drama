# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Unit tests for ASR response validation."""

from __future__ import annotations

import pytest

from app.providers.adapters.asr import OpenAICompatibleAsrAdapter
from app.providers.base import AsrReq, ProviderError


def _parse(payload: dict[str, object]) -> list[dict[str, object]]:
    adapter = object.__new__(OpenAICompatibleAsrAdapter)
    return adapter._parse_segments(payload, AsrReq(audio=b"", duration_s=1.0))


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
def test_parse_segments_rejects_non_finite_timestamps(bad: float) -> None:
    with pytest.raises(ProviderError) as exc:
        _parse({"segments": [{"start": bad, "end": 1.0, "text": "x"}]})
    assert exc.value.code == "invalid"
    with pytest.raises(ProviderError) as exc2:
        _parse({"segments": [{"start": 0.0, "end": bad, "text": "x"}]})
    assert exc2.value.code == "invalid"
