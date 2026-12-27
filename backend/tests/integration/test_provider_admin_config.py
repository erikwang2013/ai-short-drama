# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Integration tests for provider presets and admin base_url/credential probe flow."""

import base64
import os
import uuid
from collections.abc import Iterator
from types import ModuleType
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from redis import Redis
from sqlalchemy import text

from app.core.config import get_settings
from app.main import create_app
from app.providers.http import SafeHttpClient
from app.providers.registry import ADAPTERS

REDIS_DB15 = "redis://127.0.0.1:6379/15"
TEST_EMAIL_DOMAIN = "@example.test"
PASSWORD = "CorrectHorse!1"
ADMIN_EMAIL = "platform-admin@example.test"
PROVIDER_CODE_PREFIX = "v12llm-"
ENC_KEY = base64.b64encode(bytes(range(32))).decode("ascii")
PUBLIC_IP = "93.184.216.34"
MASKED_FIELDS = {"id", "name", "status", "provider_id", "last4"}
INTERNATIONAL_PRESETS = {"openai", "anthropic", "gemini"}
DOMESTIC_PRESETS = {
    "deepseek",
    "qwen",
    "zhipu",
    "moonshot",
    "doubao",
    "minimax",
    "baidu",
}

ENV = {
    "APP_ENV": "test",
    "REDIS_URL": REDIS_DB15,
    "RABBITMQ_URL": "amqp://guest:guest@127.0.0.1:5672//",
    "S3_ENDPOINT": "http://127.0.0.1:9000",
    "S3_ACCESS_KEY": "test",
    "S3_SECRET_KEY": "test",
    "S3_BUCKET": "media",
    "MEDIA_SIGN_SECRET": "test-sign-secret",
    "JWT_SECRET": "test-jwt-secret-0123456789abcdef0123456789abcdef",
    "APP_BASE_URL": "https://drama.example.test",
    "PLATFORM_ADMIN_EMAILS": ADMIN_EMAIL,
    "PLATFORM_ADMIN_BOOTSTRAP_TOKEN": "test-admin-bootstrap-token",
    "CREDENTIAL_ENC_KEY": ENC_KEY,
}


def _clear_redis_keys() -> None:
    client = Redis.from_url(REDIS_DB15, decode_responses=True)
    try:
        keys = list(client.scan_iter(match=f"rl:*{TEST_EMAIL_DOMAIN}*"))
        keys += list(client.scan_iter(match="ent:*"))
        if keys:
            client.delete(*keys)
    finally:
        client.close()


def _cleanup(app_db: ModuleType) -> None:
    with app_db.engine.begin() as conn:
        conn.execute(
            text("DELETE FROM erik_provider WHERE code LIKE :prefix"),
            {"prefix": f"{PROVIDER_CODE_PREFIX}%"},
        )
        conn.execute(
            text(
                "DELETE FROM erik_tenant WHERE id IN ("
                "SELECT tm.tenant_id FROM erik_tenant_member tm "
                "JOIN erik_app_user u ON u.id = tm.user_id "
                "WHERE u.email LIKE :pattern OR u.pending_email LIKE :pattern)"
            ),
            {"pattern": f"%{TEST_EMAIL_DOMAIN}"},
        )
        conn.execute(
            text(
                "DELETE FROM erik_app_user "
                "WHERE email LIKE :pattern OR pending_email LIKE :pattern"
            ),
            {"pattern": f"%{TEST_EMAIL_DOMAIN}"},
        )


@pytest.fixture()
def provider_admin_client(
    pg_url: str, app_db: ModuleType
) -> Iterator[TestClient]:
    saved = {key: os.environ.get(key) for key in ENV}
    os.environ.update(ENV)
    get_settings.cache_clear()
    _clear_redis_keys()
    client = TestClient(create_app())
    try:
        yield client
    finally:
        _cleanup(app_db)
        _clear_redis_keys()
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        get_settings.cache_clear()


def _email() -> str:
    return f"user-{uuid.uuid4().hex}{TEST_EMAIL_DOMAIN}"


def _code() -> str:
    return f"{PROVIDER_CODE_PREFIX}{uuid.uuid4().hex[:12]}"


def _register(client: TestClient, email: str) -> dict[str, Any]:
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": PASSWORD, "display_name": "Test User"},
        headers={"X-Admin-Bootstrap-Token": "test-admin-bootstrap-token"},
    )
    assert resp.status_code == 201, resp.text
    body: dict[str, Any] = resp.json()
    return body


def _login(client: TestClient, email: str) -> dict[str, Any]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert resp.status_code == 200, resp.text
    body: dict[str, Any] = resp.json()
    return body


def _bearer(tokens: dict[str, Any]) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def _admin(client: TestClient) -> tuple[dict[str, str], dict[str, Any]]:
    user = _register(client, ADMIN_EMAIL)
    return _bearer(_login(client, ADMIN_EMAIL)), user


