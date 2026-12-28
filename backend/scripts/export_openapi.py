# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Export the FastAPI OpenAPI schema to docs/openapi.json as deterministic JSON."""

import json
import sys
from pathlib import Path


def main() -> None:
    backend_dir = Path(__file__).resolve().parents[1]
    if str(backend_dir) not in sys.path:
        sys.path.insert(0, str(backend_dir))

    from app.main import app

    schema = app.openapi()
    output_path = Path(__file__).resolve().parents[2] / "docs" / "openapi.json"
    payload = json.dumps(schema, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
    output_path.write_bytes(payload.encode("utf-8"))
    print(f"Wrote {output_path}")


if __name__ == "__main__":
    main()
