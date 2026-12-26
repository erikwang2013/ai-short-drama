# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Unit tests for export platform presets, dimensions and request schema validation."""

from __future__ import annotations

import uuid

import pytest
from pydantic import ValidationError

from app.modules.v1.render import presets
from app.modules.v1.render.export_schemas import ExportCreate, PresetsOut

REQUIRED_PLATFORMS = {
    "douyin",
    "kuaishou",
    "weixin_channels",
    "xiaohongshu",
    "bilibili",
    "xigua",
    "youku",
    "tencent_video",
    "iqiyi",
    "mgtv",
    "youtube",
    "youtube_shorts",
    "tiktok",
    "instagram_reels",
    "instagram_feed",
    "facebook",
    "x_twitter",
    "vimeo",
    "linkedin",
    "pinterest",
}
RESOLUTION_IDS = {"1080p", "2k", "4k", "5k", "8k"}
RATIO_IDS = {"9:16", "16:9", "1:1", "4:5", "4:3", "21:9", "16:10"}


def test_platform_catalog_has_required_ids_and_fields() -> None:
    ids = [item["id"] for item in presets.PLATFORMS]
    assert len(ids) == len(set(ids))
    assert REQUIRED_PLATFORMS <= set(ids)
    for item in presets.PLATFORMS:
        assert set(item) == {
            "id",
            "name",
            "name_en",
            "region",
            "category",
            "recommended",
            "max_recommended_duration_s",
            "video_bitrate_kbps",
            "container",
            "video_codec",
            "audio_codec",
            "common_aspect_ratios",
            "notes",
        }
        assert item["region"] in {"domestic", "international"}
        assert item["category"] in {"short_video", "long_video", "social"}
        assert item["container"] == "mp4"
        assert item["video_codec"] == "libx264"
        assert item["audio_codec"] == "aac"
        assert item["notes"].strip()
        assert item["common_aspect_ratios"]
        assert set(item["common_aspect_ratios"]) <= RATIO_IDS
        recommended = item["recommended"]
        assert recommended["aspect_ratio"] in RATIO_IDS
        assert recommended["resolution"] in RESOLUTION_IDS
        assert recommended["fps"] in presets.FPS_OPTIONS
        assert recommended["fit"] in presets.FIT_MODES
        assert item["max_recommended_duration_s"] is None or (
            isinstance(item["max_recommended_duration_s"], int)
            and item["max_recommended_duration_s"] > 0
        )
        assert item["video_bitrate_kbps"] is None or item["video_bitrate_kbps"] >= 100


def test_platform_recommended_defaults_are_reasonable() -> None:
    expectations = {
        "douyin": ("9:16", "1080p", 30),
        "tiktok": ("9:16", "1080p", 30),
        "instagram_reels": ("9:16", "1080p", 30),
        "youtube_shorts": ("9:16", "1080p", 30),
        "xiaohongshu": ("9:16", "1080p", 30),
        "pinterest": ("9:16", "1080p", 30),
        "instagram_feed": ("4:5", "1080p", 30),
        "youtube": ("16:9", "4k", 30),
        "vimeo": ("16:9", "4k", 30),
        "bilibili": ("16:9", "1080p", 30),
        "x_twitter": ("16:9", "1080p", 30),
    }
    for pid, (ratio, resolution, fps) in expectations.items():
        recommended = presets.get_platform(pid)["recommended"]
        assert (
            recommended["aspect_ratio"],
            recommended["resolution"],
            recommended["fps"],
        ) == (ratio, resolution, fps)
    domestic = presets.list_platforms(region="domestic")
    assert {item["id"] for item in domestic} == {
        "douyin",
        "kuaishou",
        "weixin_channels",
        "xiaohongshu",
        "bilibili",
        "xigua",
        "youku",
        "tencent_video",
        "iqiyi",
        "mgtv",
    }
    social = presets.list_platforms(category="social")
    assert social and all(item["category"] == "social" for item in social)
    assert presets.list_platforms(region="international", category="short_video")


@pytest.mark.parametrize(
    ("raw", "canonical"),
    [
        ("1080", "1080p"),
        ("1080p", "1080p"),
        ("1080P", "1080p"),
        ("2k", "2k"),
        ("2K", "2k"),
        ("4k", "4k"),
        ("4K", "4k"),
        ("5k", "5k"),
        ("5K", "5k"),
        ("8k", "8k"),
        ("8K", "8k"),
        (" 4k ", "4k"),
    ],
)
def test_normalize_resolution_aliases(raw: str, canonical: str) -> None:
    assert presets.normalize_resolution(raw) == canonical


@pytest.mark.parametrize("bad", ["720p", "hd", "", "2", "2160p"])
def test_normalize_resolution_rejects_unknown(bad: str) -> None:
    with pytest.raises(ValueError):
        presets.normalize_resolution(bad)


