# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Unit tests for the ffmpeg export command builder, probe and runner."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from app.modules.v1.render import ffmpeg_pipeline
from app.modules.v1.render.ffmpeg_pipeline import build_ffmpeg_command

FONT = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"


def _settings(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "platform": "douyin",
        "resolution": "1080p",
        "aspect_ratio": "9:16",
        "width": 1080,
        "height": 1920,
        "fps": 30,
        "start_frame": None,
        "end_frame": None,
        "fit": "cover",
        "video_bitrate_kbps": None,
        "burn_overlays": True,
        "include_ai_label": True,
        "ai_label_text": "AI 生成",
    }
    base.update(overrides)
    return base


def _overlay(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": "overlay-1",
        "text": "你好世界",
        "start_ms": 0,
        "end_ms": 1000,
        "x": 0.5,
        "y": 0.88,
        "anchor": "bottom_center",
        "font_size": 48,
        "font_color": "#FFFFFF",
        "background_color": "#000000",
        "background_opacity": 0.55,
        "source": "manual",
        "confidence": None,
        "language": None,
        "segment_index": None,
    }
    base.update(overrides)
    return base


def _build(tmp_path: Path, **kwargs: Any) -> list[str]:
    options: dict[str, Any] = {
        "source_path": tmp_path / "src.mp4",
        "output_path": tmp_path / "out.mp4",
        "settings": _settings(),
        "overlays": [],
        "font_path": FONT,
        "text_dir": tmp_path / "text",
        "job_id": "job-1",
        "platform": "douyin",
        "has_audio": True,
        "source_fps": 30.0,
    }
    options.update(kwargs)
    return build_ffmpeg_command(**options)


def _vf(args: list[str]) -> str:
    return args[args.index("-vf") + 1]


def _value(args: list[str], flag: str) -> list[str]:
    return [args[i + 1] for i, item in enumerate(args) if item == flag]


def test_cover_filter_and_default_encoding(tmp_path: Path) -> None:
    args = _build(tmp_path)
    assert args[0] == "ffmpeg"
    assert "-y" in args
    assert _value(args, "-i") == [str(tmp_path / "src.mp4")]
    assert args[-1] == str(tmp_path / "out.mp4")
    assert _value(args, "-map") == ["0:v:0", "0:a:0?"]
    vf = _vf(args)
    assert "fps=30" in vf
    assert (
        "scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos" in vf
    )
    assert "crop=1080:1920" in vf
    assert "setsar=1" in vf
    assert _value(args, "-c:v") == ["libx264"]
    assert _value(args, "-preset") == ["medium"]
    assert _value(args, "-pix_fmt") == ["yuv420p"]
    assert _value(args, "-crf") == ["20"]
    assert "-b:v" not in args
    assert _value(args, "-c:a") == ["aac"]
    assert _value(args, "-b:a") == ["192k"]
    assert _value(args, "-ar") == ["48000"]
    assert _value(args, "-r") == ["30"]
    assert _value(args, "-movflags") == ["+faststart"]
    assert "trim=" not in vf


def test_contain_filter_uses_pad(tmp_path: Path) -> None:
    args = _build(
        tmp_path,
        settings=_settings(fit="contain", width=1920, height=1080),
    )
    vf = _vf(args)
    assert (
        "scale=1920:1080:force_original_aspect_ratio=decrease:flags=lanczos" in vf
    )
    assert "pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=black" in vf
    assert "setsar=1" in vf
    assert "crop=" not in vf


def test_fps_option_applied_to_filter_and_output(tmp_path: Path) -> None:
    args = _build(tmp_path, settings=_settings(fps=60))
    assert "fps=60" in _vf(args)
    assert _value(args, "-r") == ["60"]


def test_trim_frames_shifts_overlay_timing_and_skips_early_overlays(
    tmp_path: Path,
) -> None:
    overlays = [
        _overlay(id="early", text="early", start_ms=0, end_ms=1000),
        _overlay(id="mid", text="mid", start_ms=1500, end_ms=2500),
        _overlay(id="span", text="span", start_ms=500, end_ms=3000),
    ]
    args = _build(
        tmp_path,
        settings=_settings(start_frame=30, end_frame=60),
        overlays=overlays,
        source_fps=30.0,
    )
    vf = _vf(args)
    assert "trim=start_frame=30:end_frame=60" in vf
    assert "setpts=PTS-STARTPTS" in vf
    assert _value(args, "-af") == ["atrim=start=1:end=2,asetpts=PTS-STARTPTS"]
    # early overlay ends exactly at trim start (1.0s) -> skipped; two remain.
    assert "between(t,0.500,1.500)" in vf
    assert "between(t,0.000,2.000)" in vf
    assert vf.count("drawtext=") == 3  # two overlays + AI label
    texts = sorted(p.read_text(encoding="utf-8") for p in (tmp_path / "text").glob("overlay_*.txt"))
    assert texts == ["mid", "span"]


