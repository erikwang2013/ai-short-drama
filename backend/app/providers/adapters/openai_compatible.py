# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""OpenAI-compatible chat completions adapter."""

from __future__ import annotations

import time
from decimal import Decimal
from typing import Any

import httpx

from app.providers.adapters._util import raise_for_probe_status
from app.providers.adapters.mock import _MockAdapter
from app.providers.base import ProviderError, ProviderResult, TextReq


class OpenAICompatibleAdapter(_MockAdapter):
    is_mock = False
    supported_kinds = {"llm"}

    def generate_text(self, req: TextReq) -> ProviderResult:
        secret = self.runtime.secret
        if not secret or not secret.strip():
            raise ProviderError("invalid", "missing credential", retryable=False)
        if not self.runtime.base_url:
            raise ProviderError("invalid", "missing base_url", retryable=False)

        messages: list[dict[str, str]] = []
        if req.system:
            messages.append({"role": "system", "content": req.system})
        messages.append({"role": "user", "content": req.prompt})
        # Route params (temperature/max_tokens/...) pass through; core fields win.
        body: dict[str, Any] = {
            **req.params,
            "model": self.runtime.model_key,
            "messages": messages,
        }
        url = f"{self.runtime.base_url.rstrip('/')}/chat/completions"
        headers = {"Authorization": f"Bearer {secret.strip()}"}
        started = time.monotonic()
        try:
            response = self.runtime.http.post(url, headers=headers, json=body)
        except httpx.RequestError as exc:
            raise ProviderError(
                "transient", f"upstream request failed: {exc}", retryable=True
            ) from exc
        duration_ms = int((time.monotonic() - started) * 1000)

        status = response.status_code
        if status in (401, 403):
            raise ProviderError("invalid", f"HTTP {status}", retryable=False)
        if status == 429 or status >= 500:
            raise ProviderError("transient", f"HTTP {status}", retryable=True)
        if status >= 300:
            raise ProviderError("invalid", f"HTTP {status}", retryable=False)

        try:
            data = response.json()
        except ValueError as exc:
            raise ProviderError("invalid", "invalid JSON response", retryable=False) from exc
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError(
                "invalid", "unexpected response shape", retryable=False
            ) from exc
        if not isinstance(content, str):
            raise ProviderError("invalid", "unexpected response shape", retryable=False)
        return ProviderResult(
            content=content,
            raw=data,
            duration_ms=duration_ms,
            cost_amount=Decimal("0"),
            meta={"model": self.runtime.model_key},
        )

    def ping(self) -> None:
        secret = self.runtime.secret
        if not secret or not secret.strip():
            raise ProviderError("invalid", "missing credential", retryable=False)
        if not self.runtime.base_url:
            raise ProviderError("invalid", "missing base_url", retryable=False)
        url = f"{self.runtime.base_url.rstrip('/')}/models"
        headers = {"Authorization": f"Bearer {secret.strip()}"}
        try:
            response = self.runtime.http.get(url, headers=headers)
        except httpx.RequestError as exc:
            raise ProviderError(
                "transient", f"upstream request failed: {exc}", retryable=True
            ) from exc
        raise_for_probe_status(response)
