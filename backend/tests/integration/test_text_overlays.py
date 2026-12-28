# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Integration tests for text overlay CRUD, drag position and permissions."""

from __future__ import annotations

import json
from types import ModuleType
from typing import Any

import pytest
from captions_test_support import captions_client as captions_client
from captions_test_support import seed_episode
from fastapi.testclient import TestClient
from project_test_support import (
    assert_clean,
    audits,
    expect,
    headers,
    member,
    scalar,
)
from sqlalchemy import text
from upload_test_support import upload_client as upload_client  # noqa: F401

OVERLAY_KEYS = {
    "id",
    "episode_id",
    "source",
    "text",
    "start_ms",
    "end_ms",
    "x",
    "y",
    "anchor",
    "font_size",
    "font_color",
    "background_color",
    "background_opacity",
    "confidence",
    "language",
    "segment_index",
    "created_by",
    "created_at",
    "updated_at",
}


def _create(
    client: TestClient, fx: dict[str, Any], body: dict[str, Any], **kwargs: Any
) -> Any:
    hdrs = kwargs.pop("hdrs", fx["hdrs"])
    return client.post(
        f"/api/v1/episodes/{fx['episode_id']}/text-overlays",
        json=body,
        headers=hdrs,
    )


def _list(
    client: TestClient, fx: dict[str, Any], *, hdrs: dict[str, str] | None = None
) -> Any:
    return client.get(
        f"/api/v1/episodes/{fx['episode_id']}/text-overlays",
        headers=hdrs if hdrs is not None else fx["hdrs"],
    )


def _patch(
    client: TestClient, overlay_id: str, body: dict[str, Any], *, hdrs: dict[str, str]
) -> Any:
    return client.patch(
        f"/api/v1/text-overlays/{overlay_id}", json=body, headers=hdrs
    )


def _delete(
    client: TestClient, overlay_id: str, *, hdrs: dict[str, str]
) -> Any:
    return client.delete(f"/api/v1/text-overlays/{overlay_id}", headers=hdrs)


def test_create_defaults_custom_values_listing_and_audit(
    captions_client: TestClient, app_db: ModuleType
) -> None:
    client = captions_client
    fx = seed_episode(client, app_db, seed_route=False)
    assert _list(client, fx, hdrs={}).status_code == 401
    expect(_create(client, fx, {"text": "x", "start_ms": 0, "end_ms": 1}, hdrs={}), 401)

    created = _create(client, fx, {"text": "  Hello  ", "start_ms": 1000, "end_ms": 2000})
    expect(created, 201)
    first = created.json()
    assert set(first) == OVERLAY_KEYS
    assert first["episode_id"] == fx["episode_id"]
    assert first["source"] == "manual"
    assert first["text"] == "Hello"
    assert (first["start_ms"], first["end_ms"]) == (1000, 2000)
    assert type(first["x"]) is float and first["x"] == 0.5
    assert type(first["y"]) is float and first["y"] == 0.88
    assert type(first["background_opacity"]) is float
    assert first["background_opacity"] == 0.55
    assert first["anchor"] == "bottom_center"
    assert first["font_size"] == 48
    assert (first["font_color"], first["background_color"]) == ("#FFFFFF", "#000000")
    assert first["confidence"] is None
    assert first["language"] is None
    assert first["segment_index"] is None
    assert first["created_by"] == fx["owner"]["id"]

    custom = _create(
        client,
        fx,
        {
            "text": "  World  ",
            "start_ms": 500,
            "end_ms": 900,
            "x": 0.1,
            "y": 0.2,
            "anchor": "top_left",
            "font_size": 24,
            "font_color": "#ff00aa",
            "background_color": "#0a0b0c",
            "background_opacity": 0.25,
            "language": "  en  ",
        },
    )
    expect(custom, 201)
    second = custom.json()
    assert second["text"] == "World"
    assert type(second["x"]) is float and second["x"] == 0.1
    assert type(second["y"]) is float and second["y"] == 0.2
    assert type(second["background_opacity"]) is float
    assert second["background_opacity"] == 0.25
    assert second["anchor"] == "top_left"
    assert second["font_size"] == 24
    assert second["font_color"] == "#FF00AA"
    assert second["background_color"] == "#0A0B0C"
    assert second["language"] == "en"

    third = _create(client, fx, {"text": "Third", "start_ms": 500, "end_ms": 700})
    expect(third, 201)
    listed = _list(client, fx)
    expect(listed, 200)
    assert [item["id"] for item in listed.json()] == [
        second["id"],
        third.json()["id"],
        first["id"],
    ]
    assert listed.json()[0]["x"] == 0.1
    assert isinstance(listed.json()[0]["x"], float)

    rows = audits(app_db, fx["team_id"], "text_overlay.create")
    assert len(rows) == 3
    for row in rows:
        assert row.target_type == "text_overlay"
        assert row.meta["episode_id"] == fx["episode_id"]
        assert row.meta["source"] == "manual"
        assert "text" not in row.meta
        assert_clean(row.meta)
    assert rows[0].meta == {
        "overlay_id": first["id"],
        "episode_id": fx["episode_id"],
        "source": "manual",
    }


