# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Video export platform/preset and render job endpoints (mounted under /api/v1)."""

from fastapi import APIRouter

router = APIRouter(tags=["render"])