def test_trim_start_only_and_invalid_source_fps_fallback(tmp_path: Path) -> None:
    args = _build(
        tmp_path,
        settings=_settings(start_frame=30),
        overlays=[_overlay(start_ms=2000, end_ms=3000)],
        source_fps=0,
    )
    vf = _vf(args)
    assert "trim=start_frame=30" in vf
    assert "end_frame" not in vf
    # invalid source fps falls back to 30 => trim_start = 1.0s
    assert "between(t,1.000,2.000)" in vf


@pytest.mark.parametrize(
    ("anchor", "x_expr", "y_expr"),
    [
        ("top_left", "w*0.25", "h*0.75"),
        ("top_center", "w*0.25-text_w/2", "h*0.75"),
        ("top_right", "w*0.25-text_w", "h*0.75"),
        ("center_left", "w*0.25", "h*0.75-text_h/2"),
        ("center", "w*0.25-text_w/2", "h*0.75-text_h/2"),
        ("center_right", "w*0.25-text_w", "h*0.75-text_h/2"),
        ("bottom_left", "w*0.25", "h*0.75-text_h"),
        ("bottom_center", "w*0.25-text_w/2", "h*0.75-text_h"),
        ("bottom_right", "w*0.25-text_w", "h*0.75-text_h"),
    ],
)
def test_drawtext_anchor_positions(
    tmp_path: Path, anchor: str, x_expr: str, y_expr: str
) -> None:
    args = _build(
        tmp_path,
        settings=_settings(include_ai_label=False),
        overlays=[_overlay(anchor=anchor, x=0.25, y=0.75)],
    )
    vf = _vf(args)
    assert f"x='{x_expr}'" in vf
    assert f"y='{y_expr}'" in vf


def test_overlay_font_scaling_and_box_border(tmp_path: Path) -> None:
    hd = _build(
        tmp_path / "hd",
        settings=_settings(width=1080, height=1920, include_ai_label=False),
        overlays=[_overlay(font_size=48)],
    )
    hd_vf = _vf(hd)
    assert "fontsize=48" in hd_vf
    assert "boxborderw=12" in hd_vf

    uhd = _build(
        tmp_path / "uhd",
        settings=_settings(width=3840, height=2160, include_ai_label=False),
        overlays=[_overlay(font_size=48)],
    )
    uhd_vf = _vf(uhd)
    assert "fontsize=96" in uhd_vf
    assert "boxborderw=24" in uhd_vf

    small = _build(
        tmp_path / "small",
        settings=_settings(width=720, height=1280, include_ai_label=False),
        overlays=[_overlay(font_size=8)],
    )
    small_vf = _vf(small)
    assert "fontsize=8" in small_vf
    assert "boxborderw=4" in small_vf


def test_overlay_style_and_text_files(tmp_path: Path) -> None:
    overlay = _overlay(
        text="第一句字幕",
        font_color="#FF0000",
        background_color="#00FF00",
        background_opacity=0.5,
    )
    args = _build(tmp_path, overlays=[overlay])
    vf = _vf(args)
    assert "fontcolor=#FF0000" in vf
    assert "box=1" in vf
    assert "boxcolor=#00FF00@0.5" in vf
    assert "expansion=none" in vf
    overlay_file = tmp_path / "text" / "overlay_000.txt"
    assert overlay_file.read_text(encoding="utf-8") == "第一句字幕"
    assert "textfile=" + ffmpeg_pipeline._escape_filter_value(str(overlay_file)) in vf
    assert "fontfile=" + ffmpeg_pipeline._escape_filter_value(FONT) in vf


def test_overlay_color_and_opacity_fallbacks(tmp_path: Path) -> None:
    args = _build(
        tmp_path,
        settings=_settings(include_ai_label=False),
        overlays=[
            _overlay(
                font_color="bad:color",
                background_color="#000000@1:x",
                background_opacity=0.333,
            )
        ],
    )
    vf = _vf(args)
    assert "fontcolor=#FFFFFF" in vf
    assert "boxcolor=#000000@0.333" in vf


