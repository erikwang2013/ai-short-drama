# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""FFmpeg command construction, media probing and subprocess runner for export."""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_SOURCE_FPS = 30.0
DEFAULT_AI_LABEL_TEXT = "AI 生成"
_DEFAULT_FONT_COLOR = "#FFFFFF"
_DEFAULT_BG_COLOR = "#000000"
_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{3,8}$|^[A-Za-z]{3,20}$")
_ANCHOR_LAYOUTS: dict[str, tuple[str, str]] = {
    "top_left": ("w*{x}", "h*{y}"),
    "top_center": ("w*{x}-text_w/2", "h*{y}"),
    "top_right": ("w*{x}-text_w", "h*{y}"),
    "center_left": ("w*{x}", "h*{y}-text_h/2"),
    "center": ("w*{x}-text_w/2", "h*{y}-text_h/2"),
    "center_right": ("w*{x}-text_w", "h*{y}-text_h/2"),
    "bottom_left": ("w*{x}", "h*{y}-text_h"),
    "bottom_center": ("w*{x}-text_w/2", "h*{y}-text_h"),
    "bottom_right": ("w*{x}-text_w", "h*{y}-text_h"),
}


class RenderPipelineError(RuntimeError):
    """Sanitized pipeline failure carrying a stable error code."""

    def __init__(self, message: str, code: str = "ffmpeg_failed") -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class MediaInfo:
    width: int
    height: int
    duration_s: float
    fps: float
    has_audio: bool
    size_bytes: int


def _tail_error(stderr: str | None) -> str:
    lines = [line.strip() for line in (stderr or "").splitlines() if line.strip()]
    summary = " | ".join(lines[-3:]) if lines else "unknown error"
    return summary[-300:]


def _escape_filter_value(value: str) -> str:
    """Escape a value for ffmpeg's two-level filtergraph/option parsing.

    Filter options are tokenized once by the filtergraph parser and again by the
    option parser, so `:` needs two backslashes, `'` three and a literal
    backslash four (verified against ffmpeg 6.1).
    """
    out: list[str] = []
    for char in value:
        if char == "\\":
            out.append("\\\\\\\\")
        elif char == "'":
            out.append("\\\\\\'")
        elif char == ":":
            out.append("\\\\:")
        elif char in " ,;[]":
            out.append("\\" + char)
        else:
            out.append(char)
    return "".join(out)


def _format_number(value: float) -> str:
    return f"{value:g}"


def _format_opacity(value: Any, default: float = 0.55) -> str:
    try:
        opacity = min(max(float(value), 0.0), 1.0)
    except (TypeError, ValueError):
        opacity = default
    text = f"{opacity:.3f}".rstrip("0").rstrip(".")
    return text or "0"


def _safe_color(value: Any, default: str) -> str:
    if isinstance(value, str) and _COLOR_RE.fullmatch(value):
        return value
    return default


def _anchor_xy(x: float, y: float, anchor: str) -> tuple[str, str]:
    x = min(max(x, 0.0), 1.0)
    y = min(max(y, 0.0), 1.0)
    template_x, template_y = _ANCHOR_LAYOUTS.get(anchor, _ANCHOR_LAYOUTS["bottom_center"])
    xs = _format_number(x)
    ys = _format_number(y)
    return template_x.format(x=xs), template_y.format(y=ys)


def _drawtext_filter(
    *,
    fontfile: str,
    textfile: str,
    fontsize: int,
    fontcolor: str,
    boxcolor: str,
    opacity: str,
    boxborderw: int,
    x: str,
    y: str,
    enable: str | None = None,
) -> str:
    parts = [
        f"drawtext=fontsize={fontsize}",
        f"fontfile={_escape_filter_value(fontfile)}",
        f"textfile={_escape_filter_value(textfile)}",
        "expansion=none",
        f"fontcolor={fontcolor}",
        f"x='{x}'",
        f"y='{y}'",
    ]
    if enable is not None:
        parts.append(f"enable='{enable}'")
    parts.extend(
        [
            "box=1",
            f"boxcolor={boxcolor}@{opacity}",
            f"boxborderw={boxborderw}",
        ]
    )
    return ":".join(parts)


def _ordered_overlays(
    overlays: list[dict[str, Any]], trim_start_s: float
) -> list[tuple[dict[str, Any], float, float]]:
    ordered = sorted(
        enumerate(overlays),
        key=lambda item: (
            int(item[1].get("start_ms") or 0),
            0 if item[1].get("segment_index") is not None else 1,
            int(item[1].get("segment_index") or 0),
            item[0],
        ),
    )
    windows: list[tuple[dict[str, Any], float, float]] = []
    for _, overlay in ordered:
        text = overlay.get("text")
        if not isinstance(text, str) or not text:
            continue
        start_ms = int(overlay.get("start_ms") or 0)
        end_ms = int(overlay.get("end_ms") or 0)
        end_s = end_ms / 1000.0 - trim_start_s
        if end_s <= 0:
            continue
        start_s = max(0.0, start_ms / 1000.0 - trim_start_s)
        if end_s <= start_s:
            continue
        windows.append((overlay, start_s, end_s))
    return windows


