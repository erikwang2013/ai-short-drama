# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Integration tests for default model seed, catalog API and real adapter stubs."""

import json
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import ModuleType
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from route_test_support import _email, _headers, _login, _register
from sqlalchemy import text

from app.providers.base import ProviderError, ProviderRuntime, TextReq

PUBLIC_IP = "93.184.216.34"
SEED_PROVIDER_CODES = (
    "llm_default",
    "image_default",
    "video_default",
    "tts_default",
    "asr_default",
)
SEED_CODES_SQL = "('llm_default','image_default','video_default','tts_default','asr_default')"
CATALOG_KEYS = {
    "provider_code",
    "provider_name",
    "model_key",
    "display_name",
    "kind",
    "capabilities",
    "defaults",
    "unit_price",
    "credit_rate",
    "currency",
    "price_effective_from",
}


def _public_resolver(_host: str) -> list[str]:
    return [PUBLIC_IP]


def _cleanup_seed(app_db: ModuleType) -> None:
    with app_db.engine.begin() as conn:
        conn.execute(
            text(
                "DELETE FROM erik_provider WHERE code IN "
                f"{SEED_CODES_SQL} OR code LIKE 'm6-%'"
            )
        )


@pytest.fixture()
def seeded(app_db: ModuleType, route_client: TestClient) -> Iterator[None]:
    _cleanup_seed(app_db)
    try:
        yield
    finally:
        _cleanup_seed(app_db)


def _seed_counts(app_db: ModuleType) -> tuple[int, int, int, int]:
    def one(sql: str) -> int:
        with app_db.engine.connect() as conn:
            return int(conn.execute(text(sql)).scalar_one())

    return (
        one("SELECT count(*) FROM erik_provider"),
        one("SELECT count(*) FROM erik_provider_model"),
        one("SELECT count(*) FROM erik_model_route WHERE tenant_id IS NULL"),
        one("SELECT count(*) FROM erik_model_price"),
    )


def _auth_headers(client: TestClient) -> dict[str, str]:
    email = _email()
    _register(client, email)
    return _headers(_login(client, email))


