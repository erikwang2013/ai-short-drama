# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Idempotent seed for default providers, models, global routes and prices.

Run: cd backend && DATABASE_URL=... uv run python scripts/seed_models.py
Upsert keys: provider.code; provider_model(provider_id, model_key);
model_route(tenant_id IS NULL, kind, purpose, provider_model_id);
model_price(provider_model_id, unit, unit_price, credit_rate, currency) effective now.
Seed only inserts a price row when its own current row is absent and never mutates
admin rows (other models, other priorities, future-dated price versions).
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

PROVIDERS: list[dict[str, Any]] = [
    {
        "code": "llm_default",
        "name": "默认文本模型",
        "adapter": "openai_compatible",
        "base_url": "https://llm.example.invalid/v1",
        "credential_ref": "env:LLM_API_KEY",
        "config": {"timeout_s": 120},
    },
    {
        "code": "image_default",
        "name": "默认图像模型",
        "adapter": "image_default",
        "base_url": "https://image.example.invalid",
        "credential_ref": "env:IMAGE_API_KEY",
        "config": {"timeout_s": 120},
    },
    {
        "code": "video_default",
        "name": "默认视频模型",
        "adapter": "video_default",
        "base_url": "https://video.example.invalid",
        "credential_ref": "env:VIDEO_API_KEY",
        "config": {"timeout_s": 60, "poll_interval_s": 8, "job_timeout_s": 1500},
    },
    {
        "code": "tts_default",
        "name": "默认语音模型",
        "adapter": "tts_default",
        "base_url": "https://tts.example.invalid",
        "credential_ref": "env:TTS_API_KEY",
        "config": {"timeout_s": 60},
    },
    {
        "code": "asr_default",
        "name": "默认语音识别模型",
        "adapter": "asr_mock",
        "base_url": "https://asr.example.invalid/v1",
        "credential_ref": "env:ASR_API_KEY",
        "config": {"timeout_s": 120},
    },
]

# (provider_code, model_key, display_name, kind, capabilities, defaults)
PROVIDER_MODELS: list[tuple[str, str, str, str, dict[str, Any], dict[str, Any]]] = [
    (
        "llm_default",
        "default-chat",
        "默认对话模型",
        "llm",
        {"structured_output": True},
        {},
    ),
    (
        "image_default",
        "default-image",
        "默认图像模型",
        "keyframe",
        {"max_ref_images": 4, "aspects": ["9:16", "16:9", "1:1"]},
        {"size": "1080x1920"},
    ),
    (
        "video_default",
        "default-video",
        "默认视频模型",
        "video",
        {"webhook": False, "max_duration_s": 10, "aspects": ["9:16"]},
        {"duration": 5},
    ),
    (
        "tts_default",
        "default-tts",
        "默认配音模型",
        "tts",
        {"max_chars": 2000},
        {},
    ),
    (
        "asr_default",
        "default-asr",
        "默认语音识别模型",
        "asr",
        {"languages": ["zh", "en"]},
        {},
    ),
]

# (kind, purpose, provider_code, model_key, params)
MODEL_ROUTES: list[tuple[str, str, str, str, dict[str, Any]]] = [
    ("llm", "script_structure", "llm_default", "default-chat", {}),
    ("llm", "storyboard", "llm_default", "default-chat", {}),
    (
        "keyframe",
        "character_sheet",
        "image_default",
        "default-image",
        {"size": "1024x1024"},
    ),
    (
        "keyframe",
        "scene_layout",
        "image_default",
        "default-image",
        {"size": "1080x1920"},
    ),
    (
        "keyframe",
        "main_shot",
        "image_default",
        "default-image",
        {"size": "1080x1920"},
    ),
    ("video", "main_shot", "video_default", "default-video", {"duration": 5}),
    ("tts", "voice", "tts_default", "default-tts", {}),
    ("asr", "captions", "asr_default", "default-asr", {}),
]

# (provider_code, model_key, unit, unit_price, credit_rate, currency)
MODEL_PRICES: list[tuple[str, str, str, Decimal, Decimal, str]] = [
    ("llm_default", "default-chat", "1k_tokens", Decimal("0.002"), Decimal("100"), "CNY"),
    ("image_default", "default-image", "image", Decimal("0.20"), Decimal("100"), "CNY"),
    ("video_default", "default-video", "second", Decimal("0.50"), Decimal("100"), "CNY"),
    ("tts_default", "default-tts", "1k_tokens", Decimal("0.02"), Decimal("100"), "CNY"),
    ("asr_default", "default-asr", "request", Decimal("0"), Decimal("0"), "CNY"),
]


