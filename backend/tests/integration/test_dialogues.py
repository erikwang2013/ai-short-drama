# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Integration tests for structured shot dialogue lines (P4)."""

import json
import uuid
from types import ModuleType
from typing import Any

from fastapi.testclient import TestClient
from project_test_support import assert_clean, audits, expect, headers, member
from sqlalchemy import text
from storyboard_test_support import base_flow, create_shot, seed_asset

DIALOGUE_KEYS = {
    "id",
    "shot_id",
    "order_no",
    "character_id",
    "voice_id",
    "text",
    "emotion",
    "created_at",
}


def put_dialogues(
    client: TestClient, hdrs: dict[str, str], shot_id: str, items: Any
) -> Any:
    return client.put(
        f"/api/v1/shots/{shot_id}/dialogues", json={"items": items}, headers=hdrs
    )


def get_dialogues(client: TestClient, hdrs: dict[str, str], shot_id: str) -> Any:
    return client.get(f"/api/v1/shots/{shot_id}/dialogues", headers=hdrs)


def test_replace_and_list_dialogues_syncs_shot_dialogue(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    fx = base_flow(client, app_db)
    hdrs, tid = fx["hdrs"], fx["team_id"]
    char_asset, _ = seed_asset(app_db, tid, asset_type="character", name="Hero")
    shot = create_shot(client, hdrs, fx["scene_id"], action_desc="Base")
    shot_url = f"/api/v1/shots/{shot['id']}"

    items = [
        {
            "order_no": 1,
            "character_id": char_asset,
            "voice_id": "voice-a",
            "text": "First line",
            "emotion": "calm",
        },
        {"order_no": 2, "text": "Second line"},
    ]
    resp = put_dialogues(client, hdrs, shot["id"], items)
    expect(resp, 200)
    rows = resp.json()
    assert len(rows) == 2
    for row in rows:
        assert set(row) == DIALOGUE_KEYS
        assert row["shot_id"] == shot["id"] and row["created_at"]
    assert [r["order_no"] for r in rows] == [1, 2]
    assert [r["text"] for r in rows] == ["First line", "Second line"]
    assert rows[0]["character_id"] == char_asset
    assert rows[0]["voice_id"] == "voice-a" and rows[0]["emotion"] == "calm"
    assert rows[1]["character_id"] is None
    assert rows[1]["voice_id"] is None and rows[1]["emotion"] is None

    listed = get_dialogues(client, hdrs, shot["id"])
    expect(listed, 200)
    assert [r["id"] for r in listed.json()] == [r["id"] for r in rows]
    assert [r["text"] for r in listed.json()] == ["First line", "Second line"]

    synced = client.get(shot_url, headers=hdrs).json()
    assert synced["dialogue"] == "First lineSecond line"
    assert synced["rev"] == 2
    assert synced["updated_at"] >= shot["updated_at"]

    updates = audits(app_db, tid, "shot.dialogues_update")
    assert len(updates) == 1
    row = updates[0]
    assert str(row.actor_id) == fx["owner"]["id"]
    assert row.target_type == "shot" and str(row.target_id) == shot["id"]
    assert row.meta == {"shot_id": shot["id"], "count": 2}
    assert_clean(row.meta)
    assert "First line" not in json.dumps(row.meta)

    # PUT is a full replacement: old rows are deleted and new ones inserted.
    replaced = put_dialogues(client, hdrs, shot["id"], [{"text": "Only line"}])
    expect(replaced, 200)
    new_rows = replaced.json()
    assert len(new_rows) == 1 and new_rows[0]["order_no"] == 1
    assert new_rows[0]["id"] not in {r["id"] for r in rows}
    assert client.get(shot_url, headers=hdrs).json()["dialogue"] == "Only line"
    listed = get_dialogues(client, hdrs, shot["id"]).json()
    assert [r["text"] for r in listed] == ["Only line"]
    assert len(audits(app_db, tid, "shot.dialogues_update")) == 2


def test_put_renumbers_unsorted_and_duplicate_order(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    fx = base_flow(client, app_db)
    hdrs = fx["hdrs"]
    shot = create_shot(client, hdrs, fx["scene_id"])

    items = [
        {"text": "B", "order_no": 2},
        {"text": "A", "order_no": 1},
        {"text": "C", "order_no": 2},
        {"text": "D"},
        {"text": "E", "order_no": 1},
    ]
    resp = put_dialogues(client, hdrs, shot["id"], items)
    expect(resp, 200)
    rows = resp.json()
    # Explicit order_no sorts first ascending; ties and absent keep input order.
    assert [r["text"] for r in rows] == ["A", "E", "B", "C", "D"]
    assert [r["order_no"] for r in rows] == [1, 2, 3, 4, 5]
    listed = get_dialogues(client, hdrs, shot["id"]).json()
    assert [(r["order_no"], r["text"]) for r in listed] == [
        (1, "A"),
        (2, "E"),
        (3, "B"),
        (4, "C"),
        (5, "D"),
    ]
    assert client.get(f"/api/v1/shots/{shot['id']}", headers=hdrs).json()[
        "dialogue"
    ] == "AEBCD"

    absent = put_dialogues(
        client, hdrs, shot["id"], [{"text": "X"}, {"text": "Y"}, {"text": "Z"}]
    )
    expect(absent, 200)
    assert [(r["order_no"], r["text"]) for r in absent.json()] == [
        (1, "X"),
        (2, "Y"),
        (3, "Z"),
    ]
    assert client.get(f"/api/v1/shots/{shot['id']}", headers=hdrs).json()[
        "dialogue"
    ] == "XYZ"


def test_invalid_character_id_rejected_and_unchanged(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    fx = base_flow(client, app_db)
    other = base_flow(client, app_db, "B")
    hdrs, tid = fx["hdrs"], fx["team_id"]
    char_asset, _ = seed_asset(app_db, tid, asset_type="character", name="Hero")
    scene_asset, _ = seed_asset(app_db, tid, asset_type="scene", name="Set")
    other_char, _ = seed_asset(app_db, other["team_id"], asset_type="character")
    deleted_char, _ = seed_asset(app_db, tid, asset_type="character", name="Gone")
    with app_db.engine.begin() as conn:
        conn.execute(
            text("UPDATE erik_asset SET deleted_at = now() WHERE id = :id"),
            {"id": deleted_char},
        )
    shot = create_shot(client, hdrs, fx["scene_id"])
    expect(put_dialogues(client, hdrs, shot["id"], [{"text": "Keep"}]), 200)

    for bad_character in (scene_asset, other_char, deleted_char, str(uuid.uuid4())):
        resp = put_dialogues(
            client,
            hdrs,
            shot["id"],
            [{"text": "Bad", "character_id": bad_character}],
        )
        expect(resp, 422, "INVALID_CHARACTER")
    expect(
        put_dialogues(
            client,
            hdrs,
            shot["id"],
            [
                {"text": "Ok", "character_id": char_asset},
                {"text": "Bad", "character_id": scene_asset},
            ],
        ),
        422,
        "INVALID_CHARACTER",
    )
    expect(
        put_dialogues(client, hdrs, shot["id"], [{"text": "x", "character_id": ""}]),
        422,
        "VALIDATION_ERROR",
    )

    listed = get_dialogues(client, hdrs, shot["id"])
    expect(listed, 200)
    assert [r["text"] for r in listed.json()] == ["Keep"]
    assert client.get(f"/api/v1/shots/{shot['id']}", headers=hdrs).json()[
        "dialogue"
    ] == "Keep"
    assert len(audits(app_db, tid, "shot.dialogues_update")) == 1


def test_empty_items_clears_dialogues(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    fx = base_flow(client, app_db)
    hdrs, tid = fx["hdrs"], fx["team_id"]
    shot = create_shot(client, hdrs, fx["scene_id"])
    expect(
        put_dialogues(client, hdrs, shot["id"], [{"text": "A"}, {"text": "B"}]),
        200,
    )

    cleared = put_dialogues(client, hdrs, shot["id"], [])
    expect(cleared, 200)
    assert cleared.json() == []
    expect(get_dialogues(client, hdrs, shot["id"]), 200)
    assert get_dialogues(client, hdrs, shot["id"]).json() == []
    shot_body = client.get(f"/api/v1/shots/{shot['id']}", headers=hdrs).json()
    assert shot_body["dialogue"] == ""
    assert shot_body["rev"] == 3

    updates = audits(app_db, tid, "shot.dialogues_update")
    assert len(updates) == 2
    assert updates[1].meta == {"shot_id": shot["id"], "count": 0}
    assert_clean(updates[1].meta)
    again = put_dialogues(client, hdrs, shot["id"], [])
    expect(again, 200)
    assert again.json() == []


def test_locked_shot_rejects_dialogue_put(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    fx = base_flow(client, app_db)
    hdrs, tid = fx["hdrs"], fx["team_id"]
    shot = create_shot(client, hdrs, fx["scene_id"])
    expect(put_dialogues(client, hdrs, shot["id"], [{"text": "Keep"}]), 200)
    url = f"/api/v1/shots/{shot['id']}"
    expect(client.post(f"{url}/lock", headers=hdrs), 200)

    locked = put_dialogues(client, hdrs, shot["id"], [{"text": "Nope"}])
    expect(locked, 409, "SHOT_LOCKED")
    listed = get_dialogues(client, hdrs, shot["id"]).json()
    assert [r["text"] for r in listed] == ["Keep"]
    assert client.get(url, headers=hdrs).json()["dialogue"] == "Keep"
    assert len(audits(app_db, tid, "shot.dialogues_update")) == 1

    expect(client.post(f"{url}/unlock", headers=hdrs), 200)
    ok = put_dialogues(client, hdrs, shot["id"], [{"text": "Edited"}])
    expect(ok, 200)
    assert [r["text"] for r in ok.json()] == ["Edited"]


def test_dialogues_isolation_and_permissions(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    fx = base_flow(client, app_db, "A")
    other = base_flow(client, app_db, "B")
    hdrs, tid = fx["hdrs"], fx["team_id"]
    bh = other["hdrs"]
    char_asset, _ = seed_asset(app_db, tid)
    expect(
        put_dialogues(
            client,
            hdrs,
            create_shot(client, hdrs, fx["scene_id"])["id"],
            [],
        ),
        200,
    )
    shot = create_shot(client, hdrs, fx["scene_id"], order_no=2)
    expect(
        put_dialogues(
            client,
            hdrs,
            shot["id"],
            [{"text": "Hello", "character_id": char_asset}],
        ),
        200,
    )

    # Cross-tenant and unknown shots look nonexistent.
    expect(get_dialogues(client, bh, shot["id"]), 404, "NOT_FOUND")
    expect(put_dialogues(client, bh, shot["id"], [{"text": "x"}]), 404, "NOT_FOUND")
    missing = str(uuid.uuid4())
    expect(get_dialogues(client, hdrs, missing), 404, "NOT_FOUND")
    expect(put_dialogues(client, hdrs, missing, []), 404, "NOT_FOUND")

    # Soft-deleted shot or parent scene hides dialogues until restored.
    expect(client.delete(f"/api/v1/shots/{shot['id']}", headers=hdrs), 204)
    expect(get_dialogues(client, hdrs, shot["id"]), 404, "NOT_FOUND")
    expect(put_dialogues(client, hdrs, shot["id"], [{"text": "x"}]), 404, "NOT_FOUND")
    expect(client.post(f"/api/v1/shots/{shot['id']}/restore", headers=hdrs), 200)
    listed = get_dialogues(client, hdrs, shot["id"])
    expect(listed, 200)
    assert [r["text"] for r in listed.json()] == ["Hello"]

    expect(client.delete(f"/api/v1/scenes/{fx['scene_id']}", headers=hdrs), 204)
    expect(get_dialogues(client, hdrs, shot["id"]), 404, "NOT_FOUND")
    expect(put_dialogues(client, hdrs, shot["id"], [{"text": "x"}]), 404, "NOT_FOUND")
    expect(client.post(f"/api/v1/scenes/{fx['scene_id']}/restore", headers=hdrs), 200)

    # Tenant viewers/reviewers can read but not replace; project editors can write.
    _rv, rv_tokens, _ = member(client, app_db, tid, "reviewer")
    _vw, vw_tokens, _ = member(client, app_db, tid, "viewer")
    for tokens in (rv_tokens, vw_tokens):
        h = headers(tokens, tid)
        expect(get_dialogues(client, h, shot["id"]), 200)
        expect(
            put_dialogues(client, h, shot["id"], [{"text": "Nope"}]),
            403,
            "FORBIDDEN",
        )
    ped, ped_tokens, _ = member(client, app_db, tid, "viewer")
    expect(
        client.post(
            f"/api/v1/projects/{fx['project_id']}/members",
            json={"user_id": ped["id"], "role": "editor"},
            headers=hdrs,
        ),
        201,
    )
    ph = headers(ped_tokens, tid)
    expect(get_dialogues(client, ph, shot["id"]), 200)
    ok = put_dialogues(client, ph, shot["id"], [{"text": "Editor line"}])
    expect(ok, 200)
    assert [r["text"] for r in ok.json()] == ["Editor line"]

    updates = audits(app_db, tid, "shot.dialogues_update")
    for row in updates:
        assert_clean(row.meta)
        assert "Hello" not in json.dumps(row.meta)
        assert "Editor line" not in json.dumps(row.meta)


def test_dialogue_request_validation(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    fx = base_flow(client, app_db)
    hdrs, tid = fx["hdrs"], fx["team_id"]
    shot = create_shot(client, hdrs, fx["scene_id"])

    for body in (
        {},
        {"items": None},
        {"items": "x"},
        {"items": [None]},
        {"items": [{}]},
        {"items": [{"text": ""}]},
        {"items": [{"text": "   "}]},
        {"items": [{"text": 1}]},
        {"items": [{"text": "x" * 10001}]},
        {"items": [{"text": "x", "emotion": "e" * 201}]},
        {"items": [{"text": "x", "voice_id": "v" * 201}]},
        {"items": [{"text": "x", "order_no": 0}]},
        {"items": [{"text": "x", "order_no": "a"}]},
        {"items": [{"text": "x", "unknown": 1}]},
        {"items": [{"text": "x", "id": str(uuid.uuid4())}]},
        {"items": [{"text": "x", "tenant_id": tid}]},
        {"items": [{"text": "x", "shot_id": shot["id"]}]},
        {"items": [{"text": "x", "created_at": "2026-01-01T00:00:00Z"}]},
        {"items": [{"text": "x"}], "extra": 1},
    ):
        expect(client.put(f"/api/v1/shots/{shot['id']}/dialogues", json=body, headers=hdrs), 422)
    assert get_dialogues(client, hdrs, shot["id"]).json() == []
    assert client.get(f"/api/v1/shots/{shot['id']}", headers=hdrs).json()["dialogue"] is None
    expect(get_dialogues(client, hdrs, "not-a-uuid"), 422)

    ok = put_dialogues(client, hdrs, shot["id"], [{"text": "Hi", "order_no": 5}])
    expect(ok, 200)
    row = ok.json()[0]
    assert row["order_no"] == 1 and row["text"] == "Hi"
    assert row["character_id"] is None and row["voice_id"] is None
    assert row["emotion"] is None