def test_patch_drag_text_timing_and_validation(
    captions_client: TestClient, app_db: ModuleType
) -> None:
    client = captions_client
    fx = seed_episode(client, app_db, seed_route=False)
    created = _create(client, fx, {"text": "Original", "start_ms": 1000, "end_ms": 2000})
    expect(created, 201)
    overlay = created.json()
    oid = overlay["id"]
    assert "content" not in json.dumps({"id": oid, "text": "Original"})

    dragged = _patch(
        client, oid, {"x": 0.25, "y": 0.4, "anchor": "top_right"}, hdrs=fx["hdrs"]
    )
    expect(dragged, 200)
    body = dragged.json()
    assert type(body["x"]) is float and body["x"] == 0.25
    assert type(body["y"]) is float and body["y"] == 0.4
    assert body["anchor"] == "top_right"
    assert body["text"] == "Original"
    assert body["created_at"] == overlay["created_at"]

    edited = _patch(
        client,
        oid,
        {
            "text": "  Updated  ",
            "start_ms": 100,
            "end_ms": 500,
            "font_color": "#abcdef",
            "background_color": "#010203",
            "font_size": 32,
            "background_opacity": 0.3,
        },
        hdrs=fx["hdrs"],
    )
    expect(edited, 200)
    out = edited.json()
    assert out["text"] == "Updated"
    assert (out["start_ms"], out["end_ms"]) == (100, 500)
    assert out["font_color"] == "#ABCDEF"
    assert out["background_color"] == "#010203"
    assert out["font_size"] == 32
    assert type(out["background_opacity"]) is float
    assert out["background_opacity"] == 0.3
    assert out["x"] == 0.25 and out["anchor"] == "top_right"
    expect(
        client.get(
            f"/api/v1/episodes/{fx['episode_id']}/text-overlays", headers=fx["hdrs"]
        ),
        200,
    )

    rows = audits(app_db, fx["team_id"], "text_overlay.update")
    assert len(rows) == 2
    assert rows[0].meta == {
        "overlay_id": oid,
        "episode_id": fx["episode_id"],
        "fields": ["anchor", "x", "y"],
    }
    assert rows[1].meta["fields"] == [
        "background_color",
        "background_opacity",
        "end_ms",
        "font_color",
        "font_size",
        "start_ms",
        "text",
    ]
    for row in rows:
        assert "text" not in row.meta
        assert_clean(row.meta)

    # Timing is validated against existing row when only one bound is patched.
    for bad in (
        {"start_ms": 500},
        {"end_ms": 100},
        {"start_ms": 600, "end_ms": 600},
        {"x": 1.1},
        {"y": -0.1},
        {"anchor": "middle"},
        {"font_size": 7},
        {"font_size": 401},
        {"font_color": "#FFF"},
        {"background_color": "000000"},
        {"background_opacity": 1.1},
        {"text": "   "},
        {"text": "x" * 2001},
        {"language": "x" * 17},
        {"confidence": 0.5},
        {"start_ms": None},
        {},
    ):
        resp = _patch(client, oid, bad, hdrs=fx["hdrs"])
        expect(resp, 422, "VALIDATION_ERROR")

    final = _list(client, fx).json()[0]
    assert final["text"] == "Updated"
    assert (final["start_ms"], final["end_ms"]) == (100, 500)
    expect(_patch(client, "00000000-0000-0000-0000-000000000000", {"x": 0.2}, hdrs=fx["hdrs"]), 404)