def _seed(session: Any) -> dict[str, int]:
    from sqlalchemy import select

    import app.models  # noqa: F401  # register all tables so FK sorting resolves
    from app.modules.v1.generation.models import (
        ModelPrice,
        ModelRoute,
        Provider,
        ProviderModel,
    )

    now = datetime.now(timezone.utc)
    providers: dict[str, Provider] = {}
    for item in PROVIDERS:
        provider = session.scalar(
            select(Provider).where(Provider.code == item["code"])
        )
        if provider is None:
            provider = Provider(
                code=item["code"],
                name=item["name"],
                adapter=item["adapter"],
                base_url=item["base_url"],
                credential_ref=item["credential_ref"],
                config=dict(item["config"]),
                enabled=True,
            )
            session.add(provider)
        else:
            provider.name = item["name"]
            provider.adapter = item["adapter"]
            provider.base_url = item["base_url"]
            provider.credential_ref = item["credential_ref"]
            provider.config = dict(item["config"])
            provider.enabled = True
            provider.updated_at = now
        session.flush()
        providers[item["code"]] = provider

    models: dict[tuple[str, str], ProviderModel] = {}
    for pcode, model_key, display_name, kind, capabilities, defaults in PROVIDER_MODELS:
        provider = providers[pcode]
        pm = session.scalar(
            select(ProviderModel).where(
                ProviderModel.provider_id == provider.id,
                ProviderModel.model_key == model_key,
            )
        )
        if pm is None:
            pm = ProviderModel(
                provider_id=provider.id,
                model_key=model_key,
                display_name=display_name,
                kind=kind,
                capabilities=dict(capabilities),
                defaults=dict(defaults),
                enabled=True,
            )
            session.add(pm)
        else:
            pm.display_name = display_name
            pm.kind = kind
            pm.capabilities = dict(capabilities)
            pm.defaults = dict(defaults)
            pm.enabled = True
            pm.updated_at = now
        session.flush()
        models[(pcode, model_key)] = pm

    for kind, purpose, pcode, mkey, params in MODEL_ROUTES:
        pm = models[(pcode, mkey)]
        route = session.scalar(
            select(ModelRoute)
            .where(
                ModelRoute.tenant_id.is_(None),
                ModelRoute.kind == kind,
                ModelRoute.purpose == purpose,
                ModelRoute.provider_model_id == pm.id,
            )
            .order_by(
                ModelRoute.priority,
                ModelRoute.created_at,
                ModelRoute.id,
            )
            .limit(1)
        )
        if route is None:
            session.add(
                ModelRoute(
                    tenant_id=None,
                    kind=kind,
                    purpose=purpose,
                    provider_model_id=pm.id,
                    params=dict(params),
                    priority=100,
                    enabled=True,
                )
            )
        else:
            route.params = dict(params)
            route.priority = 100
            route.enabled = True
        session.flush()

    for pcode, mkey, unit, unit_price, credit_rate, currency in MODEL_PRICES:
        pm = models[(pcode, mkey)]
        existing = session.scalar(
            select(ModelPrice.id)
            .where(
                ModelPrice.provider_model_id == pm.id,
                ModelPrice.unit == unit,
                ModelPrice.unit_price == unit_price,
                ModelPrice.credit_rate == credit_rate,
                ModelPrice.currency == currency,
                ModelPrice.effective_from <= now,
            )
            .limit(1)
        )
        if existing is None:
            session.add(
                ModelPrice(
                    provider_model_id=pm.id,
                    unit=unit,
                    unit_price=unit_price,
                    credit_rate=credit_rate,
                    currency=currency,
                    effective_from=now - timedelta(days=1),
                )
            )
            session.flush()

    return {
        "providers": len(PROVIDERS),
        "provider_models": len(PROVIDER_MODELS),
        "model_routes": len(MODEL_ROUTES),
        "model_prices": len(MODEL_PRICES),
    }


def seed(session: Any | None = None) -> dict[str, int]:
    """Upsert seed rows; owns the transaction when no session is passed."""
    if session is not None:
        return _seed(session)
    from app.core.db import SessionLocal

    with SessionLocal() as own:
        counts = _seed(own)
        own.commit()
        return counts


def main() -> None:
    backend_dir = Path(__file__).resolve().parents[1]
    if str(backend_dir) not in sys.path:
        sys.path.insert(0, str(backend_dir))
    print(json.dumps(seed(), sort_keys=True))


if __name__ == "__main__":
    main()