def test_seed_models_is_idempotent_and_upserts(
    seeded: None, app_db: ModuleType
) -> None:
    from scripts.seed_models import seed

    first = seed()
    assert first == {
        "providers": 5,
        "provider_models": 5,
        "model_routes": 8,
        "model_prices": 5,
    }
    assert _seed_counts(app_db) == (5, 5, 8, 5)

    with app_db.engine.connect() as conn:
        providers = {
            row.code: row
            for row in conn.execute(
                text(
                    "SELECT code, name, adapter, base_url, credential_ref, config, enabled "
                    "FROM erik_provider ORDER BY code"
                )
            ).all()
        }
    assert set(providers) == set(SEED_PROVIDER_CODES)
    assert providers["llm_default"].adapter == "openai_compatible"
    assert providers["llm_default"].base_url == "https://llm.example.invalid/v1"
    assert providers["llm_default"].credential_ref == "env:LLM_API_KEY"
    assert providers["llm_default"].config == {"timeout_s": 120}
    assert providers["image_default"].adapter == "image_default"
    assert providers["image_default"].base_url == "https://image.example.invalid"
    assert providers["image_default"].credential_ref == "env:IMAGE_API_KEY"
    assert providers["video_default"].config == {
        "timeout_s": 60,
        "poll_interval_s": 8,
        "job_timeout_s": 1500,
    }
    assert providers["tts_default"].config == {"timeout_s": 60}
    assert providers["asr_default"].name == "默认语音识别模型"
    assert providers["asr_default"].adapter == "asr_mock"
    assert providers["asr_default"].base_url == "https://asr.example.invalid/v1"
    assert providers["asr_default"].credential_ref == "env:ASR_API_KEY"
    assert providers["asr_default"].config == {"timeout_s": 120}
    assert all(row.enabled for row in providers.values())

    with app_db.engine.connect() as conn:
        models = {
            row.model_key: row
            for row in conn.execute(
                text(
                    "SELECT pm.model_key, pm.display_name, pm.kind, pm.capabilities, "
                    "pm.defaults, pm.enabled FROM erik_provider_model pm"
                )
            ).all()
        }
    assert set(models) == {
        "default-chat",
        "default-image",
        "default-video",
        "default-tts",
        "default-asr",
    }
    assert models["default-chat"].kind == "llm"
    assert models["default-chat"].capabilities == {"structured_output": True}
    assert models["default-image"].kind == "keyframe"
    assert models["default-image"].capabilities == {
        "max_ref_images": 4,
        "aspects": ["9:16", "16:9", "1:1"],
    }
    assert models["default-image"].defaults == {"size": "1080x1920"}
    assert models["default-video"].capabilities == {
        "webhook": False,
        "max_duration_s": 10,
        "aspects": ["9:16"],
    }
    assert models["default-video"].defaults == {"duration": 5}
    assert models["default-tts"].capabilities == {"max_chars": 2000}
    assert models["default-asr"].display_name == "默认语音识别模型"
    assert models["default-asr"].kind == "asr"
    assert models["default-asr"].capabilities == {"languages": ["zh", "en"]}
    assert models["default-asr"].defaults == {}
    assert all(row.enabled for row in models.values())

    with app_db.engine.connect() as conn:
        routes = conn.execute(
            text(
                "SELECT r.kind, r.purpose, p.code AS provider_code, pm.model_key, r.params, "
                "r.priority, r.enabled FROM erik_model_route r "
                "JOIN erik_provider_model pm ON pm.id = r.provider_model_id "
                "JOIN erik_provider p ON p.id = pm.provider_id "
                "WHERE r.tenant_id IS NULL ORDER BY r.kind, r.purpose"
            )
        ).all()
    got_routes = [
        (r.kind, r.purpose, r.provider_code, r.model_key, r.params, r.priority, r.enabled)
        for r in routes
    ]
    assert got_routes == [
        ("asr", "captions", "asr_default", "default-asr", {}, 100, True),
        ("keyframe", "character_sheet", "image_default", "default-image",
         {"size": "1024x1024"}, 100, True),
        ("keyframe", "main_shot", "image_default", "default-image",
         {"size": "1080x1920"}, 100, True),
        ("keyframe", "scene_layout", "image_default", "default-image",
         {"size": "1080x1920"}, 100, True),
        ("llm", "script_structure", "llm_default", "default-chat", {}, 100, True),
        ("llm", "storyboard", "llm_default", "default-chat", {}, 100, True),
        ("tts", "voice", "tts_default", "default-tts", {}, 100, True),
        ("video", "main_shot", "video_default", "default-video",
         {"duration": 5}, 100, True),
    ]

    with app_db.engine.connect() as conn:
        prices = {
            row.model_key: row
            for row in conn.execute(
                text(
                    "SELECT pm.model_key, mp.unit, mp.unit_price, mp.credit_rate, "
                    "mp.currency, mp.effective_from FROM erik_model_price mp "
                    "JOIN erik_provider_model pm ON pm.id = mp.provider_model_id"
                )
            ).all()
        }
    assert {
        key: (
            row.unit,
            row.unit_price,
            row.credit_rate,
            row.currency,
        )
        for key, row in prices.items()
    } == {
        "default-chat": ("1k_tokens", Decimal("0.002000"), Decimal("100.000000"), "CNY"),
        "default-image": ("image", Decimal("0.200000"), Decimal("100.000000"), "CNY"),
        "default-video": ("second", Decimal("0.500000"), Decimal("100.000000"), "CNY"),
        "default-tts": ("1k_tokens", Decimal("0.020000"), Decimal("100.000000"), "CNY"),
        "default-asr": ("request", Decimal("0.000000"), Decimal("0.000000"), "CNY"),
    }
    now = datetime.now(timezone.utc)
    for row in prices.values():
        assert now - timedelta(days=2) < row.effective_from < now

    # Second run must be a no-op: same counts and unchanged effective_from.
    effective_before = {key: row.effective_from for key, row in prices.items()}
    second = seed()
    assert second == first
    assert _seed_counts(app_db) == (5, 5, 8, 5)
    with app_db.engine.connect() as conn:
        after = conn.execute(
            text(
                "SELECT pm.model_key, mp.effective_from FROM erik_model_price mp "
                "JOIN erik_provider_model pm ON pm.id = mp.provider_model_id"
            )
        ).all()
    assert {row.model_key: row.effective_from for row in after} == effective_before

    # Re-running restores seeded fields on existing rows.
    with app_db.engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE erik_provider SET name = 'tampered', enabled = false "
                "WHERE code = 'llm_default'"
            )
        )
        conn.execute(
            text(
                "UPDATE erik_provider_model SET display_name = 'tampered', enabled = false "
                "WHERE model_key = 'default-chat'"
            )
        )
    seed()
    assert _seed_counts(app_db) == (5, 5, 8, 5)
    with app_db.engine.connect() as conn:
        restored = conn.execute(
            text(
                "SELECT p.name AS provider_name, p.enabled AS provider_enabled, "
                "pm.display_name AS model_name, pm.enabled AS model_enabled "
                "FROM erik_provider p JOIN erik_provider_model pm ON pm.provider_id = p.id "
                "WHERE p.code = 'llm_default' AND pm.model_key = 'default-chat'"
            )
        ).one()
    assert restored.provider_name == "默认文本模型"
    assert restored.provider_enabled is True
    assert restored.model_name == "默认对话模型"
    assert restored.model_enabled is True


