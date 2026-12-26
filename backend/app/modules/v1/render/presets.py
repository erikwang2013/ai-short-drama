# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Video export platform presets, resolutions, aspect ratios and dimension math."""

from __future__ import annotations

from typing import Any

RESOLUTIONS: list[dict[str, Any]] = [
    {"id": "1080p", "label": "1080p", "short_edge": 1080},
    {"id": "2k", "label": "2K", "short_edge": 1440},
    {"id": "4k", "label": "4K", "short_edge": 2160},
    {"id": "5k", "label": "5K", "short_edge": 2880},
    {"id": "8k", "label": "8K", "short_edge": 4320},
]
RESOLUTION_SHORT_EDGE: dict[str, int] = {
    item["id"]: int(item["short_edge"]) for item in RESOLUTIONS
}
_RESOLUTION_ALIASES: dict[str, str] = {
    "1080": "1080p",
    "1080p": "1080p",
    "2k": "2k",
    "4k": "4k",
    "5k": "5k",
    "8k": "8k",
}

ASPECT_RATIOS: list[dict[str, Any]] = [
    {"id": "9:16", "label": "9:16", "width_ratio": 9, "height_ratio": 16},
    {"id": "16:9", "label": "16:9", "width_ratio": 16, "height_ratio": 9},
    {"id": "1:1", "label": "1:1", "width_ratio": 1, "height_ratio": 1},
    {"id": "4:5", "label": "4:5", "width_ratio": 4, "height_ratio": 5},
    {"id": "4:3", "label": "4:3", "width_ratio": 4, "height_ratio": 3},
    {"id": "21:9", "label": "21:9", "width_ratio": 21, "height_ratio": 9},
    {"id": "16:10", "label": "16:10", "width_ratio": 16, "height_ratio": 10},
]
_RATIO_DIMENSIONS: dict[str, tuple[int, int]] = {
    item["id"]: (int(item["width_ratio"]), int(item["height_ratio"]))
    for item in ASPECT_RATIOS
}

FPS_OPTIONS = [24, 25, 30, 50, 60]
FIT_MODES = ["cover", "contain"]
DEFAULT_AI_LABEL_TEXT = "AI 生成"
MAX_AI_LABEL_LENGTH = 100
OVERLAY_DEFAULTS: dict[str, Any] = {
    "anchor": "bottom_center",
    "x": 0.5,
    "y": 0.88,
    "font_size": 48,
    "font_color": "#FFFFFF",
    "background_color": "#000000",
    "background_opacity": 0.55,
}
FRAME_ADJUSTMENT: dict[str, Any] = {
    "fields": ["fps", "start_frame", "end_frame"],
    "description": "fps / source frame range",
}

_MP4_PRESET: dict[str, Any] = {
    "container": "mp4",
    "video_codec": "libx264",
    "audio_codec": "aac",
}


def _platform(
    pid: str,
    name: str,
    name_en: str,
    region: str,
    category: str,
    aspect_ratio: str,
    resolution: str,
    fps: int,
    bitrate_kbps: int | None,
    max_duration_s: int | None,
    common_aspect_ratios: list[str],
    notes: str,
) -> dict[str, Any]:
    return {
        "id": pid,
        "name": name,
        "name_en": name_en,
        "region": region,
        "category": category,
        "recommended": {
            "aspect_ratio": aspect_ratio,
            "resolution": resolution,
            "fps": fps,
            "fit": "cover",
        },
        "max_recommended_duration_s": max_duration_s,
        "video_bitrate_kbps": bitrate_kbps,
        "container": _MP4_PRESET["container"],
        "video_codec": _MP4_PRESET["video_codec"],
        "audio_codec": _MP4_PRESET["audio_codec"],
        "common_aspect_ratios": common_aspect_ratios,
        "notes": notes,
    }