def test_ai_label_filter_and_disable(tmp_path: Path) -> None:
    args = _build(tmp_path, settings=_settings(ai_label_text="AI 生成内容"))
    vf = _vf(args)
    label_file = tmp_path / "text" / "ai_label.txt"
    assert label_file.read_text(encoding="utf-8") == "AI 生成内容"
    assert "fontsize=28" in vf
    assert "x='w*0.98-text_w'" in vf
    assert "y='h*0.96-text_h'" in vf
    assert "fontcolor=#FFFFFF" in vf
    assert "boxcolor=#000000@0.55" in vf
    assert vf.count("drawtext=") == 1

    disabled = _build(
        tmp_path / "off",
        settings=_settings(include_ai_label=False),
        overlays=[],
    )
    assert "drawtext=" not in _vf(disabled)
    assert not (tmp_path / "off" / "text" / "ai_label.txt").exists()


def test_ai_label_scales_with_short_edge(tmp_path: Path) -> None:
    args = _build(
        tmp_path,
        settings=_settings(width=3840, height=2160, include_ai_label=True),
    )
    assert "fontsize=56" in _vf(args)


def test_burn_overlays_false_skips_overlay_drawtext(tmp_path: Path) -> None:
    args = _build(
        tmp_path,
        settings=_settings(burn_overlays=False),
        overlays=[_overlay()],
    )
    vf = _vf(args)
    assert vf.count("drawtext=") == 1  # only the AI label
    assert not list((tmp_path / "text").glob("overlay_*.txt"))


def test_overlay_ordering_by_start_segment_and_order(tmp_path: Path) -> None:
    overlays = [
        _overlay(id="late", text="late", start_ms=2000, end_ms=3000, segment_index=0),
        _overlay(id="none", text="no-seg", start_ms=0, end_ms=500, segment_index=None),
        _overlay(id="seg2", text="seg2", start_ms=0, end_ms=500, segment_index=2),
        _overlay(id="seg1a", text="seg1a", start_ms=0, end_ms=500, segment_index=1),
        _overlay(id="seg1b", text="seg1b", start_ms=0, end_ms=500, segment_index=1),
    ]
    _build(tmp_path, settings=_settings(include_ai_label=False), overlays=overlays)
    texts = [
        (tmp_path / "text" / f"overlay_{index:03d}.txt").read_text(encoding="utf-8")
        for index in range(5)
    ]
    assert texts == ["seg1a", "seg1b", "seg2", "no-seg", "late"]


def test_metadata_comment_and_custom_platform(tmp_path: Path) -> None:
    args = _build(tmp_path, job_id="job-xyz", platform="douyin")
    assert _value(args, "-metadata") == [
        "comment=ai-short-drama render=job-xyz platform=douyin content=job-xyz"
    ]
    custom = _build(tmp_path / "custom", job_id="job-xyz", platform=None)
    assert _value(custom, "-metadata") == [
        "comment=ai-short-drama render=job-xyz platform=custom content=job-xyz"
    ]


def test_bitrate_overrides_crf(tmp_path: Path) -> None:
    args = _build(tmp_path, settings=_settings(video_bitrate_kbps=6000))
    assert _value(args, "-b:v") == ["6000k"]
    assert _value(args, "-maxrate") == ["6000k"]
    assert _value(args, "-bufsize") == ["12000k"]
    assert "-crf" not in args


def test_audio_mapping_when_source_has_no_audio(tmp_path: Path) -> None:
    args = _build(tmp_path, has_audio=False)
    assert "-an" in args
    assert "0:a:0?" not in args
    assert "-c:a" not in args
    assert "-b:a" not in args
    assert _value(args, "-map") == ["0:v:0"]


def test_filter_path_escaping_handles_special_characters(tmp_path: Path) -> None:
    special_dir = tmp_path / "dir's:test x[1]"
    args = _build(
        tmp_path,
        text_dir=special_dir,
        overlays=[_overlay()],
        settings=_settings(include_ai_label=False),
    )
    vf = _vf(args)
    # Backslash-escaped quoting matches ffmpeg's two-level filtergraph parser.
    assert "textfile=" + ffmpeg_pipeline._escape_filter_value(
        str(special_dir / "overlay_000.txt")
    ) in vf
    escaped = ffmpeg_pipeline._escape_filter_value("a\\b:c'd e[f]")
    assert escaped == "a\\\\\\\\b\\\\:c\\\\\\'d\\ e\\[f\\]"