def test_delete_overlay(
    captions_client: TestClient, app_db: ModuleType
) -> None:
    client = captions_client
    fx = seed_episode(client, app_db, seed_route=False)
    created = _create(client, fx, {"text": "Bye", "start_ms": 0, "end_ms": 100})
    expect(created, 201)
    oid = created.json()["id"]

    removed = _delete(client, oid, hdrs=fx["hdrs"])
    assert removed.status_code == 204
    assert removed.content == b""
    assert _list(client, fx).json() == []
    assert scalar(
        app_db,
        "SELECT count(*) FROM erik_video_text_overlay WHERE id = :id",
        id=oid,
    ) == 0
    rows = audits(app_db, fx["team_id"], "text_overlay.delete")
    assert len(rows) == 1
    assert rows[0].meta == {
        "overlay_id": oid,
        "episode_id": fx["episode_id"],
        "source": "manual",
    }
    assert_clean(rows[0].meta)
    assert "Bye" not in json.dumps(rows[0].meta)
    expect(_delete(client, oid, hdrs=fx["hdrs"]), 404, "NOT_FOUND")


def test_overlay_permissions_project_roles_and_tenant_isolation(
    captions_client: TestClient, app_db: ModuleType
) -> None:
    client = captions_client
    fx = seed_episode(client, app_db, seed_route=False)
    created = _create(client, fx, {"text": "Owner", "start_ms": 0, "end_ms": 100})
    expect(created, 201)
    oid = created.json()["id"]

    viewer, vtokens, _ = member(client, app_db, fx["team_id"], "viewer")
    vh = headers(vtokens, fx["team_id"])
    expect(_list(client, fx, hdrs=vh), 200)
    expect(
        _create(client, fx, {"text": "No", "start_ms": 0, "end_ms": 1}, hdrs=vh),
        403,
        "FORBIDDEN",
    )
    expect(_patch(client, oid, {"x": 0.2}, hdrs=vh), 403, "FORBIDDEN")
    expect(_delete(client, oid, hdrs=vh), 403, "FORBIDDEN")
    expect(
        _patch(
            client,
            "00000000-0000-0000-0000-000000000000",
            {"x": 0.2},
            hdrs=vh,
        ),
        404,
        "NOT_FOUND",
    )
    expect(_patch(client, oid, {"x": 0.2}, hdrs={}), 401)
    expect(_delete(client, oid, hdrs={}), 401)

    added = client.post(
        f"/api/v1/projects/{fx['project_id']}/members",
        json={"user_id": viewer["id"], "role": "viewer"},
        headers=fx["hdrs"],
    )
    expect(added, 201)
    expect(_patch(client, oid, {"x": 0.2}, hdrs=vh), 403, "FORBIDDEN")

    updated = client.patch(
        f"/api/v1/projects/{fx['project_id']}/members/{viewer['id']}",
        json={"role": "editor"},
        headers=fx["hdrs"],
    )
    expect(updated, 200)
    expect(_patch(client, oid, {"x": 0.2, "y": 0.3}, hdrs=vh), 200)
    expect(_create(client, fx, {"text": "Editor", "start_ms": 10, "end_ms": 20}, hdrs=vh), 201)
    expect(_delete(client, oid, hdrs=vh), 204)

    other = seed_episode(client, app_db, suffix="OTHER", seed_route=False)
    other_overlay = _create(client, other, {"text": "Other", "start_ms": 0, "end_ms": 100})
    expect(other_overlay, 201)
    other_id = other_overlay.json()["id"]
    expect(_list(client, other, hdrs=fx["hdrs"]), 404, "NOT_FOUND")
    expect(
        _create(client, other, {"text": "X", "start_ms": 0, "end_ms": 1}, hdrs=fx["hdrs"]),
        404,
        "NOT_FOUND",
    )
    expect(_patch(client, other_id, {"x": 0.5}, hdrs=fx["hdrs"]), 404, "NOT_FOUND")
    expect(_delete(client, other_id, hdrs=fx["hdrs"]), 404, "NOT_FOUND")


