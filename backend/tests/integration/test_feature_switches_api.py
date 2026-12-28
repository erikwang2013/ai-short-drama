# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Integration tests for the feature switch admin and tenant APIs."""

from __future__ import annotations

import json
from types import ModuleType
from typing import Any

from fastapi.testclient import TestClient
from feature_switches_test_support import (
    SWITCH_KEYS,
    admin_ctx,
    clean_email,
    patch_switch,
    set_switch,
)
from feature_switches_test_support import switches_env as switches_env
from project_test_support import audits, expect, headers, login, register, scalar
from sqlalchemy import text

SwitchEnv = tuple[TestClient, list[dict[str, Any]], Any]


def test_admin_switches_api_auth_list_and_validation(
    switches_env: SwitchEnv, app_db: ModuleType
) -> None:
    client, _calls, _mailer = switches_env
    expect(client.get("/api/v1/admin/switches"), 401, "UNAUTHORIZED")
    expect(client.get("/api/v1/system/switches"), 401, "UNAUTHORIZED")

    user_email = clean_email("regular")
    register(client, user_email)
    user_hdrs = headers(login(client, user_email))
    expect(client.get("/api/v1/admin/switches", headers=user_hdrs), 403, "FORBIDDEN")
    expect(patch_switch(client, user_hdrs, "registration", enabled=False), 403, "FORBIDDEN")

    state = client.get("/api/v1/system/switches", headers=user_hdrs)
    expect(state, 200)
    assert state.json() == {"switches": {key: True for key in SWITCH_KEYS}}

    admin_hdrs, _admin, _tenant = admin_ctx(client, app_db)
    listing = client.get("/api/v1/admin/switches", headers=admin_hdrs)
    expect(listing, 200)
    items = listing.json()
    assert [item["key"] for item in items] == SWITCH_KEYS
    fields = {
        "key",
        "name",
        "name_en",
        "category",
        "description",
        "default_enabled",
        "enabled",
        "reason",
        "updated_by",
        "updated_at",
    }
    for item in items:
        assert set(item) == fields
        assert (item["enabled"], item["default_enabled"]) == (True, True)
        assert (item["reason"], item["updated_by"], item["updated_at"]) == (None, None, None)
        assert item["name"] and item["name_en"] and item["category"] and item["description"]

    expect(
        patch_switch(client, admin_hdrs, "does_not_exist", enabled=False),
        404,
        "SWITCH_NOT_FOUND",
    )
    expect(
        client.patch(
            "/api/v1/admin/switches/registration",
            json={"enabled": True, "extra": 1},
            headers=admin_hdrs,
        ),
        422,
        "VALIDATION_ERROR",
    )
    expect(
        client.patch(
            "/api/v1/admin/switches/registration",
            json={"enabled": "false"},
            headers=admin_hdrs,
        ),
        422,
        "VALIDATION_ERROR",
    )
    expect(
        patch_switch(client, admin_hdrs, "registration", enabled=False, reason="x" * 201),
        422,
        "VALIDATION_ERROR",
    )


def test_admin_switch_toggle_audits_without_reason(
    switches_env: SwitchEnv, app_db: ModuleType
) -> None:
    client, _calls, _mailer = switches_env
    admin_hdrs, admin_user, admin_tenant = admin_ctx(client, app_db)

    resp = patch_switch(
        client, admin_hdrs, "registration", enabled=False, reason="  maintenance window  "
    )
    expect(resp, 200)
    body = resp.json()
    assert (body["key"], body["enabled"], body["reason"]) == (
        "registration",
        False,
        "maintenance window",
    )
    assert str(body["updated_by"]) == admin_user["id"]
    assert body["updated_at"] is not None
    assert (
        scalar(app_db, "SELECT reason FROM erik_feature_switch WHERE key = 'registration'")
        == "maintenance window"
    )

    logs = audits(app_db, admin_tenant, "system.switch.update")
    assert len(logs) == 1
    assert (logs[0].target_type, logs[0].target_id) == ("feature_switch", None)
    assert str(logs[0].actor_id) == admin_user["id"]
    assert logs[0].meta == {"key": "registration", "enabled": False}
    assert "maintenance" not in json.dumps(logs[0].meta)

    state = client.get("/api/v1/system/switches", headers=admin_hdrs)
    expect(state, 200)
    switches = state.json()["switches"]
    assert set(switches) == set(SWITCH_KEYS)
    assert switches["registration"] is False
    assert all(switches[key] for key in SWITCH_KEYS if key != "registration")

    back = set_switch(client, admin_hdrs, "registration", True)
    assert (back["enabled"], back["reason"]) == (True, None)
    logs = audits(app_db, admin_tenant, "system.switch.update")
    assert [log.meta for log in logs] == [
        {"key": "registration", "enabled": False},
        {"key": "registration", "enabled": True},
    ]


def test_missing_switch_row_falls_back_to_default_enabled(
    switches_env: SwitchEnv, app_db: ModuleType
) -> None:
    client, _calls, _mailer = switches_env
    admin_hdrs, _admin, _tenant = admin_ctx(client, app_db)
    set_switch(client, admin_hdrs, "registration", False)
    with app_db.engine.begin() as conn:
        conn.execute(text("DELETE FROM erik_feature_switch WHERE key = 'registration'"))

    state = client.get("/api/v1/system/switches", headers=admin_hdrs)
    expect(state, 200)
    assert state.json()["switches"]["registration"] is True
    listing = client.get("/api/v1/admin/switches", headers=admin_hdrs)
    expect(listing, 200)
    item = next(item for item in listing.json() if item["key"] == "registration")
    assert (item["enabled"], item["reason"], item["updated_by"], item["updated_at"]) == (
        True,
        None,
        None,
        None,
    )
    ok = client.post(
        "/api/v1/auth/register",
        json={
            "email": clean_email("default-on"),
            "password": "CorrectHorse!1",
            "display_name": "Default On",
        },
    )
    expect(ok, 201)