def test_seed_does_not_overwrite_admin_routes_or_future_prices(
    seeded: None, route_client: TestClient, app_db: ModuleType
) -> None:
    from scripts.seed_models import seed

    seed()
    with app_db.engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO erik_provider (code, name, adapter, config, enabled) "
                "VALUES ('m6-admin', 'Admin Provider', 'video_default', "
                "'{}'::jsonb, true)"
            )
        )
        conn.execute(
            text(
                "INSERT INTO erik_provider_model (provider_id, model_key, display_name, "
                "kind, enabled) SELECT id, 'admin-video', 'Admin Video', 'video', true "
                "FROM erik_provider WHERE code = 'm6-admin'"
            )
        )
        conn.execute(
            text(
                "INSERT INTO erik_model_route (tenant_id, kind, purpose, provider_model_id, "
                "params, priority, enabled) SELECT NULL, 'video', 'main_shot', pm.id, "
                "'{\"duration\": 8}'::jsonb, 5, true FROM erik_provider_model pm "
                "JOIN erik_provider p ON p.id = pm.provider_id "
                "WHERE p.code = 'm6-admin' AND pm.model_key = 'admin-video'"
            )
        )
        conn.execute(
            text(
                "INSERT INTO erik_model_price (provider_model_id, unit, unit_price, "
                "credit_rate, currency, effective_from) SELECT pm.id, 'second', 99, 7, "
                "'USD', now() + interval '1 day' FROM erik_provider_model pm "
                "JOIN erik_provider p ON p.id = pm.provider_id "
                "WHERE p.code = 'video_default' AND pm.model_key = 'default-video'"
            )
        )

    def admin_state() -> tuple[Any, Any]:
        with app_db.engine.connect() as conn:
            route = conn.execute(
                text(
                    "SELECT r.provider_model_id, r.params, r.priority, r.enabled "
                    "FROM erik_model_route r "
                    "JOIN erik_provider_model pm ON pm.id = r.provider_model_id "
                    "JOIN erik_provider p ON p.id = pm.provider_id WHERE r.tenant_id IS NULL "
                    "AND p.code = 'm6-admin'"
                )
            ).all()
            price = conn.execute(
                text(
                    "SELECT mp.id, mp.unit, mp.unit_price, mp.credit_rate, mp.currency, "
                    "mp.effective_from FROM erik_model_price mp "
                    "JOIN erik_provider_model pm ON pm.id = mp.provider_model_id "
                    "JOIN erik_provider p ON p.id = pm.provider_id "
                    "WHERE p.code = 'video_default' AND pm.model_key = 'default-video' "
                    "AND mp.effective_from > now()"
                )
            ).all()
        return route, price

    route_before, price_before = admin_state()
    assert len(route_before) == 1 and len(price_before) == 1
    assert route_before[0].priority == 5 and route_before[0].params == {"duration": 8}

    seed()
    seed()

    route_after, price_after = admin_state()
    assert route_after == route_before
    assert price_after == price_before

    headers = _auth_headers(route_client)
    video = route_client.get(
        "/api/v1/models/catalog", params={"kind": "video"}, headers=headers
    ).json()
    assert len(video) == 1
    assert video[0]["model_key"] == "default-video"
    assert Decimal(str(video[0]["unit_price"])) == Decimal("0.5")
    assert video[0]["currency"] == "CNY"

    with app_db.engine.connect() as conn:
        counts = conn.execute(
            text(
                "SELECT "
                "(SELECT count(*) FROM erik_provider WHERE code IN "
                " ('llm_default','image_default','video_default','tts_default','asr_default')), "
                "(SELECT count(*) FROM erik_provider_model pm JOIN erik_provider p "
                " ON p.id = pm.provider_id WHERE p.code IN "
                " ('llm_default','image_default','video_default','tts_default','asr_default')), "
                "(SELECT count(*) FROM erik_model_route r JOIN erik_provider_model pm "
                " ON pm.id = r.provider_model_id JOIN erik_provider p ON p.id = pm.provider_id "
                " WHERE r.tenant_id IS NULL AND p.code IN "
                " ('llm_default','image_default','video_default','tts_default','asr_default')), "
                "(SELECT count(*) FROM erik_model_price mp JOIN erik_provider_model pm "
                " ON pm.id = mp.provider_model_id JOIN erik_provider p ON p.id = pm.provider_id "
                " WHERE p.code IN ('llm_default','image_default','video_default','tts_default',"
                "'asr_default') AND mp.effective_from <= now())"
            )
        ).one()
        total_prices = conn.execute(text("SELECT count(*) FROM erik_model_price")).scalar_one()
        total_routes = conn.execute(
            text("SELECT count(*) FROM erik_model_route WHERE tenant_id IS NULL")
        ).scalar_one()
    assert tuple(counts) == (5, 5, 8, 5)
    assert total_routes == 9
    assert total_prices == 6
    with app_db.engine.connect() as conn:
        seed_prices = conn.execute(
            text(
                "SELECT pm.model_key, mp.unit, mp.unit_price, mp.credit_rate, mp.currency "
                "FROM erik_model_price mp "
                "JOIN erik_provider_model pm ON pm.id = mp.provider_model_id "
                "JOIN erik_provider p ON p.id = pm.provider_id "
                "WHERE p.code IN ('llm_default','image_default','video_default','tts_default',"
                "'asr_default') AND mp.effective_from <= now() ORDER BY pm.model_key"
            )
        ).all()
    assert [
        (row.model_key, row.unit, row.unit_price, row.credit_rate, row.currency)
        for row in seed_prices
    ] == [
        ("default-asr", "request", Decimal("0.000000"), Decimal("0.000000"), "CNY"),
        ("default-chat", "1k_tokens", Decimal("0.002000"), Decimal("100.000000"), "CNY"),
        ("default-image", "image", Decimal("0.200000"), Decimal("100.000000"), "CNY"),
        ("default-tts", "1k_tokens", Decimal("0.020000"), Decimal("100.000000"), "CNY"),
        ("default-video", "second", Decimal("0.500000"), Decimal("100.000000"), "CNY"),
    ]