def test_soft_deleted_episode_hides_overlays(
    captions_client: TestClient, app_db: ModuleType
) -> None:
    client = captions_client
    fx = seed_episode(client, app_db, seed_route=False)
    created = _create(client, fx, {"text": "Live", "start_ms": 0, "end_ms": 100})
    expect(created, 201)
    oid = created.json()["id"]
    expect(client.delete(f"/api/v1/episodes/{fx['episode_id']}", headers=fx["hdrs"]), 204)
    expect(_list(client, fx), 404, "NOT_FOUND")
    expect(_create(client, fx, {"text": "X", "start_ms": 0, "end_ms": 1}), 404, "NOT_FOUND")
    expect(_patch(client, oid, {"x": 0.2}, hdrs=fx["hdrs"]), 404, "NOT_FOUND")
    expect(_delete(client, oid, hdrs=fx["hdrs"]), 404, "NOT_FOUND")


@pytest.mark.parametrize(
    "body",
    [
        {"text": "", "start_ms": 0, "end_ms": 100},
        {"text": "   ", "start_ms": 0, "end_ms": 100},
        {"text": "x" * 2001, "start_ms": 0, "end_ms": 100},
        {"text": "ok", "start_ms": 100, "end_ms": 100},
        {"text": "ok", "start_ms": 200, "end_ms": 100},
        {"text": "ok", "start_ms": -1, "end_ms": 100},
        {"text": "ok", "start_ms": 0, "end_ms": 100, "x": 1.1},
        {"text": "ok", "start_ms": 0, "end_ms": 100, "y": -0.1},
        {"text": "ok", "start_ms": 0, "end_ms": 100, "anchor": "middle"},
        {"text": "ok", "start_ms": 0, "end_ms": 100, "font_size": 7},
        {"text": "ok", "start_ms": 0, "end_ms": 100, "font_size": 401},
        {"text": "ok", "start_ms": 0, "end_ms": 100, "font_color": "#FFF"},
        {"text": "ok", "start_ms": 0, "end_ms": 100, "background_color": "red"},
        {"text": "ok", "start_ms": 0, "end_ms": 100, "background_opacity": 1.1},
        {"text": "ok", "start_ms": 0, "end_ms": 100, "language": "x" * 17},
        {"text": "ok", "start_ms": 0, "end_ms": 100, "extra": 1},
        {"text": "ok", "start_ms": 0},
    ],
)
def test_create_overlay_validation_errors(
    captions_client: TestClient, app_db: ModuleType, body: dict[str, Any]
) -> None:
    client = captions_client
    fx = seed_episode(client, app_db, seed_route=False)
    expect(_create(client, fx, body), 422, "VALIDATION_ERROR")


def test_episode_overlay_limit(
    captions_client: TestClient, app_db: ModuleType
) -> None:
    client = captions_client
    fx = seed_episode(client, app_db, seed_route=False)
    with app_db.engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO erik_video_text_overlay "
                "(tenant_id, project_id, episode_id, source, text, start_ms, end_ms) "
                "SELECT :t, :p, :e, 'manual', 'bulk ' || g, g * 10, g * 10 + 5 "
                "FROM generate_series(1, 499) g"
            ),
            {
                "t": fx["team_id"],
                "p": fx["project_id"],
                "e": fx["episode_id"],
            },
        )
    created = _create(client, fx, {"text": "Last", "start_ms": 0, "end_ms": 10})
    expect(created, 201)
    limited = _create(client, fx, {"text": "Over", "start_ms": 0, "end_ms": 10})
    expect(limited, 409, "OVERLAY_LIMIT")
    assert scalar(
        app_db,
        "SELECT count(*) FROM erik_video_text_overlay WHERE episode_id = :e",
        e=fx["episode_id"],
    ) == 500
