# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Create the S3 bucket and optional anonymous read policy for the media gateway.

Run: cd backend && uv run python scripts/init_storage.py [--no-public-read]
Works with MinIO or any S3-compatible store (e.g. erikwang2013/oss) via S3_* env.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parents[1]


def init_storage(public_read: bool = True) -> dict[str, Any]:
    """Ensure the configured bucket exists; idempotent, returns a result summary."""
    if str(BACKEND_DIR) not in sys.path:
        sys.path.insert(0, str(BACKEND_DIR))
    from app.core.config import get_settings
    from app.core.storage import get_storage

    settings = get_settings()
    created = get_storage().ensure_bucket(public_read=public_read)
    return {
        "bucket": settings.S3_BUCKET,
        "endpoint": settings.S3_ENDPOINT,
        "created": created,
        "exists": not created,
        "public_read": public_read,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--no-public-read",
        action="store_true",
        help="skip the anonymous s3:GetObject bucket policy",
    )
    args = parser.parse_args(argv)
    try:
        result = init_storage(public_read=not args.no_public_read)
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps({"ok": True, **result}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
