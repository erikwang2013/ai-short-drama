# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Integration tests for feature switch guards on business entry points."""

from __future__ import annotations

from decimal import Decimal
from types import ModuleType
from typing import Any

import pytest
from captions_test_support import (
    make_upload,
    overlays,
    patch_asr,
    run_caption_worker,
    transcribe,
)
from captions_test_support import seed_episode as seed_caption_episode
from fastapi.testclient import TestClient
from feature_switches_test_support import (
    admin_ctx,
    clean_email,
    expect_disabled,
    set_switch,
)
from feature_switches_test_support import switches_env as switches_env
from project_test_support import (
    audits,
    expect,
    headers,
    owner_team,
    scalar,
)
from render_test_support import (
    audit_rows,
    insert_upload,
    job_row,
    post_export,
    run_export_worker,
)
from render_test_support import seed_episode as seed_render_episode
from script_test_support import attempts, post_structure, task_row
from script_test_support import seed_episode as seed_script_episode
from sqlalchemy import text
from storyboard_gen_test_support import (
    post_episode_generate,
    post_scene_generate,
)
from storyboard_gen_test_support import run_worker as run_storyboard_worker
from storyboard_gen_test_support import seed_episode as seed_storyboard_episode

from app.core.errors import AppError

SwitchEnv = tuple[TestClient, list[dict[str, Any]], Any]


def test_registration_switch_blocks_and_reenables(
    switches_env: SwitchEnv, app_db: ModuleType
) -> None:
    client, _calls, mailer = switches_env
    admin_hdrs, _admin, _tenant = admin_ctx(client, app_db)
    sent_before = len(mailer.sent)
    blocked_email = clean_email("blocked-reg")

    set_switch(client, admin_hdrs, "registration", False)
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": blocked_email, "password": "CorrectHorse!1", "display_name": "Blocked"},
    )
    expect_disabled(resp, "registration")
    assert (
        scalar(
            app_db,
            "SELECT count(*) FROM erik_app_user WHERE email = :e",
            e=blocked_email,
        )
        == 0
    )
    assert len(mailer.sent) == sent_before

    set_switch(client, admin_hdrs, "registration", True)
    ok = client.post(
        "/api/v1/auth/register",
        json={"email": blocked_email, "password": "CorrectHorse!1", "display_name": "Blocked"},
    )
    expect(ok, 201)


def test_tenant_creation_switch_blocks_and_reenables(
    switches_env: SwitchEnv, app_db: ModuleType
) -> None:
    client, _calls, _mailer = switches_env
    admin_hdrs, _admin, _tenant = admin_ctx(client, app_db)
    name = "Blocked Studio"

    set_switch(client, admin_hdrs, "tenant_creation", False)
    resp = client.post(
        "/api/v1/tenants", json={"name": name, "type": "team"}, headers=admin_hdrs
    )
    expect_disabled(resp, "tenant_creation")
    assert scalar(app_db, "SELECT count(*) FROM erik_tenant WHERE name = :n", n=name) == 0

    set_switch(client, admin_hdrs, "tenant_creation", True)
    ok = client.post(
        "/api/v1/tenants", json={"name": name, "type": "team"}, headers=admin_hdrs
    )
    expect(ok, 201)


def test_member_invite_switch_blocks_and_reenables(
    switches_env: SwitchEnv, app_db: ModuleType
) -> None:
    client, _calls, mailer = switches_env
    admin_hdrs, _admin, admin_tenant = admin_ctx(client, app_db)
    sent_before = len(mailer.sent)
    invite_email = clean_email("invitee")

    set_switch(client, admin_hdrs, "member_invite", False)
    resp = client.post(
        "/api/v1/tenants/current/members",
        json={"email": invite_email, "role": "editor"},
        headers=admin_hdrs,
    )
    expect_disabled(resp, "member_invite")
    assert (
        scalar(
            app_db,
            "SELECT count(*) FROM erik_tenant_invite WHERE tenant_id = :t AND email = :e",
            t=admin_tenant,
            e=invite_email,
        )
        == 0
    )
    assert len(mailer.sent) == sent_before

    set_switch(client, admin_hdrs, "member_invite", True)
    ok = client.post(
        "/api/v1/tenants/current/members",
        json={"email": invite_email, "role": "editor"},
        headers=admin_hdrs,
    )
    expect(ok, 201)
    assert len(mailer.sent) == sent_before + 1


