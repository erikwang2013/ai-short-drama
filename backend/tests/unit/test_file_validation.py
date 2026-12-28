# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Unit tests for untrusted upload validation helpers (A2)."""

from __future__ import annotations

import gzip
import io
import logging
import socketserver
import struct
import threading
import zipfile
import zlib
from types import SimpleNamespace
from typing import Any

import pytest
from PIL import Image
from PIL.PngImagePlugin import PngInfo

from app.core.file_validation import (
    ClamAVScanner,
    MediaValidationError,
    VirusScanResult,
    get_virus_scanner,
    sanitize_image,
    validate_media,
)


def _png(size: tuple[int, int] = (8, 8), text: str | None = None) -> bytes:
    buf = io.BytesIO()
    info = PngInfo()
    if text is not None:
        info.add_text("Author", text)
    Image.new("RGB", size, (12, 34, 56)).save(buf, "PNG", pnginfo=info)
    return buf.getvalue()


def _jpeg_with_exif(secret: str = "secret-location") -> bytes:
    buf = io.BytesIO()
    exif = Image.Exif()
    exif[0x010E] = secret
    Image.new("RGB", (16, 12), (200, 30, 40)).save(buf, "JPEG", exif=exif, quality=90)
    return buf.getvalue()


def _oversized_png(width: int, height: int) -> bytes:
    """Patch a tiny valid PNG's IHDR so Pillow sees huge dimensions without huge data."""
    data = bytearray(_png(size=(2, 2)))
    struct.pack_into(">II", data, 16, width, height)
    crc = zlib.crc32(bytes(data[12:29])) & 0xFFFFFFFF
    struct.pack_into(">I", data, 29, crc)
    return bytes(data)


def _zip_bytes() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr("a.txt", "hello")
    return buf.getvalue()


def test_validate_accepts_png_declared_jpeg_and_returns_actual() -> None:
    assert validate_media(_png(), declared="image/jpeg", purpose="cover") == "image/png"
    pdf = b"%PDF-1.4\n%%EOF\n"
    assert validate_media(pdf, declared="application/pdf", purpose="license_doc") == (
        "application/pdf"
    )


@pytest.mark.parametrize("declared", ["text/plain", "text/html", "image/svg+xml"])
def test_validate_rejects_dangerous_declared_type_even_for_png_bytes(declared: str) -> None:
    with pytest.raises(MediaValidationError) as exc:
        validate_media(_png(), declared=declared, purpose="other")
    assert exc.value.code == "type_not_allowed"


@pytest.mark.parametrize(
    "payload",
    [
        b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
        b"<html><body>not an image</body></html>",
        _zip_bytes(),
        gzip.compress(b"hello"),
        b"\x00\x01\x02\x03",
        b"",
    ],
)
def test_validate_rejects_disguised_svg_html_archive_and_unknown(payload: bytes) -> None:
    with pytest.raises(MediaValidationError) as exc:
        validate_media(payload, declared="image/png", purpose="asset_ref")
    assert exc.value.code == "type_not_allowed"


def test_validate_rejects_allowed_type_not_in_purpose_whitelist() -> None:
    pdf = b"%PDF-1.4\n%%EOF\n"
    with pytest.raises(MediaValidationError) as exc:
        validate_media(pdf, declared="image/png", purpose="cover")
    assert exc.value.code == "type_mismatch"
    with pytest.raises(MediaValidationError) as exc:
        validate_media(pdf, declared="application/pdf", purpose="cover")
    assert exc.value.code == "type_not_allowed"


@pytest.mark.parametrize(("width", "height"), [(8000, 8000), (20000, 20000)])
def test_sanitize_image_rejects_oversized_pixels(width: int, height: int) -> None:
    data = _oversized_png(width, height)
    assert validate_media(data, declared="image/png", purpose="asset_ref") == "image/png"
    with pytest.raises(MediaValidationError) as exc:
        sanitize_image(data, "image/png")
    assert exc.value.code == "decompression_bomb"


