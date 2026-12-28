# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Validation and sanitization for untrusted uploads: magic bytes, images, ClamAV."""

from __future__ import annotations

import io
import logging
import socket
import struct
import warnings
from typing import NamedTuple, Protocol

import magic
from PIL import Image, ImageOps

from app.core.config import get_settings

logger = logging.getLogger(__name__)

VIDEO_CONTENT_TYPES = frozenset({"video/mp4", "video/quicktime", "video/webm"})
ALLOWED_MEDIA_TYPES = frozenset(
    {"image/png", "image/jpeg", "image/webp", "application/pdf", *VIDEO_CONTENT_TYPES}
)
IMAGE_CONTENT_TYPES = frozenset({"image/png", "image/jpeg", "image/webp"})
# Single source for allowed upload media types per purpose; shared by presign and scan.
PURPOSE_MEDIA_TYPES: dict[str, frozenset[str]] = {
    "asset_ref": frozenset({"image/png", "image/jpeg", "image/webp"}),
    "license_doc": frozenset({"application/pdf", "image/png", "image/jpeg"}),
    "cover": frozenset({"image/png", "image/jpeg", "image/webp"}),
    "other": frozenset({"image/png", "image/jpeg", "image/webp", "application/pdf"}),
    "video": VIDEO_CONTENT_TYPES,
}
CONTENT_TYPE_EXT: dict[str, str] = {
    "image/png": "png",
    "image/jpeg": "jpg",
    "image/webp": "webp",
    "application/pdf": "pdf",
    "video/mp4": "mp4",
    "video/quicktime": "mov",
    "video/webm": "webm",
}
MAX_IMAGE_PIXELS = 40_000_000
_MAGIC_PROBE_BYTES = 8192
_FORMAT_BY_TYPE = {"image/png": "PNG", "image/jpeg": "JPEG", "image/webp": "WEBP"}
_MIME_ALIASES = {"image/x-png": "image/png", "image/jpg": "image/jpeg"}


class MediaValidationError(ValueError):
    """Stable rejection reason code for invalid upload bytes."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def detect_mime(data: bytes) -> str:
    mime = str(magic.from_buffer(data[:_MAGIC_PROBE_BYTES], mime=True))
    return _MIME_ALIASES.get(mime, mime)


def validate_media(data: bytes, *, declared: str, purpose: str) -> str:
    """Return the actual MIME type or raise MediaValidationError with a reason code.

    Rules:
    - declared content_type must be in the purpose whitelist, else type_not_allowed;
    - detected bytes must be an allowed media type, else type_not_allowed;
    - detected type must be allowed for the purpose, else type_mismatch;
    - a declared/detected mismatch between two allowed types for the purpose is
      correctable: callers should store the returned actual type.
    """
    declared_type = declared.strip().lower()
    allowed = PURPOSE_MEDIA_TYPES.get(purpose, frozenset())
    if declared_type not in allowed:
        raise MediaValidationError("type_not_allowed")
    actual = detect_mime(data)
    if actual not in ALLOWED_MEDIA_TYPES:
        raise MediaValidationError("type_not_allowed")
    if actual not in allowed:
        raise MediaValidationError("type_mismatch")
    return actual


def sanitize_image(data: bytes, content_type: str) -> bytes:
    """Validate with Pillow and re-encode from pixels, stripping all metadata (EXIF)."""
    fmt = _FORMAT_BY_TYPE.get(content_type)
    if fmt is None:
        raise MediaValidationError("type_not_allowed")
    try:
        with warnings.catch_warnings():
            # Pixel cap is enforced explicitly below; avoid Pillow's warning noise.
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as probe:
                _check_pixels(probe)
                probe.verify()
            image = Image.open(io.BytesIO(data))
            with image:
                _check_pixels(image)
                image.load()
                return _reencode_without_metadata(image, fmt)
    except MediaValidationError:
        raise
    except Image.DecompressionBombError as exc:
        raise MediaValidationError("decompression_bomb") from exc
    except (OSError, SyntaxError, ValueError) as exc:
        raise MediaValidationError("invalid_image") from exc


def _check_pixels(image: Image.Image) -> None:
    width, height = image.size
    if width <= 0 or height <= 0 or width * height > MAX_IMAGE_PIXELS:
        raise MediaValidationError("decompression_bomb")


def _reencode_without_metadata(image: Image.Image, fmt: str) -> bytes:
    image.seek(0)
    # Apply EXIF orientation before the EXIF block is discarded.
    transposed = ImageOps.exif_transpose(image)
    mode = transposed.mode
    if fmt == "JPEG" and mode not in ("L", "RGB"):
        mode = "RGB"
    elif fmt == "WEBP" and mode not in ("RGB", "RGBA"):
        mode = "RGBA" if "A" in mode else "RGB"
    elif fmt == "PNG" and mode == "P":
        mode = "RGBA" if "transparency" in transposed.info else "RGB"
    elif fmt == "PNG" and mode not in ("1", "L", "LA", "RGB", "RGBA", "I", "I;16"):
        mode = "RGBA" if "A" in mode else "RGB"
    source = transposed if transposed.mode == mode else transposed.convert(mode)
    # Fresh pixel-only image: drops EXIF, ICC profile, text chunks and other metadata.
    clean = Image.new(source.mode, source.size)
    clean.paste(source)
    out = io.BytesIO()
    if fmt == "JPEG":
        clean.save(out, format="JPEG", quality=90)
    elif fmt == "WEBP":
        clean.save(out, format="WEBP", quality=90)
    else:
        clean.save(out, format="PNG")
    return out.getvalue()


class VirusScanResult(NamedTuple):
    infected: bool
    signature: str | None = None


class VirusScanner(Protocol):
    def scan(self, data: bytes) -> VirusScanResult: ...


class VirusScanError(RuntimeError):
    """clamd returned an error or unexpected response."""


def parse_clamd_response(response: bytes) -> VirusScanResult:
    text = response.decode("utf-8", "replace").strip().rstrip("\x00").strip()
    body = text.split(":", 1)[1].strip() if ":" in text else text
    if body == "OK":
        return VirusScanResult(infected=False, signature=None)
    if body.endswith("FOUND"):
        signature = body[: -len("FOUND")].strip()
        return VirusScanResult(infected=True, signature=signature or None)
    raise VirusScanError(text[:200])


class ClamAVScanner:
    """Minimal clamd TCP INSTREAM client (stdlib socket, no extra dependency)."""

    def __init__(self, host: str, port: int, timeout_s: float = 10.0) -> None:
        self.host = host
        self.port = port
        self.timeout_s = timeout_s
        self.chunk_size = 65536

    def scan(self, data: bytes) -> VirusScanResult:
        chunks: list[bytes] = []
        with socket.create_connection(
            (self.host, self.port), timeout=self.timeout_s
        ) as sock:
            sock.settimeout(self.timeout_s)
            sock.sendall(b"zINSTREAM\x00")
            for start in range(0, len(data), self.chunk_size):
                chunk = data[start : start + self.chunk_size]
                sock.sendall(struct.pack("!I", len(chunk)) + chunk)
            sock.sendall(struct.pack("!I", 0))
            while True:
                part = sock.recv(4096)
                if not part:
                    break
                chunks.append(part)
                if b"\x00" in part:
                    break
        return parse_clamd_response(b"".join(chunks))


def get_virus_scanner() -> VirusScanner | None:
    settings = get_settings()
    if not settings.CLAMAV_ENABLED:
        logger.warning("clamav disabled; skipping virus scan")
        return None
    return ClamAVScanner(host=settings.CLAMAV_HOST, port=settings.CLAMAV_PORT)