def test_catalog_requires_auth_filters_kind_and_returns_price_fields(
    seeded: None, route_client: TestClient
) -> None:
    from scripts.seed_models import seed

    seed()
    unauth = route_client.get("/api/v1/models/catalog")
    assert unauth.status_code == 401
    assert unauth.json()["code"] == "UNAUTHORIZED"

    headers = _auth_headers(route_client)
    listed = route_client.get("/api/v1/models/catalog", headers=headers)
    assert listed.status_code == 200, listed.text
    items = listed.json()
    assert [(i["provider_code"], i["model_key"]) for i in items] == [
        ("asr_default", "default-asr"),
        ("image_default", "default-image"),
        ("llm_default", "default-chat"),
        ("tts_default", "default-tts"),
        ("video_default", "default-video"),
    ]

    video = route_client.get(
        "/api/v1/models/catalog", params={"kind": "video"}, headers=headers
    )
    assert video.status_code == 200, video.text
    body = video.json()
    assert len(body) == 1
    item = body[0]
    assert set(item) == CATALOG_KEYS
    assert item["provider_code"] == "video_default"
    assert item["provider_name"] == "默认视频模型"
    assert item["model_key"] == "default-video"
    assert item["display_name"] == "默认视频模型"
    assert item["kind"] == "video"
    assert item["capabilities"] == {
        "webhook": False,
        "max_duration_s": 10,
        "aspects": ["9:16"],
    }
    assert item["defaults"] == {"duration": 5}
    assert Decimal(str(item["unit_price"])) == Decimal("0.5")
    assert Decimal(str(item["credit_rate"])) == Decimal("100")
    assert item["currency"] == "CNY"
    effective = datetime.fromisoformat(item["price_effective_from"])
    now = datetime.now(timezone.utc)
    assert now - timedelta(days=2) < effective < now

    moderation = route_client.get(
        "/api/v1/models/catalog", params={"kind": "moderation"}, headers=headers
    )
    assert moderation.status_code == 200
    assert moderation.json() == []

    invalid = route_client.get(
        "/api/v1/models/catalog", params={"kind": "bogus"}, headers=headers
    )
    assert invalid.status_code == 422
    assert invalid.json()["code"] == "VALIDATION_ERROR"