def _user(client: TestClient) -> tuple[dict[str, str], dict[str, Any]]:
    email = _email()
    user = _register(client, email)
    return _bearer(_login(client, email)), user


def _scalar(app_db: ModuleType, sql: str, **params: Any) -> Any:
    with app_db.engine.connect() as conn:
        return conn.execute(text(sql), params).scalar()


def _rows(app_db: ModuleType, sql: str, **params: Any) -> list[Any]:
    with app_db.engine.connect() as conn:
        return list(conn.execute(text(sql), params).all())


def _create_provider(
    client: TestClient, headers: dict[str, str], **overrides: Any
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "code": _code(),
        "name": "Provider",
        "adapter": "anthropic",
        **overrides,
    }
    resp = client.post("/api/v1/admin/providers", json=payload, headers=headers)
    assert resp.status_code == 201, resp.text
    body: dict[str, Any] = resp.json()
    return body


def _create_credential(
    client: TestClient, headers: dict[str, str], provider_id: str, secret: str
) -> dict[str, Any]:
    resp = client.post(
        "/api/v1/admin/credentials",
        json={"provider_id": provider_id, "name": "Platform Key", "secret": secret},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    body: dict[str, Any] = resp.json()
    assert set(body) == MASKED_FIELDS
    assert secret not in resp.text
    return body


class _Recorder:
    """Fake transport backing SafeHttpClient; records requests for assertions."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return httpx.Response(200, json={"data": [], "models": []})

    def factory(self) -> Any:
        def make(timeout_s: float = 5.0) -> SafeHttpClient:
            return SafeHttpClient(
                timeout_s=timeout_s,
                resolver=lambda _host: [PUBLIC_IP],
                transport=httpx.MockTransport(self.handler),
            )

        return make


def test_provider_presets_guard_and_catalog(provider_admin_client: TestClient) -> None:
    client = provider_admin_client
    assert client.get("/api/v1/admin/provider-presets").status_code == 401
    user_headers, _ = _user(client)
    denied = client.get("/api/v1/admin/provider-presets", headers=user_headers)
    assert denied.status_code == 403
    assert denied.json()["code"] == "FORBIDDEN"

    admin_headers, _ = _admin(client)
    resp = client.get("/api/v1/admin/provider-presets", headers=admin_headers)
    assert resp.status_code == 200, resp.text
    presets = resp.json()
    assert isinstance(presets, list) and len(presets) >= 10
    codes = {item["code"] for item in presets}
    assert INTERNATIONAL_PRESETS <= codes
    assert DOMESTIC_PRESETS <= codes
    for item in presets:
        assert set(item) == {
            "code",
            "name",
            "name_zh",
            "adapter",
            "base_url",
            "credential_ref",
            "default_models",
            "docs_url",
            "notes",
        }
        assert item["adapter"] in ADAPTERS, item
        assert item["base_url"].startswith("https://")
        assert item["credential_ref"].startswith("env:")
        assert item["docs_url"].startswith("https://")
        assert item["notes"]
        assert item["default_models"]
        for model in item["default_models"]:
            assert set(model) == {"model_key", "display_name", "kind"}
            assert model["kind"] == "llm"
            assert model["model_key"] and model["display_name"]


def test_admin_configures_provider_base_url_and_stored_credential(
    provider_admin_client: TestClient,
    app_db: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = provider_admin_client
    headers, _ = _admin(client)
    secret = "sk-ant-super-secret-12345678"
    provider = _create_provider(
        client,
        headers,
        name="Anthropic Claude",
        adapter="anthropic",
        base_url="https://1.1.1.1",
        config={"anthropic_version": "2023-06-01"},
    )
    pid = provider["id"]
    credential = _create_credential(client, headers, pid, secret)
    assert credential["last4"] == secret[-4:]
    assert credential["status"] == "active"

    cipher = _scalar(
        app_db,
        "SELECT secret_cipher FROM erik_provider_credential WHERE id = :id",
        id=credential["id"],
    )
    assert cipher and secret not in cipher and cipher != secret

    listed = client.get("/api/v1/admin/credentials", headers=headers)
    assert listed.status_code == 200
    assert secret not in listed.text
    assert any(item["id"] == credential["id"] for item in listed.json())

    recorder = _Recorder()
    from app.modules.v1.generation import service as generation_service

    monkeypatch.setattr(generation_service, "SafeHttpClient", recorder.factory())
    ok = client.post(f"/api/v1/admin/providers/{pid}/test", headers=headers)
    assert ok.status_code == 200
    assert ok.json() == {"ok": True}
    assert secret not in ok.text
    request = recorder.requests[-1]
    assert request.method == "GET"
    assert request.url.path == "/v1/models"
    assert request.headers["host"] == "1.1.1.1"
    assert request.headers["x-api-key"] == secret
    assert request.headers["anthropic-version"] == "2023-06-01"

    updated = client.patch(
        f"/api/v1/admin/providers/{pid}",
        json={"base_url": "https://8.8.8.8"},
        headers=headers,
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["base_url"] == "https://8.8.8.8"
    providers = client.get("/api/v1/admin/providers", headers=headers).json()
    assert next(p for p in providers if p["id"] == pid)["base_url"] == "https://8.8.8.8"
    assert secret not in updated.text

    again = client.post(f"/api/v1/admin/providers/{pid}/test", headers=headers)
    assert again.json() == {"ok": True}
    assert recorder.requests[-1].headers["host"] == "8.8.8.8"
    assert recorder.requests[-1].url.path == "/v1/models"
    assert recorder.requests[-1].headers["x-api-key"] == secret

    model = client.post(
        f"/api/v1/admin/providers/{pid}/models",
        json={
            "model_key": "claude-sonnet-4-20250514",
            "display_name": "Claude Sonnet 4",
            "kind": "llm",
        },
        headers=headers,
    )
    assert model.status_code == 201, model.text
    models = client.get(f"/api/v1/admin/providers/{pid}/models", headers=headers)
    assert [m["model_key"] for m in models.json()] == ["claude-sonnet-4-20250514"]

    openai_secret = "sk-openai-stored-secret-87654321"
    openai = _create_provider(
        client,
        headers,
        name="OpenAI",
        adapter="openai_compatible",
        base_url="https://1.1.1.1/v1",
    )
    _create_credential(client, headers, openai["id"], openai_secret)
    openai_probe = client.post(
        f"/api/v1/admin/providers/{openai['id']}/test", headers=headers
    )
    assert openai_probe.json() == {"ok": True}
    assert openai_secret not in openai_probe.text
    openai_request = recorder.requests[-1]
    assert openai_request.headers["host"] == "1.1.1.1"
    assert openai_request.url.path == "/v1/models"
    assert openai_request.headers["authorization"] == f"Bearer {openai_secret}"

    audit_rows = _rows(
        app_db,
        "SELECT meta FROM erik_audit_log WHERE action LIKE 'model.%' ORDER BY id",
    )
    for row in audit_rows:
        assert secret not in str(row.meta)
        assert openai_secret not in str(row.meta)


def test_provider_probe_credential_revocation_and_env_fallback(
    provider_admin_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = provider_admin_client
    headers, _ = _admin(client)
    recorder = _Recorder()
    from app.modules.v1.generation import service as generation_service

    monkeypatch.setattr(generation_service, "SafeHttpClient", recorder.factory())

    provider = _create_provider(
        client, headers, adapter="anthropic", base_url="https://1.1.1.1"
    )
    credential = _create_credential(
        client, headers, provider["id"], "sk-revoked-secret-00001111"
    )
    assert (
        client.post(
            f"/api/v1/admin/providers/{provider['id']}/test", headers=headers
        ).json()
        == {"ok": True}
    )
    assert recorder.requests[-1].headers["x-api-key"] == "sk-revoked-secret-00001111"

    revoked = client.delete(
        f"/api/v1/admin/credentials/{credential['id']}", headers=headers
    )
    assert revoked.status_code == 204
    after = client.post(
        f"/api/v1/admin/providers/{provider['id']}/test", headers=headers
    )
    assert after.json() == {"ok": False, "error": "Missing credential"}
    assert "sk-revoked-secret" not in after.text
    request_count = len(recorder.requests)

    monkeypatch.setenv("V12_PROVIDER_ENV_KEY", "env-secret-value-12345678")
    with_env = _create_provider(
        client,
        headers,
        adapter="anthropic",
        base_url="https://1.1.1.1",
        credential_ref="env:V12_PROVIDER_ENV_KEY",
    )
    env_probe = client.post(
        f"/api/v1/admin/providers/{with_env['id']}/test", headers=headers
    )
    assert env_probe.json() == {"ok": True}
    assert len(recorder.requests) == request_count + 1
    assert recorder.requests[-1].headers["x-api-key"] == "env-secret-value-12345678"

    stored = _create_credential(
        client, headers, with_env["id"], "stored-secret-value-87654321"
    )
    precedence = client.post(
        f"/api/v1/admin/providers/{with_env['id']}/test", headers=headers
    )
    assert precedence.json() == {"ok": True}
    assert precedence.text.find("stored-secret-value") == -1
    assert recorder.requests[-1].headers["x-api-key"] == "stored-secret-value-87654321"

    client.delete(f"/api/v1/admin/credentials/{stored['id']}", headers=headers)
    fallback = client.post(
        f"/api/v1/admin/providers/{with_env['id']}/test", headers=headers
    )
    assert fallback.json() == {"ok": True}
    assert recorder.requests[-1].headers["x-api-key"] == "env-secret-value-12345678"
