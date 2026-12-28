# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Integration tests for moderation service, queue listing and manual review (P5)."""

import json
import uuid
from collections.abc import Iterator
from datetime import datetime, timezone
from decimal import Decimal
from types import ModuleType
from typing import Any

import pytest
from fastapi.testclient import TestClient
from project_test_support import (
    assert_clean,
    audits,
    expect,
    headers,
    member,
    owner_team,
    project,
)
from script_test_support import P5_PREFIX, fetch_all, fetch_one
from sqlalchemy import text
from storyboard_test_support import make_episode

from app.core.errors import AppError

RECORD_KEYS = {
    "id", "project_id", "target_type", "target_id", "direction", "provider",
    "policy_version", "status", "categories", "raw", "reviewed_by", "review_note",
    "created_at",
}


@pytest.fixture()
def blocklist(project_client: TestClient, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    from app.core.config import get_settings

    monkeypatch.setenv("MODERATION_BLOCKLIST", "BLOCK")
    get_settings.cache_clear()
    try:
        yield
    finally:
        monkeypatch.delenv("MODERATION_BLOCKLIST", raising=False)
        get_settings.cache_clear()


@pytest.fixture(autouse=True)
def _cleanup_p5_providers(app_db: ModuleType) -> Iterator[None]:
    yield
    with app_db.engine.begin() as conn:
        conn.execute(text("DELETE FROM erik_provider WHERE code LIKE :p"), {"p": f"{P5_PREFIX}%"})


def _setup(client: TestClient, suffix: str = "MQ") -> dict[str, Any]:
    owner, tokens, team_id = owner_team(client, suffix)
    hdrs = headers(tokens, team_id)
    pid = project(client, hdrs, f"{suffix} Drama")["id"]
    ep = make_episode(client, hdrs, pid)
    return {
        "owner": owner, "tokens": tokens, "team_id": team_id, "hdrs": hdrs,
        "project_id": pid, "episode_id": ep["id"],
    }


def _guard(
    app_db: ModuleType, fx: dict[str, Any], text_value: str, **overrides: Any
) -> dict[str, Any]:
    from app.core.db import with_tenant
    from app.modules.v1.moderation import service

    target_id = overrides.get("target_id", fx["episode_id"])
    project_id = overrides.get("project_id", fx["project_id"])
    with with_tenant(fx["team_id"]) as session:
        rec = service.guard_text(
            session,
            tenant_id=uuid.UUID(fx["team_id"]),
            project_id=uuid.UUID(project_id) if project_id else None,
            target_type=overrides.get("target_type", "script"),
            target_id=uuid.UUID(target_id),
            text=text_value,
            direction=overrides.get("direction", "input"),
        )
        record_id = str(rec.id)
        if rec.status == "passed":
            service.assert_passed(rec)
        else:
            with pytest.raises(AppError) as exc_info:
                service.assert_passed(rec)
            assert exc_info.value.code == "CONTENT_BLOCKED"
            assert exc_info.value.status_code == 422
    row = fetch_one(app_db, "SELECT * FROM erik_moderation_record WHERE id = :id", id=record_id)
    assert row is not None
    return {k: str(v) if isinstance(v, uuid.UUID) else v for k, v in row.items()}


def _expect_guard_error(fx: dict[str, Any], **overrides: Any) -> None:
    from app.core.db import with_tenant
    from app.modules.v1.moderation import service

    with pytest.raises(AppError) as exc_info:
        with with_tenant(fx["team_id"]) as session:
            service.guard_text(
                session,
                tenant_id=uuid.UUID(fx["team_id"]),
                project_id=uuid.UUID(fx["project_id"]),
                target_type=overrides.get("target_type", "script"),
                target_id=uuid.UUID(fx["episode_id"]),
                text=overrides.get("text", "safe line"),
                direction=overrides.get("direction", "input"),
            )
    assert exc_info.value.code == "VALIDATION_ERROR"
    assert exc_info.value.status_code == 422


def _seed_moderation_route(app_db: ModuleType, tenant_id: str) -> str:
    from app.core.db import with_tenant
    from app.modules.v1.generation.models import (
        ModelPrice,
        ModelRoute,
        Provider,
        ProviderModel,
    )

    tid = uuid.UUID(tenant_id)
    code = f"{P5_PREFIX}mod-{uuid.uuid4().hex[:8]}"
    with with_tenant(tid) as session:
        provider = Provider(
            code=code, name="P5 Moderation", adapter="moderation_mock",
            config={"timeout_s": 5},
        )
        session.add(provider)
        session.flush()
        model = ProviderModel(
            provider_id=provider.id, model_key="p5-mod", display_name="P5 Moderation",
            kind="moderation", defaults={}, capabilities={},
        )
        session.add(model)
        session.flush()
        session.add(
            ModelPrice(
                provider_model_id=model.id, unit="request", unit_price=Decimal("0"),
                credit_rate=Decimal("0"), currency="CNY",
                effective_from=datetime(2020, 1, 1, tzinfo=timezone.utc),
            )
        )
        session.add(
            ModelRoute(
                tenant_id=tid, kind="moderation", purpose="moderation_text",
                provider_model_id=model.id, params={}, priority=10, enabled=True,
            )
        )
    return code


def _review(
    client: TestClient, record_id: str, hdrs: dict[str, str], body: dict[str, Any]
) -> Any:
    return client.post(f"/api/v1/moderation/{record_id}/review", json=body, headers=hdrs)


def test_guard_text_local_blocklist_and_boundaries(
    project_client: TestClient, app_db: ModuleType, blocklist: None
) -> None:
    client = project_client
    fx = _setup(client)
    text_value = "this script contains BLOCK inside"
    rec = _guard(app_db, fx, text_value)
    assert rec["status"] == "blocked"
    assert rec["provider"] == "local_blocklist"
    assert rec["policy_version"] == "v1"
    assert rec["categories"] == [{"category": "local_blocklist"}]
    assert rec["raw"] == {"source": "local_blocklist", "hit": True}
    assert rec["target_type"] == "script" and rec["direction"] == "input"
    assert str(rec["target_id"]) == fx["episode_id"]
    assert str(rec["project_id"]) == fx["project_id"]
    assert rec["reviewed_by"] is None and rec["review_note"] is None
    assert rec["raw_key"] is None
    assert text_value not in json.dumps(rec["raw"])
    assert text_value not in json.dumps(rec["categories"])

    ok = _guard(app_db, fx, "a perfectly calm line")
    assert ok["status"] == "passed" and ok["provider"] == "local"
    assert ok["categories"] == [] and ok["raw"] == {"source": "local", "hit": False}

    _expect_guard_error(fx, target_type="bogus")
    _expect_guard_error(fx, direction="sideways")
    assert len(fetch_all(
        app_db, "SELECT id FROM erik_moderation_record WHERE target_id = :t", t=fx["episode_id"]
    )) == 2


def test_guard_text_provider_route_stores_summary_only(
    project_client: TestClient, app_db: ModuleType
) -> None:
    client = project_client
    fx = _setup(client)
    code = _seed_moderation_route(app_db, fx["team_id"])
    blocked = _guard(app_db, fx, "BLOCK")
    assert blocked["status"] == "blocked" and blocked["provider"] == code
    assert blocked["policy_version"] == "v1"
    assert blocked["categories"] == [{"category": "mock_block", "confidence": 1.0}]
    assert blocked["raw"] == {
        "source": "provider", "provider_code": code, "passed": False, "category_count": 1
    }
    assert "BLOCK" not in json.dumps(blocked["raw"])
    assert "BLOCK" not in json.dumps(blocked["categories"])

    passed = _guard(app_db, fx, "plain calm text", direction="output")
    assert passed["status"] == "passed" and passed["provider"] == code
    assert passed["direction"] == "output"
    assert passed["categories"] == []
    assert passed["raw"] == {
        "source": "provider", "provider_code": code, "passed": True, "category_count": 0
    }
    assert "plain calm text" not in json.dumps(passed["raw"])


def test_queue_list_filter_and_review_flow(
    project_client: TestClient, app_db: ModuleType, blocklist: None
) -> None:
    client = project_client
    fx = _setup(client)
    blocked = _guard(app_db, fx, "blocked line BLOCK")
    manual = _guard(app_db, fx, "manual review BLOCK")
    _guard(app_db, fx, "safe line")
    with app_db.engine.begin() as conn:
        conn.execute(
            text("UPDATE erik_moderation_record SET status = 'manual_review' WHERE id = :id"),
            {"id": manual["id"]},
        )

    queue = client.get("/api/v1/moderation/queue", headers=fx["hdrs"])
    expect(queue, 200)
    items = queue.json()
    assert len(items) == 1
    item = items[0]
    assert set(item) == RECORD_KEYS
    assert item["id"] == blocked["id"]
    assert item["project_id"] == fx["project_id"]
    assert item["target_type"] == "script" and item["target_id"] == fx["episode_id"]
    assert item["direction"] == "input" and item["status"] == "blocked"
    assert item["provider"] == "local_blocklist" and item["policy_version"] == "v1"
    assert item["categories"] == [{"category": "local_blocklist"}]
    assert item["raw"] == {"source": "local_blocklist", "hit": True}
    assert item["reviewed_by"] is None and item["review_note"] is None
    assert item["created_at"]
    manual_items = client.get(
        "/api/v1/moderation/queue?status=manual_review", headers=fx["hdrs"]
    )
    expect(manual_items, 200)
    assert [i["id"] for i in manual_items.json()] == [manual["id"]]
    expect(
        client.get("/api/v1/moderation/queue?status=passed", headers=fx["hdrs"]),
        422,
        "VALIDATION_ERROR",
    )

    reviewer, rtokens, _ = member(client, app_db, fx["team_id"], "reviewer")
    rhdrs = headers(rtokens, fx["team_id"])
    expect(client.get("/api/v1/moderation/queue", headers=rhdrs), 200)
    reviewed = _review(
        client, blocked["id"], rhdrs, {"decision": "pass", "note": "safe after review"}
    )
    expect(reviewed, 200)
    body = reviewed.json()
    assert set(body) == RECORD_KEYS
    assert body["id"] == blocked["id"] and body["status"] == "passed"
    assert body["reviewed_by"] == reviewer["id"]
    assert body["review_note"] == "safe after review"
    empty = client.get("/api/v1/moderation/queue", headers=fx["hdrs"])
    expect(empty, 200)
    assert empty.json() == []

    review_audits = audits(app_db, fx["team_id"], "moderation.review")
    assert len(review_audits) == 1
    assert str(review_audits[0].actor_id) == reviewer["id"]
    assert str(review_audits[0].target_id) == blocked["id"]
    assert review_audits[0].meta == {
        "record_id": blocked["id"], "status": "passed", "decision": "pass"
    }
    assert_clean(review_audits[0].meta)
    assert "safe after review" not in json.dumps(review_audits[0].meta)
    expect(_review(client, blocked["id"], rhdrs, {"decision": "block"}), 409, "STATE_CONFLICT")

    blocked_again = _review(client, manual["id"], fx["hdrs"], {"decision": "block"})
    expect(blocked_again, 200)
    final = blocked_again.json()
    assert final["status"] == "blocked" and final["review_note"] is None
    assert final["reviewed_by"] == fx["owner"]["id"]
    assert len(audits(app_db, fx["team_id"], "moderation.review")) == 2
    now_blocked = client.get("/api/v1/moderation/queue", headers=fx["hdrs"])
    expect(now_blocked, 200)
    assert [i["id"] for i in now_blocked.json()] == [manual["id"]]


def test_queue_review_permissions_validation_and_isolation(
    project_client: TestClient, app_db: ModuleType, blocklist: None
) -> None:
    client = project_client
    fx = _setup(client)
    rec = _guard(app_db, fx, "blocked BFORE review BLOCK")
    url = "/api/v1/moderation/queue"
    expect(client.get(url), 401)
    expect(_review(client, rec["id"], {}, {"decision": "pass"}), 401)

    viewer, vtokens, _ = member(client, app_db, fx["team_id"], "viewer")
    vhdrs = headers(vtokens, fx["team_id"])
    expect(client.get(url, headers=vhdrs), 403, "FORBIDDEN")
    expect(_review(client, rec["id"], vhdrs, {"decision": "pass"}), 403, "FORBIDDEN")
    _, etokens, _ = member(client, app_db, fx["team_id"], "editor")
    expect(client.get(url, headers=headers(etokens, fx["team_id"])), 200)

    for bad in (
        {},
        {"decision": "maybe"},
        {"decision": "pass", "extra": 1},
        {"decision": "pass", "note": "x" * 2001},
    ):
        expect(_review(client, rec["id"], fx["hdrs"], bad), 422, "VALIDATION_ERROR")
    expect(
        _review(client, str(uuid.uuid4()), fx["hdrs"], {"decision": "pass"}),
        404,
        "NOT_FOUND",
    )

    other = _setup(client, "MQ2")
    other_rec = _guard(app_db, other, "other tenant BLOCK")
    owner_list = client.get(url, headers=fx["hdrs"])
    expect(owner_list, 200)
    ids = [i["id"] for i in owner_list.json()]
    assert rec["id"] in ids and other_rec["id"] not in ids
    expect(
        _review(client, other_rec["id"], fx["hdrs"], {"decision": "pass"}),
        404,
        "NOT_FOUND",
    )
    other_list = client.get(url, headers=other["hdrs"])
    expect(other_list, 200)
    assert [i["id"] for i in other_list.json()] == [other_rec["id"]]
