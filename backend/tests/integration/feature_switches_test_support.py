# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Shared fixtures and helpers for feature-switch integration tests."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from types import ModuleType
from typing import Any

import pytest
from fastapi.testclient import TestClient
from project_test_support import headers, login, register, scalar
from redis import Redis
from sqlalchemy import text

from app.core.mail import CaptureMailer, set_mailer

REDIS_DB15 = "redis://127.0.0.1:6379/15"
ADMIN_EMAIL = "platform-admin@example.test"
SWITCH_KEYS = [
    "registration",
    "tenant_creation",
    "member_invite",
    "file_upload",
    "llm_generation",
    "asr_captions",
    "video_export",
    "billing_hold",
]
EXTRA_PROVIDER_PREFIXES = ("p5-", "p6-", "cap-", "m5-")
EXTRA_TENANT_PREFIXES = ("m5-tenant-", "billing-test-")


def clean_email(prefix: str = "switch") -> str:
    return f"{prefix}-{uuid.uuid4().hex}@example.test"


def clear_switches(app_db: ModuleType) -> None:
    with app_db.engine.begin() as conn:
        conn.execute(text("DELETE FROM erik_feature_switch"))


def clear_route_cache() -> None:
    client = Redis.from_url(REDIS_DB15, decode_responses=True)
    try:
        keys = list(client.scan_iter(match="routes:*"))
        if keys:
            client.delete(*keys)
    finally:
        client.close()


def cleanup_extra(app_db: ModuleType) -> None:
    with app_db.engine.begin() as conn:
        for prefix in EXTRA_TENANT_PREFIXES:
            conn.execute(
                text("DELETE FROM erik_tenant WHERE name LIKE :p"), {"p": f"{prefix}%"}
            )
        for prefix in EXTRA_PROVIDER_PREFIXES:
            conn.execute(
                text("DELETE FROM erik_provider WHERE code LIKE :p"), {"p": f"{prefix}%"}
            )
        conn.execute(text("DELETE FROM erik_feature_switch"))


@pytest.fixture()
def switches_env(
    route_client: TestClient,
    app_db: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[TestClient, list[dict[str, Any]], CaptureMailer]]:
    from app.workers.celery_app import celery_app

    client = route_client
    calls: list[dict[str, Any]] = []

    def _send_task(
        name: str,
        args: list[Any] | None = None,
        kwargs: dict[str, Any] | None = None,
        queue: str | None = None,
        **options: Any,
    ) -> None:
        calls.append({"name": name, "args": args or [], "queue": queue})

    monkeypatch.setattr(celery_app, "send_task", _send_task)
    mailer = CaptureMailer()
    set_mailer(mailer)
    clear_switches(app_db)
    clear_route_cache()
    try:
        yield client, calls, mailer
    finally:
        set_mailer(None)
        cleanup_extra(app_db)
        clear_route_cache()


def admin_ctx(
    client: TestClient, app_db: ModuleType
) -> tuple[dict[str, str], dict[str, Any], str]:
    user = register(client, ADMIN_EMAIL, "Platform Admin")
    tokens = login(client, ADMIN_EMAIL)
    tenant_id = str(
        scalar(
            app_db,
            "SELECT tenant_id FROM erik_tenant_member WHERE user_id = :u LIMIT 1",
            u=user["id"],
        )
    )
    return headers(tokens), user, tenant_id


def patch_switch(
    client: TestClient,
    hdrs: dict[str, str],
    key: str,
    *,
    enabled: bool,
    reason: str | None = None,
) -> Any:
    body: dict[str, Any] = {"enabled": enabled}
    if reason is not None:
        body["reason"] = reason
    return client.patch(f"/api/v1/admin/switches/{key}", json=body, headers=hdrs)


def set_switch(
    client: TestClient,
    hdrs: dict[str, str],
    key: str,
    enabled: bool,
    *,
    reason: str | None = None,
) -> dict[str, Any]:
    resp = patch_switch(client, hdrs, key, enabled=enabled, reason=reason)
    assert resp.status_code == 200, resp.text
    body: dict[str, Any] = resp.json()
    assert body["enabled"] is enabled
    return body


def expect_disabled(resp: Any, key: str) -> None:
    assert resp.status_code == 503, resp.text
    body = resp.json()
    assert body["code"] == "FEATURE_DISABLED"
    assert body["details"] == {"switch": key}
    assert body["message"] == f"Feature {key!r} is currently disabled"
