# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Google Gemini Generative Language API adapter."""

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

_PARAM_MAP = {
    "temperature": "temperature",
    "top_p": "topP",
    "topP": "topP",
    "top_k": "topK",
    "topK": "topK",
    "max_tokens": "maxOutputTokens",
    "max_output_tokens": "maxOutputTokens",
    "maxOutputTokens": "maxOutputTokens",
    "stop_sequences": "stopSequences",
    "stopSequences": "stopSequences",
    "candidate_count": "candidateCount",
    "candidateCount": "candidateCount",
    "presence_penalty": "presencePenalty",
    "frequency_penalty": "frequencyPenalty",
}
_BLOCK_FINISH_REASONS = {"SAFETY", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII", "RECITATION"}


def _api_base(base_url: str) -> str:
    base = base_url.rstrip("/")
    path = urlsplit(base).path.rstrip("/")
    if path.endswith("/v1beta") or path.endswith("/v1"):
        return base
    return f"{base}/v1beta"


class GeminiAdapter(_MockAdapter):
    is_mock = False
    supported_kinds = {"llm"}

    def _headers(self) -> dict[str, str]:
        return {"x-goog-api-key": (self.runtime.secret or "").strip()}

    def _require_config(self) -> None:
        secret = self.runtime.secret
        if not secret or not secret.strip():
            raise ProviderError("invalid", "missing credential", retryable=False)
        if not self.runtime.base_url:
            raise ProviderError("invalid", "missing base_url", retryable=False)

    def _generation_config(self, params: dict[str, Any]) -> dict[str, Any]:
        config: dict[str, Any] = {}
        supplied = params.get("generationConfig")
        if isinstance(supplied, dict):
            config.update(supplied)
        for key, value in params.items():
            if key == "generationConfig":
                continue
            if key in _PARAM_MAP:
                config[_PARAM_MAP[key]] = value
            elif "_" not in key:
                config[key] = value
        return config

    def generate_text(self, req: TextReq) -> ProviderResult:
        self._require_config()
        body: dict[str, Any] = {
            "contents": [{"role": "user", "parts": [{"text": req.prompt}]}],
        }
        if req.system:
            body["systemInstruction"] = {"parts": [{"text": req.system}]}
        generation_config = self._generation_config(req.params)
        if generation_config:
            body["generationConfig"] = generation_config
        base = _api_base(self.runtime.base_url or "")
        url = f"{base}/models/{self.runtime.model_key}:generateContent"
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
        feedback = data.get("promptFeedback")
        if isinstance(feedback, dict) and feedback.get("blockReason"):
            raise ProviderError(
                "content",
                f"prompt blocked: {feedback['blockReason']}",
                retryable=False,
            )
        candidates = data.get("candidates")
        if not isinstance(candidates, list) or not candidates:
            raise ProviderError("invalid", "unexpected response shape", retryable=False)
        candidate = candidates[0]
        if not isinstance(candidate, dict):
            raise ProviderError("invalid", "unexpected response shape", retryable=False)
        finish_reason = candidate.get("finishReason")
        if isinstance(finish_reason, str) and finish_reason in _BLOCK_FINISH_REASONS:
            raise ProviderError(
                "content", f"response blocked: {finish_reason}", retryable=False
            )
        content = candidate.get("content")
        parts = content.get("parts") if isinstance(content, dict) else None
        if not isinstance(parts, list):
            raise ProviderError("invalid", "unexpected response shape", retryable=False)
        text = "".join(
            part["text"]
            for part in parts
            if isinstance(part, dict) and isinstance(part.get("text"), str)
        )
        if not text:
            raise ProviderError("invalid", "unexpected response shape", retryable=False)
        usage = data.get("usageMetadata")
        return ProviderResult(
            content=text,
            raw=data,
            duration_ms=duration_ms,
            cost_amount=Decimal("0"),
            meta={
                "model": self.runtime.model_key,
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