def test_catalog_excludes_disabled_and_uses_only_current_prices(
    seeded: None, route_client: TestClient, app_db: ModuleType
) -> None:
    from scripts.seed_models import seed

    seed()
    headers = _auth_headers(route_client)
    base = route_client.get(
        "/api/v1/models/catalog", params={"kind": "video"}, headers=headers
    ).json()
    assert len(base) == 1
    seeded_effective = base[0]["price_effective_from"]
    with app_db.engine.connect() as conn:
        video_model_id = conn.execute(
            text(
                "SELECT pm.id FROM erik_provider_model pm "
                "JOIN erik_provider p ON p.id = pm.provider_id "
                "WHERE p.code = 'video_default' AND pm.model_key = 'default-video'"
            )
        ).scalar_one()

    with app_db.engine.begin() as conn:
        # Future price on a model that already has a current price must be ignored.
        conn.execute(
            text(
                "INSERT INTO erik_model_price (provider_model_id, unit, unit_price, credit_rate, "
                "currency, effective_from) VALUES (:pm, 'second', 99, 7, 'USD', "
                "now() + interval '1 day')"
            ),
            {"pm": video_model_id},
        )
        # A model with only a future price must not appear at all.
        conn.execute(
            text(
                "INSERT INTO erik_provider (code, name, adapter, config, enabled) "
                "VALUES ('m6-future', 'Future Provider', 'openai_compatible', "
                "'{}'::jsonb, true)"
            )
        )
        conn.execute(
            text(
                "INSERT INTO erik_provider_model (provider_id, model_key, display_name, kind, "
                "enabled) SELECT id, 'future-model', 'Future Model', 'llm', true "
                "FROM erik_provider WHERE code = 'm6-future'"
            )
        )
        conn.execute(
            text(
                "INSERT INTO erik_model_price (provider_model_id, unit, unit_price, credit_rate, "
                "currency, effective_from) SELECT pm.id, '1k_tokens', 9, 1, 'CNY', "
                "now() + interval '1 day' FROM erik_provider_model pm "
                "JOIN erik_provider p ON p.id = pm.provider_id WHERE p.code = 'm6-future'"
            )
        )
    after_future = route_client.get(
        "/api/v1/models/catalog", params={"kind": "video"}, headers=headers
    ).json()
    assert len(after_future) == 1
    assert Decimal(str(after_future[0]["unit_price"])) == Decimal("0.5")
    assert after_future[0]["currency"] == "CNY"
    assert after_future[0]["price_effective_from"] == seeded_effective
    llm_rows = route_client.get(
        "/api/v1/models/catalog", params={"kind": "llm"}, headers=headers
    ).json()
    assert [row["model_key"] for row in llm_rows] == ["default-chat"]

    with app_db.engine.begin() as conn:
        # A newer price that is already effective replaces the seed price.
        conn.execute(
            text(
                "INSERT INTO erik_model_price (provider_model_id, unit, unit_price, credit_rate, "
                "currency, effective_from) VALUES (:pm, 'second', 0.75, 120, 'CNY', "
                "now() - interval '1 hour')"
            ),
            {"pm": video_model_id},
        )
    newer = route_client.get(
        "/api/v1/models/catalog", params={"kind": "video"}, headers=headers
    ).json()
    assert len(newer) == 1
    assert Decimal(str(newer[0]["unit_price"])) == Decimal("0.75")
    assert Decimal(str(newer[0]["credit_rate"])) == Decimal("120")
    assert newer[0]["price_effective_from"] != seeded_effective

    with app_db.engine.begin() as conn:
        conn.execute(
            text("UPDATE erik_provider SET enabled = false WHERE code = 'image_default'")
        )
        conn.execute(
            text("UPDATE erik_provider_model SET enabled = false WHERE model_key = 'default-tts'")
        )
    remaining = route_client.get("/api/v1/models/catalog", headers=headers).json()
    assert [(row["provider_code"], row["model_key"]) for row in remaining] == [
        ("asr_default", "default-asr"),
        ("llm_default", "default-chat"),
        ("video_default", "default-video"),
    ]
    keyframes = route_client.get(
        "/api/v1/models/catalog", params={"kind": "keyframe"}, headers=headers
    ).json()
    assert keyframes == []