def test_file_upload_switch_blocks_presign_and_complete(
    switches_env: SwitchEnv, app_db: ModuleType
) -> None:
    client, _calls, _mailer = switches_env
    admin_hdrs, _admin, _tenant = admin_ctx(client, app_db)
    owner, tokens, team_id = owner_team(client, "UploadSwitch")
    owner_hdrs = headers(tokens, team_id)
    payload = {
        "filename": "hero.png",
        "content_type": "image/png",
        "size": 1024,
        "purpose": "asset_ref",
    }

    set_switch(client, admin_hdrs, "file_upload", False)
    expect_disabled(
        client.post("/api/v1/uploads/presign", json=payload, headers=owner_hdrs),
        "file_upload",
    )
    assert scalar(app_db, "SELECT count(*) FROM erik_upload WHERE tenant_id = :t", t=team_id) == 0
    with app_db.engine.begin() as conn:
        pending_id = conn.execute(
            text(
                "INSERT INTO erik_upload (tenant_id, storage_key, filename, content_type, "
                "size_bytes, purpose, status, created_by) VALUES (:t, :k, 'hero.png', "
                "'image/png', 1024, 'asset_ref', 'pending', :u) RETURNING id"
            ),
            {"t": team_id, "k": f"tenants/{team_id}/pending.png", "u": owner["id"]},
        ).scalar_one()
    expect_disabled(
        client.post(f"/api/v1/uploads/{pending_id}/complete", headers=owner_hdrs),
        "file_upload",
    )
    assert (
        scalar(app_db, "SELECT status FROM erik_upload WHERE id = :i", i=pending_id) == "pending"
    )

    set_switch(client, admin_hdrs, "file_upload", True)
    ok = client.post("/api/v1/uploads/presign", json=payload, headers=owner_hdrs)
    expect(ok, 201)
    assert scalar(app_db, "SELECT count(*) FROM erik_upload WHERE tenant_id = :t", t=team_id) == 2


def test_llm_generation_switch_blocks_requests_and_worker(
    switches_env: SwitchEnv, app_db: ModuleType
) -> None:
    client, calls, _mailer = switches_env
    admin_hdrs, _admin, _tenant = admin_ctx(client, app_db)
    script_fx = seed_script_episode(client, app_db, suffix="SwScript")
    board_fx = seed_storyboard_episode(client, app_db, suffix="SwBoard")

    set_switch(client, admin_hdrs, "llm_generation", False)
    expect_disabled(post_structure(client, script_fx), "llm_generation")
    assert (
        scalar(
            app_db,
            "SELECT count(*) FROM erik_generation_task WHERE episode_id = :e",
            e=script_fx["episode_id"],
        )
        == 0
    )
    assert (
        scalar(
            app_db,
            "SELECT count(*) FROM erik_moderation_record WHERE target_id = :e",
            e=script_fx["episode_id"],
        )
        == 0
    )
    assert audits(app_db, script_fx["team_id"], "script.structure_requested") == []

    expect_disabled(post_scene_generate(client, board_fx), "llm_generation")
    expect_disabled(post_episode_generate(client, board_fx), "llm_generation")
    assert (
        scalar(
            app_db,
            "SELECT count(*) FROM erik_generation_task WHERE episode_id = :e",
            e=board_fx["episode_id"],
        )
        == 0
    )
    assert audits(app_db, board_fx["team_id"], "storyboard.generate_requested") == []
    assert calls == []

    set_switch(client, admin_hdrs, "llm_generation", True)
    accepted = post_structure(client, script_fx)
    expect(accepted, 202)
    assert task_row(app_db, accepted.json()["task_id"])["status"] == "queued"
    scene_resp = post_scene_generate(client, board_fx)
    expect(scene_resp, 202)
    board_task_id = scene_resp.json()["task_id"]
    assert [call["name"] for call in calls] == [
        "script.structure_episode",
        "storyboard.generate_scene",
    ]

    set_switch(client, admin_hdrs, "llm_generation", False)
    run_storyboard_worker(board_task_id)
    task = task_row(app_db, board_task_id)
    assert (task["status"], task["error_code"], task["error"]) == (
        "failed",
        "feature_disabled",
        "Feature 'llm_generation' is currently disabled",
    )
    assert task["finished_at"] is not None
    assert attempts(app_db, board_task_id) == []
    failed = audits(app_db, board_fx["team_id"], "storyboard.generate_failed")
    assert len(failed) == 1
    assert failed[0].meta["error_code"] == "feature_disabled"