@pytest.mark.parametrize(
    ("ratio", "resolution", "expected"),
    [
        ("9:16", "1080p", (1080, 1920)),
        ("16:9", "1080p", (1920, 1080)),
        ("4:5", "1080p", (1080, 1350)),
        ("4:3", "1080p", (1440, 1080)),
        ("21:9", "1080p", (2520, 1080)),
        ("16:10", "1080p", (1728, 1080)),
        ("1:1", "1080p", (1080, 1080)),
        ("16:9", "2k", (2560, 1440)),
        ("16:9", "4k", (3840, 2160)),
        ("16:9", "5k", (5120, 2880)),
        ("16:9", "8k", (7680, 4320)),
        ("9:16", "8k", (4320, 7680)),
    ],
)
def test_compute_dimensions_examples(
    ratio: str, resolution: str, expected: tuple[int, int]
) -> None:
    assert presets.compute_dimensions(ratio, resolution) == expected


def test_compute_dimensions_all_combos_are_even() -> None:
    for resolution in RESOLUTION_IDS:
        short_edge = presets.RESOLUTION_SHORT_EDGE[resolution]
        for ratio in RATIO_IDS:
            width, height = presets.compute_dimensions(ratio, resolution)
            assert width % 2 == 0 and height % 2 == 0
            assert width >= 2 and height >= 2
            assert min(width, height) == short_edge
            w_ratio, h_ratio = ratio.split(":")
            if int(w_ratio) >= int(h_ratio):
                assert height == short_edge
            else:
                assert width == short_edge


def test_compute_dimensions_rejects_unknown_inputs() -> None:
    with pytest.raises(ValueError):
        presets.compute_dimensions("2:3", "1080p")
    with pytest.raises(ValueError):
        presets.compute_dimensions("16:9", "999p")


def test_options_payload_matches_schema() -> None:
    payload = presets.options_payload()
    model = PresetsOut.model_validate(payload)
    assert [item.id for item in model.resolutions] == ["1080p", "2k", "4k", "5k", "8k"]
    assert [item.label for item in model.resolutions] == ["1080p", "2K", "4K", "5K", "8K"]
    assert [item.short_edge for item in model.resolutions] == [1080, 1440, 2160, 2880, 4320]
    assert {item.id for item in model.aspect_ratios} == RATIO_IDS
    ratio = next(item for item in model.aspect_ratios if item.id == "9:16")
    assert (ratio.width_ratio, ratio.height_ratio) == (9, 16)
    assert model.fps_options == [24, 25, 30, 50, 60]
    assert model.fit_modes == ["cover", "contain"]
    assert len(model.platforms) == len(presets.PLATFORMS)
    assert model.overlay_defaults.anchor == "bottom_center"
    assert (model.overlay_defaults.x, model.overlay_defaults.y) == (0.5, 0.88)
    assert model.overlay_defaults.font_size == 48
    assert model.overlay_defaults.font_color == "#FFFFFF"
    assert model.overlay_defaults.background_color == "#000000"
    assert model.overlay_defaults.background_opacity == 0.55
    assert model.frame_adjustment.fields == ["fps", "start_frame", "end_frame"]
    assert "frame" in model.frame_adjustment.description


UPLOAD_ID = uuid.uuid4()


def test_export_create_defaults() -> None:
    payload = ExportCreate(source_upload_id=UPLOAD_ID)
    assert payload.platform is None
    assert payload.resolution is None
    assert payload.aspect_ratio is None
    assert payload.fps is None
    assert payload.fit is None
    assert payload.burn_overlays is True
    assert payload.include_ai_label is True
    assert payload.ai_label_text == "AI 生成"


def test_export_create_normalizes_aliases_and_frame_range() -> None:
    payload = ExportCreate(
        source_upload_id=str(UPLOAD_ID),
        platform="douyin",
        resolution="4K",
        aspect_ratio="16:9",
        fps=60,
        end_frame=30,
        ai_label_text="  AI 测试  ",
    )
    assert payload.source_upload_id == UPLOAD_ID
    assert payload.platform == "douyin"
    assert payload.resolution == "4k"
    assert payload.start_frame == 0
    assert payload.end_frame == 30
    assert payload.ai_label_text == "AI 测试"


@pytest.mark.parametrize(
    "overrides",
    [
        {"platform": "unknown"},
        {"platform": "Douyin"},
        {"resolution": "720p"},
        {"resolution": 1080},
        {"aspect_ratio": "2:3"},
        {"fps": 0},
        {"fps": 121},
        {"start_frame": -1},
        {"end_frame": 0},
        {"start_frame": 10, "end_frame": 10},
        {"start_frame": 11, "end_frame": 10},
        {"fit": "stretch"},
        {"video_bitrate_kbps": 99},
        {"video_bitrate_kbps": 200001},
        {"ai_label_text": ""},
        {"ai_label_text": "   "},
        {"ai_label_text": "x" * 101},
        {"extra_field": 1},
    ],
)
def test_export_create_rejects_invalid_input(overrides: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ExportCreate(source_upload_id=UPLOAD_ID, **overrides)


def test_export_create_requires_uuid_upload() -> None:
    with pytest.raises(ValidationError):
        ExportCreate(source_upload_id="not-a-uuid")
    with pytest.raises(ValidationError):
        ExportCreate()