def _runtime(http: Any, *, secret: str | None = "sk-test-secret") -> ProviderRuntime:
    return ProviderRuntime(
        provider_code="llm_default",
        adapter="openai_compatible",
        base_url="https://llm.example.com/v1",
        config={},
        model_key="default-chat",
        secret=secret,
        http=http,
    )


@pytest.mark.parametrize("secret", [None, "", "   "])
def test_openai_compatible_missing_credential_makes_no_request(
    secret: str | None,
) -> None:
    from app.providers.adapters.openai_compatible import OpenAICompatibleAdapter
    from app.providers.http import SafeHttpClient

    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json={})

    with SafeHttpClient(
        resolver=_public_resolver, transport=httpx.MockTransport(handler)
    ) as http:
        adapter = OpenAICompatibleAdapter(_runtime(http, secret=secret))
        with pytest.raises(ProviderError) as exc:
            adapter.generate_text(TextReq(prompt="hi", params={}))
    assert exc.value.code == "invalid"
    assert exc.value.retryable is False
    assert "missing credential" in exc.value.message
    assert calls == []


def test_openai_compatible_generate_text_posts_openai_payload_and_parses() -> None:
    from app.providers.adapters.openai_compatible import OpenAICompatibleAdapter
    from app.providers.http import SafeHttpClient

    response_body = {
        "id": "cmpl-1",
        "model": "default-chat",
        "choices": [
            {
                "message": {"role": "assistant", "content": "hello world"},
                "finish_reason": "stop",
            }
        ],
        "usage": {"total_tokens": 12},
    }
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200, json=response_body)

    with SafeHttpClient(
        resolver=_public_resolver, transport=httpx.MockTransport(handler)
    ) as http:
        adapter = OpenAICompatibleAdapter(_runtime(http))
        result = adapter.generate_text(
            TextReq(
                prompt="say hi",
                system="be nice",
                params={"temperature": 0.2, "max_tokens": 64},
            )
        )
        second = adapter.generate_text(TextReq(prompt="no system", params={}))

    assert len(captured) == 2
    first = captured[0]
    assert first.method == "POST"
    assert first.url.path == "/v1/chat/completions"
    assert first.headers["authorization"] == "Bearer sk-test-secret"
    assert first.headers["host"] == "llm.example.com"
    sent = json.loads(first.content)
    assert sent["model"] == "default-chat"
    assert sent["messages"] == [
        {"role": "system", "content": "be nice"},
        {"role": "user", "content": "say hi"},
    ]
    assert sent["temperature"] == 0.2
    assert sent["max_tokens"] == 64
    assert result.content == "hello world"
    assert result.raw == response_body
    assert result.cost_amount == Decimal("0")
    assert isinstance(result.duration_ms, int) and result.duration_ms >= 0
    assert result.meta["model"] == "default-chat"

    second_sent = json.loads(captured[1].content)
    assert second_sent["messages"] == [{"role": "user", "content": "no system"}]
    assert second.content == "hello world"


