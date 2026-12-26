# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Unit tests for ffmpeg media probing and subprocess runner."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.modules.v1.render import ffmpeg_pipeline
from app.modules.v1.render.ffmpeg_pipeline import (
    RenderPipelineError,
    probe_media,
    run_ffmpeg,
)


def test_probe_media_parses_streams_and_format(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    payload = {
        "streams": [
            {
                "codec_type": "video",
                "width": 1920,
                "height": 1080,
                "avg_frame_rate": "30000/1001",
                "r_frame_rate": "60/1",
            },
            {"codec_type": "audio", "codec_name": "aac"},
        ],
        "format": {"duration": "12.5", "size": "4096"},
    }
    calls: list[list[str]] = []

    def fake_run(args: list[str], **kwargs: Any) -> SimpleNamespace:
        calls.append(args)
        return SimpleNamespace(returncode=0, stdout=json.dumps(payload), stderr="")

    monkeypatch.setattr(ffmpeg_pipeline.subprocess, "run", fake_run)
    info = probe_media(tmp_path / "clip.mp4", ffprobe_bin="/opt/ffprobe")
    assert (info.width, info.height) == (1920, 1080)
    assert info.fps == pytest.approx(29.970, abs=0.001)
    assert info.duration_s == 12.5
    assert info.has_audio is True
    assert info.size_bytes == 4096
    assert calls[0][0] == "/opt/ffprobe"
    assert "-print_format" in calls[0] and "json" in calls[0]


def test_probe_media_fps_fallbacks(monkeypatch: pytest.MonkeyPatch) -> None:
    def run_with(video: dict[str, Any]) -> SimpleNamespace:
        payload = {"streams": [{"codec_type": "video", **video}], "format": {}}
        return SimpleNamespace(returncode=0, stdout=json.dumps(payload), stderr="")

    monkeypatch.setattr(
        ffmpeg_pipeline.subprocess,
        "run",
        lambda *a, **k: run_with(
            {"width": 640, "height": 360, "avg_frame_rate": "0/0", "r_frame_rate": "25/1"}
        ),
    )
    assert probe_media("x.mp4").fps == 25.0
    monkeypatch.setattr(
        ffmpeg_pipeline.subprocess,
        "run",
        lambda *a, **k: run_with({"width": 640, "height": 360}),
    )
    info = probe_media("x.mp4")
    assert info.fps == 30.0
    assert info.has_audio is False


def test_probe_media_size_falls_back_to_file_size(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    media = tmp_path / "clip.mp4"
    media.write_bytes(b"0123456789")
    payload = {
        "streams": [{"codec_type": "video", "width": 100, "height": 100}],
        "format": {"duration": "1.0"},
    }
    monkeypatch.setattr(
        ffmpeg_pipeline.subprocess,
        "run",
        lambda *a, **k: SimpleNamespace(
            returncode=0, stdout=json.dumps(payload), stderr=""
        ),
    )
    assert probe_media(media).size_bytes == 10


@pytest.mark.parametrize(
    ("proc", "match"),
    [
        (SimpleNamespace(returncode=1, stdout="", stderr="bad file\n"), "ffprobe failed"),
        (SimpleNamespace(returncode=1, stdout="", stderr="x" * 500), "ffprobe failed"),
        (SimpleNamespace(returncode=0, stdout="not-json", stderr=""), "invalid output"),
        (
            SimpleNamespace(
                returncode=0, stdout=json.dumps({"streams": []}), stderr=""
            ),
            "no video stream",
        ),
        (
            SimpleNamespace(
                returncode=0,
                stdout=json.dumps(
                    {"streams": [{"codec_type": "video", "width": 0, "height": 0}]}
                ),
                stderr="",
            ),
            "invalid dimensions",
        ),
    ],
)
def test_probe_media_errors_are_sanitized(
    monkeypatch: pytest.MonkeyPatch, proc: SimpleNamespace, match: str
) -> None:
    monkeypatch.setattr(ffmpeg_pipeline.subprocess, "run", lambda *a, **k: proc)
    with pytest.raises(RenderPipelineError) as exc_info:
        probe_media("x.mp4")
    assert match in str(exc_info.value)
    assert exc_info.value.code == "probe_failed"
    assert len(str(exc_info.value)) <= 400


def test_probe_media_missing_binary(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*args: Any, **kwargs: Any) -> None:
        raise OSError("no such binary")

    monkeypatch.setattr(ffmpeg_pipeline.subprocess, "run", boom)
    with pytest.raises(RenderPipelineError) as exc_info:
        probe_media("x.mp4", ffprobe_bin="/nonexistent/ffprobe")
    assert exc_info.value.code == "probe_failed"


def test_run_ffmpeg_success() -> None:
    run_ffmpeg([sys.executable, "-c", "pass"])


def test_run_ffmpeg_failure_truncates_stderr() -> None:
    code = (
        "import sys; sys.stderr.write('line one\\n' + 'x' * 400 + '\\nlast line'); "
        "sys.exit(3)"
    )
    with pytest.raises(RenderPipelineError) as exc_info:
        run_ffmpeg([sys.executable, "-c", code])
    message = str(exc_info.value)
    assert message.startswith("ffmpeg failed: ")
    assert len(message) <= len("ffmpeg failed: ") + 300
    assert "last line" in message
    assert exc_info.value.code == "ffmpeg_failed"


def test_run_ffmpeg_timeout_and_missing_binary() -> None:
    with pytest.raises(RenderPipelineError, match="timed out"):
        run_ffmpeg(
            [sys.executable, "-c", "import time; time.sleep(5)"], timeout_s=0.05
        )
    with pytest.raises(RenderPipelineError, match="could not be started"):
        run_ffmpeg(["/nonexistent/ffmpeg"])