def test_asr_captions_switch_blocks_request_and_worker(
    switches_env: SwitchEnv, app_db: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, calls, _mailer = switches_env
    admin_hdrs, _admin, _tenant = admin_ctx(client, app_db)
    fx = seed_caption_episode(client, app_db, suffix="SwCap")
    upload = make_upload(app_db, fx)

    set_switch(client, admin_hdrs, "asr_captions", False)
    expect_disabled(transcribe(client, fx, upload["id"]), "asr_captions")
    assert (
        scalar(
            app_db,
            "SELECT count(*) FROM erik_generation_task WHERE episode_id = :e",
            e=fx["episode_id"],
        )
        == 0
    )
    assert audits(app_db, fx["team_id"], "captions.transcribe_requested") == []
    assert calls == []

    set_switch(client, admin_hdrs, "asr_captions", True)
    accepted = transcribe(client, fx, upload["id"])
    expect(accepted, 202)
    task_id = accepted.json()["task_id"]
    assert calls == [{"name": "captions.transcribe", "args": [task_id], "queue": "audio"}]

    def _no_provider(runtime: Any, req: Any) -> Any:
        raise AssertionError("provider called")

    patch_asr(monkeypatch, _no_provider)
    set_switch(client, admin_hdrs, "asr_captions", False)
    run_caption_worker(task_id)
    task = task_row(app_db, task_id)
    assert (task["status"], task["error_code"], task["error"]) == (
        "failed",
        "feature_disabled",
        "Feature 'asr_captions' is currently disabled",
    )
    assert task["finished_at"] is not None
    assert attempts(app_db, task_id) == []
    assert overlays(app_db, fx["episode_id"]) == []
    failed = audits(app_db, fx["team_id"], "captions.failed")
    assert len(failed) == 1
    assert failed[0].meta["error_code"] == "feature_disabled"


def test_video_export_switch_blocks_request_and_worker(
    switches_env: SwitchEnv, app_db: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, calls, _mailer = switches_env
    admin_hdrs, _admin, _tenant = admin_ctx(client, app_db)
    ctx = seed_render_episode(client, "SwExport")
    upload = insert_upload(app_db, ctx)
    payload = {"source_upload_id": upload["id"], "platform": "douyin"}

    set_switch(client, admin_hdrs, "video_export", False)
    expect_disabled(post_export(client, ctx, payload), "video_export")
    assert (
        scalar(
            app_db,
            "SELECT count(*) FROM erik_render_job WHERE episode_id = :e",
            e=ctx["episode_id"],
        )
        == 0
    )
    assert audit_rows(app_db, ctx["tenant_id"], "render.export_requested") == []
    assert calls == []

    set_switch(client, admin_hdrs, "video_export", True)
    accepted = post_export(client, ctx, payload)
    expect(accepted, 202)
    job_id = accepted.json()["id"]
    assert calls == [{"name": "render.export", "args": [job_id], "queue": "render"}]

    from app.modules.v1.render import export_service

    def _no_render(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("render pipeline called")

    monkeypatch.setattr(export_service, "_render", _no_render)
    set_switch(client, admin_hdrs, "video_export", False)
    run_export_worker(job_id)
    row = job_row(app_db, job_id)
    assert row.status == "failed"
    assert row.output_url is None
    assert row.error.startswith("feature_disabled: ")
    assert row.finished_at is not None
    failed = audit_rows(app_db, ctx["tenant_id"], "render.failed")
    assert len(failed) == 1
    assert failed[0].meta["error_code"] == "feature_disabled"


def test_billing_hold_switch_blocks_holds_but_allows_settle_and_release(
    switches_env: SwitchEnv, app_db: ModuleType
) -> None:
    from billing_test_support import make_task, seed_billing_fixture

    from app.core.db import with_tenant
    from app.modules.v1.billing import service

    client, _calls, _mailer = switches_env
    admin_hdrs, _admin, _tenant = admin_ctx(client, app_db)
    fx = seed_billing_fixture(app_db, balance="100.00")
    tid = fx["tenant_id"]
    task1 = make_task(app_db, fx)
    task2 = make_task(app_db, fx)

    set_switch(client, admin_hdrs, "billing_hold", False)
    with pytest.raises(AppError) as exc_info:
        with with_tenant(tid) as session:
            service.create_hold(session, tenant_id=tid, task_id=task1, amount=10)
    assert (exc_info.value.code, exc_info.value.status_code) == ("FEATURE_DISABLED", 503)
    assert exc_info.value.details == {"switch": "billing_hold"}
    assert scalar(app_db, "SELECT count(*) FROM erik_credit_hold WHERE tenant_id = :t", t=tid) == 0

    set_switch(client, admin_hdrs, "billing_hold", True)
    with with_tenant(tid) as session:
        hold1 = service.create_hold(session, tenant_id=tid, task_id=task1, amount=10)
        hold2 = service.create_hold(session, tenant_id=tid, task_id=task2, amount=5)
        assert (hold1.status, hold2.status) == ("held", "held")

    set_switch(client, admin_hdrs, "billing_hold", False)
    with with_tenant(tid) as session:
        settled = service.settle_hold(
            session, tenant_id=tid, task_id=task1, actual_credits=5
        )
        released = service.release_hold(session, tenant_id=tid, task_id=task2)
        assert (settled.status, released.status) == ("settled", "released")
        assert service.available_credits(session, tid) == Decimal("95.00")
