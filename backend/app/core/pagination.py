# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Opaque cursor pagination helpers for (created_at, id) keysets."""

import base64
import binascii
import json
import uuid
from datetime import datetime, timezone

from app.core.errors import AppError


def _invalid_cursor() -> AppError:
    return AppError("INVALID_CURSOR", "Invalid cursor", 400)


def encode_cursor(dt: datetime, id: uuid.UUID) -> str:
    aware = dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    payload = json.dumps(
        {"t": aware.astimezone(timezone.utc).isoformat(), "i": str(id)},
        separators=(",", ":"),
    ).encode()
    return base64.urlsafe_b64encode(payload).decode().rstrip("=")


def decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    if not isinstance(cursor, str) or not cursor:
        raise _invalid_cursor()
    try:
        raw = base64.b64decode(
            cursor + "=" * (-len(cursor) % 4), altchars=b"-_", validate=True
        )
        data = json.loads(raw)
        dt = datetime.fromisoformat(data["t"])
        item_id = uuid.UUID(data["i"])
    except (
        AttributeError,
        binascii.Error,
        KeyError,
        TypeError,
        UnicodeDecodeError,
        ValueError,
    ) as exc:
        raise _invalid_cursor() from exc
    if dt.tzinfo is None:
        raise _invalid_cursor()
    return dt.astimezone(timezone.utc), item_id
