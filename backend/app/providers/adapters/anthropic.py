# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Anthropic Messages API adapter."""

from __future__ import annotations

import time
from decimal import Decimal
from typing import Any
from urllib.parse import urlsplit

import httpx

from app.providers.adapters._util import (
    raise_for_generate_status,
    raise_for_probe_status,
)
from app.providers.adapters.mock import _MockAdapter
from app.providers.base import ProviderError, ProviderResult, TextReq

_ALLOWED_PARAMS = (
    "temperature",
    "top_p",
    "top_k",
    "stop_sequences",
    "metadata",
    "tools",
    "tool_choice",
)
_DEFAULT_VERSION = "2023-06-01"


def _api_base(base_url: str) -> str:
    base = base_url.rstrip("/")
    if urlsplit(base).path.rstrip("/").endswith("/v1"):
        return base
    return f"{base}/v1"


class AnthropicAdapter(_MockAdapter):
    is_mock = False
    supported_kinds = {"llm"}

    def _headers(self) -> dict[str, str]:
        version = self.runtime.config.get("anthropic_version") or _DEFAULT_VERSION
        return {
            "x-api-key": (self.runtime.secret or "").strip(),
            "anthropic-version": str(version),
        }

    def _require_config(self) -> None:
        secret = self.runtime.secret
        if not secret or not secret.strip():
            raise ProviderError("invalid", "missing credential", retryable=False)
        if not self.runtime.base_url:
            raise ProviderError("invalid", "missing base_url", retryable=False)

    def generate_text(self, req: TextReq) -> ProviderResult:
        self._require_config()
        body: dict[str, Any] = {
            "model": self.runtime.model_key,
            "max_tokens": req.params.get("max_tokens")
            or self.runtime.config.get("max_tokens", 4096),
            "messages": [{"role": "user", "content": req.prompt}],
        }
        if req.system:
            body["system"] = req.system
        for key in _ALLOWED_PARAMS:
            if key in req.params:
                body[key] = req.params[key]
        url = f"{_api_base(self.runtime.base_url or '')}/messages"
        started = time.monotonic()
        try:
            response = self.runtime.http.post(url, headers=self._headers(), json=body)
        except httpx.RequestError as exc:
            raise ProviderError(
                "transient", f"upstream request failed: {exc}", retryable=True
            ) from exc
        duration_ms = int((time.monotonic() - started) * 1000)
        raise_for_generate_status(response)

        try:
            data = response.json()
        except ValueError as exc:
            raise ProviderError(
                "invalid", "invalid JSON response", retryable=False
            ) from exc
        if not isinstance(data, dict):
            raise ProviderError("invalid", "unexpected response shape", retryable=False)
        stop_reason = data.get("stop_reason")
        if stop_reason == "refusal":
            raise ProviderError("content", "provider refused request", retryable=False)
        blocks = data.get("content")
        if not isinstance(blocks, list):
            raise ProviderError("invalid", "unexpected response shape", retryable=False)
        parts = [
            block["text"]
            for block in blocks
            if isinstance(block, dict)
            and block.get("type") == "text"
            and isinstance(block.get("text"), str)
        ]
        content = "".join(parts)
        if not content:
            if stop_reason == "safety":
                raise ProviderError("content", "provider safety stop", retryable=False)
            raise ProviderError("invalid", "unexpected response shape", retryable=False)
        model = data.get("model")
        usage = data.get("usage")
        return ProviderResult(
            content=content,
            raw=data,
            duration_ms=duration_ms,
            cost_amount=Decimal("0"),
            meta={
                "model": model if isinstance(model, str) else self.runtime.model_key,
                "usage": usage if isinstance(usage, dict) else {},
            },
        )

    def ping(self) -> None:
        self._require_config()
        url = f"{_api_base(self.runtime.base_url or '')}/models"
        try:
            response = self.runtime.http.get(url, headers=self._headers())
        except httpx.RequestError as exc:
            raise ProviderError(
                "transient", f"upstream request failed: {exc}", retryable=True
            ) from exc
        raise_for_probe_status(response)