def test_sanitize_image_rejects_corrupt_png() -> None:
    truncated = _png()[:-12]
    with pytest.raises(MediaValidationError) as exc:
        sanitize_image(truncated, "image/png")
    assert exc.value.code == "invalid_image"


def test_sanitize_image_strips_jpeg_exif() -> None:
    source = _jpeg_with_exif("secret-location")
    assert dict(Image.open(io.BytesIO(source)).getexif()) == {0x010E: "secret-location"}

    cleaned = sanitize_image(source, "image/jpeg")
    assert cleaned != source
    image = Image.open(io.BytesIO(cleaned))
    assert image.format == "JPEG" and image.size == (16, 12)
    assert dict(image.getexif()) == {}
    assert b"secret-location" not in cleaned


def test_sanitize_image_strips_png_metadata() -> None:
    source = _png(text="secret-location")
    assert "Author" in Image.open(io.BytesIO(source)).info

    cleaned = sanitize_image(source, "image/png")
    image = Image.open(io.BytesIO(cleaned))
    assert image.format == "PNG" and image.size == (8, 8)
    assert "Author" not in image.info
    assert b"secret-location" not in cleaned


def test_sanitize_image_supports_webp() -> None:
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), (1, 2, 3)).save(buf, "WEBP")
    cleaned = sanitize_image(buf.getvalue(), "image/webp")
    assert Image.open(io.BytesIO(cleaned)).format == "WEBP"


class _ClamdHandler(socketserver.BaseRequestHandler):
    response = b"stream: OK\x00"
    received = bytearray()

    def handle(self) -> None:
        buf = b""
        while b"\x00" not in buf:
            chunk = self.request.recv(1024)
            if not chunk:
                return
            buf += chunk
        _command, rest = buf.split(b"\x00", 1)
        data = bytearray(rest)
        while True:
            while len(data) < 4:
                more = self.request.recv(4096)
                if not more:
                    return
                data += more
            size = struct.unpack("!I", bytes(data[:4]))[0]
            del data[:4]
            if size == 0:
                break
            while len(data) < size:
                more = self.request.recv(4096)
                if not more:
                    return
                data += more
            type(self).received += data[:size]
            del data[:size]
        self.request.sendall(type(self).response)


def test_clamav_scanner_instream_roundtrip() -> None:
    _ClamdHandler.received = bytearray()
    _ClamdHandler.response = b"stream: OK\x00"
    with socketserver.ThreadingTCPServer(("127.0.0.1", 0), _ClamdHandler) as server:
        port = int(server.server_address[1])
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            scanner = ClamAVScanner(host="127.0.0.1", port=port, timeout_s=2)
            payload = b"hello world" * 100
            assert scanner.scan(payload) == VirusScanResult(infected=False, signature=None)
            assert bytes(_ClamdHandler.received) == payload

            _ClamdHandler.response = b"stream: Eicar-Test-Signature FOUND\x00"
            result = scanner.scan(b"bad")
            assert result.infected is True
            assert result.signature == "Eicar-Test-Signature"
        finally:
            server.shutdown()
            thread.join(timeout=2)


def test_get_virus_scanner_disabled_logs_and_enabled_returns_clamav(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    import app.core.file_validation as file_validation

    disabled: Any = SimpleNamespace(
        CLAMAV_ENABLED=False, CLAMAV_HOST="clamav", CLAMAV_PORT=3310
    )
    monkeypatch.setattr(file_validation, "get_settings", lambda: disabled)
    with caplog.at_level(logging.WARNING):
        assert get_virus_scanner() is None
    assert any("clamav" in record.message.lower() for record in caplog.records)

    enabled: Any = SimpleNamespace(
        CLAMAV_ENABLED=True, CLAMAV_HOST="clamav", CLAMAV_PORT=3310
    )
    monkeypatch.setattr(file_validation, "get_settings", lambda: enabled)
    scanner = get_virus_scanner()
    assert isinstance(scanner, ClamAVScanner)
    assert (scanner.host, scanner.port) == ("clamav", 3310)