PLATFORMS: list[dict[str, Any]] = [
    _platform(
        "douyin", "抖音", "Douyin", "domestic", "short_video",
        "9:16", "1080p", 30, 6000, 300, ["9:16", "1:1", "16:9"],
        "竖屏 9:16 为主，建议前 3 秒吸引注意，时长控制在 5 分钟内。",
    ),
    _platform(
        "kuaishou", "快手", "Kuaishou", "domestic", "short_video",
        "9:16", "1080p", 30, 6000, 300, ["9:16", "16:9"],
        "竖屏 9:16 优先，画面简洁、节奏明快。",
    ),
    _platform(
        "weixin_channels", "微信视频号", "WeChat Channels", "domestic", "short_video",
        "9:16", "1080p", 30, 6000, 300, ["9:16", "16:9"],
        "竖屏 9:16 为主，也支持 16:9 横屏。",
    ),
    _platform(
        "xiaohongshu", "小红书", "Xiaohongshu", "domestic", "short_video",
        "9:16", "1080p", 30, 6000, 300, ["9:16", "4:5", "1:1"],
        "竖屏 9:16 或 4:5 封面更易曝光，时长建议 3 分钟内。",
    ),
    _platform(
        "bilibili", "哔哩哔哩", "Bilibili", "domestic", "long_video",
        "16:9", "1080p", 30, 8000, None, ["16:9", "9:16", "4:3"],
        "横屏 16:9 为主，支持 1080p 及以上高码率。",
    ),
    _platform(
        "xigua", "西瓜视频", "Xigua Video", "domestic", "long_video",
        "16:9", "1080p", 30, 8000, None, ["16:9", "9:16"],
        "横屏 16:9 为主，中长视频平台。",
    ),
    _platform(
        "youku", "优酷", "Youku", "domestic", "long_video",
        "16:9", "1080p", 30, 8000, None, ["16:9", "4:3"],
        "横屏 16:9 剧集标准，建议 H.264 + AAC。",
    ),
    _platform(
        "tencent_video", "腾讯视频", "Tencent Video", "domestic", "long_video",
        "16:9", "1080p", 30, 8000, None, ["16:9"],
        "横屏 16:9 剧集标准，支持更高分辨率。",
    ),
    _platform(
        "iqiyi", "爱奇艺", "iQIYI", "domestic", "long_video",
        "16:9", "1080p", 30, 8000, None, ["16:9"],
        "横屏 16:9 剧集标准，时长不限。",
    ),
    _platform(
        "mgtv", "芒果TV", "Mango TV", "domestic", "long_video",
        "16:9", "1080p", 30, 8000, None, ["16:9"],
        "横屏 16:9 剧集标准，适合中长剧集。",
    ),
    _platform(
        "youtube", "YouTube", "YouTube", "international", "long_video",
        "16:9", "4k", 30, 16000, None, ["16:9", "21:9"],
        "横屏 16:9 4K 推荐，长视频首选。",
    ),
    _platform(
        "youtube_shorts", "YouTube Shorts", "YouTube Shorts", "international",
        "short_video",
        "9:16", "1080p", 30, 8000, 60, ["9:16"],
        "竖屏 9:16，时长上限约 60 秒。",
    ),
    _platform(
        "tiktok", "TikTok", "TikTok", "international", "short_video",
        "9:16", "1080p", 30, 8000, 300, ["9:16", "1:1", "16:9"],
        "竖屏 9:16 为主，时长建议 5 分钟内。",
    ),
    _platform(
        "instagram_reels", "Instagram Reels", "Instagram Reels", "international",
        "short_video",
        "9:16", "1080p", 30, 8000, 90, ["9:16", "4:5"],
        "竖屏 9:16，时长上限约 90 秒。",
    ),
    _platform(
        "instagram_feed", "Instagram Feed", "Instagram Feed", "international", "social",
        "4:5", "1080p", 30, 6000, 60, ["4:5", "1:1", "9:16"],
        "4:5 竖版在信息流中占屏更大，也支持 1:1 与 9:16。",
    ),
    _platform(
        "facebook", "Facebook", "Facebook", "international", "social",
        "16:9", "1080p", 30, 8000, 600, ["16:9", "9:16", "1:1"],
        "信息流 16:9 或竖屏 9:16，时长建议 10 分钟内。",
    ),
    _platform(
        "x_twitter", "X（Twitter）", "X (Twitter)", "international", "social",
        "16:9", "1080p", 30, 6000, 140, ["16:9", "1:1", "9:16"],
        "横屏 16:9 为主，时长上限约 140 秒。",
    ),
    _platform(
        "vimeo", "Vimeo", "Vimeo", "international", "long_video",
        "16:9", "4k", 30, 20000, None, ["16:9", "21:9", "4:3"],
        "高画质横屏 16:9，支持 4K 与宽银幕。",
    ),
    _platform(
        "linkedin", "LinkedIn", "LinkedIn", "international", "social",
        "16:9", "1080p", 30, 8000, 600, ["16:9", "1:1", "4:5"],
        "横屏 16:9 或方形素材，适合专业内容。",
    ),
    _platform(
        "pinterest", "Pinterest", "Pinterest", "international", "social",
        "9:16", "1080p", 30, 6000, 60, ["9:16", "1:1"],
        "竖屏 9:16 为主，时长建议 60 秒内。",
    ),
]
_PLATFORMS_BY_ID: dict[str, dict[str, Any]] = {item["id"]: item for item in PLATFORMS}


def _round_even(value: float) -> int:
    return max(2, int(round(value / 2.0)) * 2)


def normalize_resolution(value: str) -> str:
    """Normalize a resolution id/alias to its canonical lowercase id."""
    canonical = _RESOLUTION_ALIASES.get(value.strip().lower())
    if canonical is None:
        raise ValueError(f"unsupported resolution: {value!r}")
    return canonical


def compute_dimensions(aspect_ratio: str, resolution: str) -> tuple[int, int]:
    """Compute even (width, height) from an aspect ratio and short-edge resolution."""
    canonical = normalize_resolution(resolution)
    ratio = _RATIO_DIMENSIONS.get(aspect_ratio)
    if ratio is None:
        raise ValueError(f"unsupported aspect_ratio: {aspect_ratio!r}")
    w_ratio, h_ratio = ratio
    short_edge = RESOLUTION_SHORT_EDGE[canonical]
    if w_ratio >= h_ratio:
        return _round_even(short_edge * w_ratio / h_ratio), short_edge
    return short_edge, _round_even(short_edge * h_ratio / w_ratio)


def get_platform(platform_id: str) -> dict[str, Any] | None:
    return _PLATFORMS_BY_ID.get(platform_id)


def list_platforms(
    region: str | None = None, category: str | None = None
) -> list[dict[str, Any]]:
    return [
        item
        for item in PLATFORMS
        if (region is None or item["region"] == region)
        and (category is None or item["category"] == category)
    ]


def options_payload() -> dict[str, Any]:
    return {
        "resolutions": RESOLUTIONS,
        "aspect_ratios": ASPECT_RATIOS,
        "fps_options": FPS_OPTIONS,
        "fit_modes": FIT_MODES,
        "platforms": PLATFORMS,
        "overlay_defaults": OVERLAY_DEFAULTS,
        "frame_adjustment": FRAME_ADJUSTMENT,
    }