@pytest.mark.parametrize(
    ("status", "code", "retryable"),
    [
        (400, "invalid", False),
        (401, "invalid", False),
        (403, "invalid", False),
        (429, "transient", True),
        (500, "transient", True),
        (503, "transient", True),
    ],
)
def test_openai_compatible_maps_http_errors(
    status: int, code: str, retryable: bool
) -> None:
    from app.providers.adapters.openai_compatible import OpenAICompatibleAdapter
    from app.providers.http import SafeHttpClient

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json={"error": {"message": "upstream failure"}})

    with SafeHttpClient(
        resolver=_public_resolver, transport=httpx.MockTransport(handler)
    ) as http:
        adapter = OpenAICompatibleAdapter(_runtime(http))
        with pytest.raises(ProviderError) as exc:
            adapter.generate_text(TextReq(prompt="hi", params={}))
    assert exc.value.code == code
    assert exc.value.retryable is retryable
    assert str(status) in exc.value.message


def test_openai_compatible_maps_transport_errors_to_transient() -> None:
    from app.providers.adapters.openai_compatible import OpenAICompatibleAdapter
    from app.providers.http import SafeHttpClient

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("timed out", request=request)

    with SafeHttpClient(
        resolver=_public_resolver, transport=httpx.MockTransport(handler)
    ) as http:
        adapter = OpenAICompatibleAdapter(_runtime(http))
        with pytest.raises(ProviderError) as exc:
            adapter.generate_text(TextReq(prompt="hi", params={}))
    assert exc.value.code == "transient"
    assert exc.value.retryable is True


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, content=b"not json"),
        httpx.Response(200, json={"choices": []}),
        httpx.Response(200, json={"choices": [{"message": {"content": None}}]}),
    ],
)
def test_openai_compatible_rejects_bad_response_shapes(response: httpx.Response) -> None:
    from app.providers.adapters.openai_compatible import OpenAICompatibleAdapter
    from app.providers.http import SafeHttpClient

    def handler(_request: httpx.Request) -> httpx.Response:
        return response

    with SafeHttpClient(
        resolver=_public_resolver, transport=httpx.MockTransport(handler)
    ) as http:
        adapter = OpenAICompatibleAdapter(_runtime(http))
        with pytest.raises(ProviderError) as exc:
            adapter.generate_text(TextReq(prompt="hi", params={}))
    assert exc.value.code == "invalid"
    assert exc.value.retryable is False


def test_registry_maps_real_adapter_stubs() -> None:
    from app.providers.adapters.defaults import (
        ImageDefaultAdapter,
        TtsDefaultAdapter,
        VideoDefaultAdapter,
    )
    from app.providers.adapters.mock import (
        MockImageAdapter,
        MockTtsAdapter,
        MockVideoAdapter,
    )
    from app.providers.adapters.openai_compatible import OpenAICompatibleAdapter
    from app.providers.registry import get_adapter_class

    assert get_adapter_class("openai_compatible") is OpenAICompatibleAdapter
    assert get_adapter_class("image_default") is ImageDefaultAdapter
    assert get_adapter_class("video_default") is VideoDefaultAdapter
    assert get_adapter_class("tts_default") is TtsDefaultAdapter
    assert OpenAICompatibleAdapter.supported_kinds == {"llm"}
    assert issubclass(ImageDefaultAdapter, MockImageAdapter)
    assert issubclass(VideoDefaultAdapter, MockVideoAdapter)
    assert issubclass(TtsDefaultAdapter, MockTtsAdapter)
    assert ImageDefaultAdapter.supported_kinds == {"keyframe"}
    assert VideoDefaultAdapter.supported_kinds == {"video"}
    assert TtsDefaultAdapter.supported_kinds == {"tts"}
