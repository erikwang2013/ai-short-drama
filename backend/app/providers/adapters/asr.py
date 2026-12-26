# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""OpenAI-compatible speech transcription (ASR) adapter."""

from __future__ import annotations

import json
import math
import time
from decimal import Decimal
from typing import Any

import httpx

from app.providers.adapters.mock import _MockAdapter
from app.providers.base import AsrReq, ProviderError, ProviderResult


class OpenAICompatibleAsrAdapter(_MockAdapter):
    is_mock = False
    supported_kinds = {"asr"}

    def _safe(self, message: str) -> str:
        secret = self.runtime.secret
        if not secret:
            return message
        stripped = secret.strip()
        if stripped and stripped != secret:
            message = message.replace(stripped, "[redacted]")
        return message.replace(secret, "[redacted]")

    def transcribe(self, req: AsrReq) -> ProviderResult:
        secret = self.runtime.secret
        if not secret or not secret.strip():
            raise ProviderError("invalid", "missing credential", retryable=False)
        if not self.runtime.base_url:
            raise ProviderError("invalid", "missing base_url", retryable=False)

        url = f"{self.runtime.base_url.rstrip('/')}/audio/transcriptions"
        content_type = str(self.runtime.config.get("audio_content_type") or "audio/wav")
        data: dict[str, str] = {
            "model": self.runtime.model_key,
            "response_format": "verbose_json",
        }
        if req.language:
            data["language"] = req.language
        if req.prompt:
            data["prompt"] = req.prompt
        files = {"file": (req.filename, req.audio, content_type)}
        headers = {"Authorization": f"Bearer {secret.strip()}"}
        started = time.monotonic()
        try:
            response = self.runtime.http.post(
                url, headers=headers, data=data, files=files
            )
        except httpx.RequestError as exc:
            raise ProviderError(
                "transient",
                self._safe(f"upstream request failed: {exc}"),
                retryable=True,
            ) from exc
        duration_ms = int((time.monotonic() - started) * 1000)

        status = response.status_code
        if status == 429 or status >= 500:
            raise ProviderError("transient", f"HTTP {status}", retryable=True)
        if status >= 300:
            raise ProviderError("invalid", f"HTTP {status}", retryable=False)

        try:
            payload = response.json()
        except ValueError as exc:
            raise ProviderError(
                "invalid", "invalid JSON response", retryable=False
            ) from exc
        if not isinstance(payload, dict):
            raise ProviderError("invalid", "unexpected response shape", retryable=False)
        segments = self._parse_segments(payload, req)
        language = payload.get("language")
        if not isinstance(language, str) or not language.strip():
            language = req.language
        out: dict[str, Any] = {"segments": segments}
        if language:
            out["language"] = language
        content = json.dumps(out, ensure_ascii=False, sort_keys=True)
        raw = {
            "provider": self.runtime.provider_code,
            "model": self.runtime.model_key,
            "segment_count": len(segments),
            "language": language,
        }
        return ProviderResult(
            content=content,
            raw=raw,
            duration_ms=duration_ms,
            cost_amount=Decimal("0"),
            meta={"model": self.runtime.model_key},
        )

    def _parse_segments(self, payload: dict[str, Any], req: AsrReq) -> list[dict[str, Any]]:
        raw_segments = payload.get("segments")
        if raw_segments is not None:
            if not isinstance(raw_segments, list):
                raise ProviderError(
                    "invalid", "unexpected response shape", retryable=False
                )
            segments: list[dict[str, Any]] = []
            for item in raw_segments:
                if not isinstance(item, dict):
                    raise ProviderError(
                        "invalid", "unexpected response shape", retryable=False
                    )
                start = item.get("start")
                end = item.get("end")
                text = item.get("text")
                if (
                    isinstance(start, bool)
                    or isinstance(end, bool)
                    or not isinstance(start, (int, float))
                    or not isinstance(end, (int, float))
                    or not math.isfinite(float(start))
                    or not math.isfinite(float(end))
                    or not isinstance(text, str)
                    or start < 0
                    or end <= start
                ):
                    raise ProviderError(
                        "invalid", "unexpected response shape", retryable=False
                    )
                segment: dict[str, Any] = {
                    "start_ms": int(round(float(start) * 1000)),
                    "end_ms": int(round(float(end) * 1000)),
                    "text": text,
                }
                confidence = item.get("confidence")
                if (
                    not isinstance(confidence, bool)
                    and isinstance(confidence, (int, float))
                    and 0 <= confidence <= 1
                ):
                    segment["confidence"] = confidence
                segments.append(segment)
            return segments
        text = payload.get("text")
        if isinstance(text, str):
            duration_ms = (
                int(round(req.duration_s * 1000))
                if req.duration_s and req.duration_s > 0
                else 1000
            )
            return [{"start_ms": 0, "end_ms": duration_ms, "text": text}]
        raise ProviderError("invalid", "unexpected response shape", retryable=False)
