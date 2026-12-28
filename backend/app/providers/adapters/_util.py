# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Shared HTTP error helpers for real provider adapters."""

from __future__ import annotations

from typing import Any

import httpx

from app.providers.base import ProviderError


def upstream_message(response: httpx.Response) -> str:
    """Render an upstream HTTP error, preferring the provider's JSON error.message."""
    try:
        body: Any = response.json()
    except ValueError:
        body = None
    if isinstance(body, dict):
        error = body.get("error")
        if isinstance(error, dict) and isinstance(error.get("message"), str):
            return f"HTTP {response.status_code}: {error['message']}"
        if isinstance(error, str) and error:
            return f"HTTP {response.status_code}: {error}"
        message = body.get("message")
        if isinstance(message, str) and message:
            return f"HTTP {response.status_code}: {message}"
    snippet = response.text.strip()[:200]
    if snippet:
        return f"HTTP {response.status_code}: {snippet}"
    return f"HTTP {response.status_code}"


def raise_for_generate_status(response: httpx.Response) -> None:
    status = response.status_code
    if status in (401, 403):
        raise ProviderError("invalid", f"HTTP {status}", retryable=False)
    if status == 429 or status >= 500:
        raise ProviderError("transient", f"HTTP {status}", retryable=True)
    if status >= 300:
        raise ProviderError("invalid", f"HTTP {status}", retryable=False)


def raise_for_probe_status(response: httpx.Response) -> None:
    status = response.status_code
    if status == 429 or status >= 500:
        raise ProviderError("transient", f"HTTP {status}", retryable=True)
    if status >= 300:
        raise ProviderError("invalid", upstream_message(response), retryable=False)