def build_ffmpeg_command(
    *,
    source_path: str | Path,
    output_path: str | Path,
    settings: dict[str, Any],
    overlays: list[dict[str, Any]],
    font_path: str | Path,
    text_dir: str | Path,
    ffmpeg_bin: str = "ffmpeg",
    source_fps: float = DEFAULT_SOURCE_FPS,
    job_id: str = "",
    platform: str | None = None,
    has_audio: bool = True,
) -> list[str]:
    """Build the ffmpeg argv and write overlay/AI-label text files into text_dir."""
    width = int(settings["width"])
    height = int(settings["height"])
    fps = int(settings.get("fps") or 30)
    short_edge = min(width, height)
    fontfile = str(font_path)
    text_dir_path = Path(text_dir)
    text_dir_path.mkdir(parents=True, exist_ok=True)

    start_frame = settings.get("start_frame")
    end_frame = settings.get("end_frame")
    fps_source = source_fps if source_fps and source_fps > 0 else DEFAULT_SOURCE_FPS
    trim_active = start_frame is not None or end_frame is not None
    start_index = int(start_frame) if start_frame is not None else 0
    trim_start_s = start_index / fps_source if trim_active else 0.0

    filters: list[str] = []
    if trim_active:
        trim = f"trim=start_frame={start_index}"
        if end_frame is not None:
            trim += f":end_frame={int(end_frame)}"
        filters.append(trim)
        filters.append("setpts=PTS-STARTPTS")
    filters.append(f"fps={fps}")
    fit = settings.get("fit") or "cover"
    if fit == "contain":
        filters.extend(
            [
                f"scale={width}:{height}:force_original_aspect_ratio=decrease:flags=lanczos",
                f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black",
                "setsar=1",
            ]
        )
    else:
        filters.extend(
            [
                f"scale={width}:{height}:force_original_aspect_ratio=increase:flags=lanczos",
                f"crop={width}:{height}",
                "setsar=1",
            ]
        )

    if settings.get("burn_overlays", True):
        for index, (overlay, start_s, end_s) in enumerate(
            _ordered_overlays(overlays, trim_start_s)
        ):
            textfile = text_dir_path / f"overlay_{index:03d}.txt"
            textfile.write_text(str(overlay.get("text", "")), encoding="utf-8")
            font_size = int(overlay.get("font_size") or 48)
            fontsize = max(8, round(font_size * short_edge / 1080))
            anchor = str(overlay.get("anchor") or "bottom_center")
            try:
                x = float(overlay.get("x", 0.5))
                y = float(overlay.get("y", 0.88))
            except (TypeError, ValueError):
                x, y = 0.5, 0.88
            x_expr, y_expr = _anchor_xy(x, y, anchor)
            filters.append(
                _drawtext_filter(
                    fontfile=fontfile,
                    textfile=str(textfile),
                    fontsize=fontsize,
                    fontcolor=_safe_color(overlay.get("font_color"), _DEFAULT_FONT_COLOR),
                    boxcolor=_safe_color(
                        overlay.get("background_color"), _DEFAULT_BG_COLOR
                    ),
                    opacity=_format_opacity(overlay.get("background_opacity")),
                    boxborderw=max(4, fontsize // 4),
                    x=x_expr,
                    y=y_expr,
                    enable=f"between(t,{start_s:.3f},{end_s:.3f})",
                )
            )

    if settings.get("include_ai_label", True):
        label_text = str(settings.get("ai_label_text") or "").strip() or DEFAULT_AI_LABEL_TEXT
        label_file = text_dir_path / "ai_label.txt"
        label_file.write_text(label_text, encoding="utf-8")
        label_size = max(10, round(28 * short_edge / 1080))
        label_x, label_y = _anchor_xy(0.98, 0.96, "bottom_right")
        filters.append(
            _drawtext_filter(
                fontfile=fontfile,
                textfile=str(label_file),
                fontsize=label_size,
                fontcolor=_DEFAULT_FONT_COLOR,
                boxcolor=_DEFAULT_BG_COLOR,
                opacity=_format_opacity(0.55),
                boxborderw=max(4, label_size // 4),
                x=label_x,
                y=label_y,
            )
        )

    args = [ffmpeg_bin, "-y", "-i", str(source_path), "-map", "0:v:0"]
    if has_audio:
        args += ["-map", "0:a:0?"]
    else:
        args += ["-an"]
    args += ["-vf", ",".join(filters)]
    if trim_active and has_audio:
        audio_trim = f"atrim=start={_format_number(trim_start_s)}"
        if end_frame is not None:
            audio_trim += f":end={_format_number(int(end_frame) / fps_source)}"
        args += ["-af", f"{audio_trim},asetpts=PTS-STARTPTS"]
    args += ["-c:v", "libx264", "-preset", "medium", "-pix_fmt", "yuv420p"]
    bitrate = settings.get("video_bitrate_kbps")
    if bitrate:
        kbps = int(bitrate)
        args += ["-b:v", f"{kbps}k", "-maxrate", f"{kbps}k", "-bufsize", f"{2 * kbps}k"]
    else:
        args += ["-crf", "20"]
    if has_audio:
        args += ["-c:a", "aac", "-b:a", "192k", "-ar", "48000"]
    job_ref = str(job_id or "")
    comment = f"ai-short-drama render={job_ref} platform={platform or 'custom'} content={job_ref}"
    args += [
        "-r",
        str(fps),
        "-movflags",
        "+faststart",
        "-metadata",
        f"comment={comment}",
        str(output_path),
    ]
    return args


def _parse_rate(raw: Any) -> float | None:
    if not isinstance(raw, str) or not raw:
        return None
    try:
        if "/" in raw:
            numerator, _, denominator = raw.partition("/")
            den = float(denominator)
            if den == 0:
                return None
            rate = float(numerator) / den
        else:
            rate = float(raw)
    except ValueError:
        return None
    return rate if rate > 0 else None


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def probe_media(path: str | Path, ffprobe_bin: str = "ffprobe") -> MediaInfo:
    """Probe a media file via ffprobe; raises RenderPipelineError on failure."""
    args = [
        ffprobe_bin,
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(path),
    ]
    try:
        proc = subprocess.run(
            args, capture_output=True, text=True, errors="replace", timeout=30
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise RenderPipelineError("ffprobe failed to start", code="probe_failed") from exc
    if proc.returncode != 0:
        raise RenderPipelineError(
            f"ffprobe failed: {_tail_error(proc.stderr)}", code="probe_failed"
        )
    try:
        data = json.loads(proc.stdout)
    except (json.JSONDecodeError, TypeError) as exc:
        raise RenderPipelineError(
            "ffprobe returned invalid output", code="probe_failed"
        ) from exc
    if not isinstance(data, dict):
        raise RenderPipelineError("ffprobe returned invalid output", code="probe_failed")
    streams = data.get("streams")
    video = next(
        (
            stream
            for stream in (streams if isinstance(streams, list) else [])
            if isinstance(stream, dict) and stream.get("codec_type") == "video"
        ),
        None,
    )
    if video is None:
        raise RenderPipelineError("ffprobe found no video stream", code="probe_failed")
    width = int(_to_float(video.get("width"), 0))
    height = int(_to_float(video.get("height"), 0))
    if width <= 0 or height <= 0:
        raise RenderPipelineError("ffprobe found invalid dimensions", code="probe_failed")
    fps = (
        _parse_rate(video.get("avg_frame_rate"))
        or _parse_rate(video.get("r_frame_rate"))
        or DEFAULT_SOURCE_FPS
    )
    audio_streams = streams if isinstance(streams, list) else []
    has_audio = any(
        isinstance(stream, dict) and stream.get("codec_type") == "audio"
        for stream in audio_streams
    )
    raw_format = data.get("format")
    fmt: dict[str, Any] = raw_format if isinstance(raw_format, dict) else {}
    duration_s = _to_float(fmt.get("duration"), 0.0) or _to_float(
        video.get("duration"), 0.0
    )
    raw_size = fmt.get("size")
    if raw_size not in (None, ""):
        size_bytes = int(_to_float(raw_size, 0))
    else:
        try:
            size_bytes = Path(path).stat().st_size
        except OSError:
            size_bytes = 0
    return MediaInfo(
        width=width,
        height=height,
        duration_s=duration_s,
        fps=fps,
        has_audio=has_audio,
        size_bytes=size_bytes,
    )


def run_ffmpeg(args: list[str], timeout_s: float = 1800) -> None:
    """Run an ffmpeg command; raise RenderPipelineError with sanitized stderr on failure."""
    try:
        proc = subprocess.run(
            args, capture_output=True, text=True, errors="replace", timeout=timeout_s
        )
    except subprocess.TimeoutExpired as exc:
        raise RenderPipelineError(f"ffmpeg timed out after {timeout_s}s") from exc
    except OSError as exc:
        raise RenderPipelineError("ffmpeg could not be started") from exc
    if proc.returncode != 0:
        raise RenderPipelineError(f"ffmpeg failed: {_tail_error(proc.stderr)}")
