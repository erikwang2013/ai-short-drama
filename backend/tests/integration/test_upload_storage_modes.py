# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Integration tests for dual-mode presigned uploads, bucket init and S3 endpoint config."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from types import ModuleType
from typing import Any

import httpx
import pytest
from botocore.exceptions import ClientError
from fastapi.testclient import TestClient
from upload_test_support import (
    ENV,
    S3_BUCKET,
    S3_ENDPOINT,
    S3_PUBLIC_ORIGIN,
    headers,
    minio,
    owner_team,
    presign,
    presign_mode,
    rows,
)
from upload_test_support import sent_tasks as sent_tasks
from upload_test_support import upload_client as upload_client

from app.core.config import get_settings
from app.core.storage import Storage
from scripts.init_storage import init_storage

BACKEND_DIR = Path(__file__).resolve().parents[2]


@contextmanager
def _env_override(**values: str) -> Iterator[None]:
    saved = {key: os.environ.get(key) for key in values}
    os.environ.update(values)
    get_settings.cache_clear()
    try:
        yield
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        get_settings.cache_clear()


def _delete_bucket(client: Any, bucket: str, keys: list[str]) -> None:
    for key in keys:
        client.delete_object(Bucket=bucket, Key=key)
    client.delete_bucket(Bucket=bucket)


def test_presigned_post_upload_through_nginx_end_to_end(
    upload_client: TestClient, app_db: ModuleType, sent_tasks: list[dict[str, Any]]
) -> None:
    client = upload_client
    _user, tokens, team_id = owner_team(client)
    hdrs = headers(tokens, team_id)
    resp = presign(client, hdrs, size=2048)
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["method"] == "POST" and body["headers"] == {}
    assert body["upload_url"] == f"{S3_PUBLIC_ORIGIN}/{S3_BUCKET}"

    payload = b"\x89PNG\r\n\x1a\n" + b"x" * 100
    uploaded = httpx.post(
        body["upload_url"],
        data=body["fields"],
        files={"file": ("hero.png", payload, "image/png")},
        timeout=30,
    )
    assert uploaded.status_code in (200, 204), uploaded.text
    head = minio().head_object(Bucket=S3_BUCKET, Key=body["storage_key"])
    assert head["ContentLength"] == len(payload)
    assert head["ContentType"] == "image/png"

    done = client.post(f"/api/v1/uploads/{body['upload_id']}/complete", headers=hdrs)
    assert done.status_code == 200, done.text
    assert done.json() == {"status": "scanning"}
    assert sent_tasks == [
        {"name": "upload.scan", "args": [body["upload_id"]], "queue": "moderation"}
    ]
    row = rows(
        app_db,
        "SELECT status, size_bytes FROM erik_upload WHERE id = :id",
        id=body["upload_id"],
    )[0]
    assert row.status == "scanning" and int(row.size_bytes) == len(payload)


def test_presigned_put_upload_through_nginx_end_to_end(
    upload_client: TestClient, app_db: ModuleType, sent_tasks: list[dict[str, Any]]
) -> None:
    client = upload_client
    _user, tokens, team_id = owner_team(client)
    hdrs = headers(tokens, team_id)
    with presign_mode("put"):
        resp = presign(client, hdrs, size=2048)
        assert resp.status_code == 201, resp.text
        body = resp.json()
        key = body["storage_key"]
        assert body["method"] == "PUT"
        assert body["headers"] == {"Content-Type": "image/png"}
        assert body["fields"] == {}
        assert body["upload_url"].startswith(f"{S3_PUBLIC_ORIGIN}/{S3_BUCKET}/{key}?")
        assert "X-Amz-Signature=" in body["upload_url"]

        payload = b"\x89PNG\r\n\x1a\n" + b"y" * 50
        uploaded = httpx.put(
            body["upload_url"], content=payload, headers=body["headers"], timeout=30
        )
        assert uploaded.status_code == 200, uploaded.text
        head = minio().head_object(Bucket=S3_BUCKET, Key=key)
        assert head["ContentLength"] == len(payload)
        assert head["ContentType"] == "image/png"

        done = client.post(f"/api/v1/uploads/{body['upload_id']}/complete", headers=hdrs)
        assert done.status_code == 200, done.text
        assert done.json() == {"status": "scanning"}
    assert sent_tasks == [
        {"name": "upload.scan", "args": [body["upload_id"]], "queue": "moderation"}
    ]
    row = rows(
        app_db,
        "SELECT status, size_bytes FROM erik_upload WHERE id = :id",
        id=body["upload_id"],
    )[0]
    assert row.status == "scanning" and int(row.size_bytes) == len(payload)


def test_presigned_put_does_not_bound_size_but_complete_rejects_oversize(
    upload_client: TestClient, app_db: ModuleType, sent_tasks: list[dict[str, Any]]
) -> None:
    client = upload_client
    _user, tokens, team_id = owner_team(client)
    hdrs = headers(tokens, team_id)
    with presign_mode("put"):
        resp = presign(client, hdrs, size=10)
        assert resp.status_code == 201, resp.text
        body = resp.json()
        uploaded = httpx.put(
            body["upload_url"], content=b"x" * 11, headers=body["headers"], timeout=30
        )
        assert uploaded.status_code == 200, uploaded.text
        too_large = client.post(
            f"/api/v1/uploads/{body['upload_id']}/complete", headers=hdrs
        )
        assert too_large.status_code == 422, too_large.text
        assert too_large.json()["code"] == "UPLOAD_TOO_LARGE"
    row = rows(
        app_db,
        "SELECT status, size_bytes FROM erik_upload WHERE id = :id",
        id=body["upload_id"],
    )[0]
    assert row.status == "pending" and int(row.size_bytes) == 10
    assert sent_tasks == []


def test_init_storage_is_idempotent_and_grants_public_read(
    upload_client: TestClient,
) -> None:
    client = minio()
    bucket = f"init-pub-{uuid.uuid4().hex[:12]}"
    key = "probe/object.txt"
    body = b"public-read-check"
    with _env_override(S3_BUCKET=bucket):
        first = init_storage(public_read=True)
        assert first == {
            "bucket": bucket,
            "endpoint": S3_ENDPOINT,
            "created": True,
            "exists": False,
            "public_read": True,
        }
        second = init_storage(public_read=True)
        assert second["created"] is False and second["exists"] is True
        policy_doc = json.loads(client.get_bucket_policy(Bucket=bucket)["Policy"])
        statement = policy_doc["Statement"][0]
        actions = statement["Action"]
        assert "s3:GetObject" in (actions if isinstance(actions, list) else [actions])
        assert f"arn:aws:s3:::{bucket}/*" in statement["Resource"]
    try:
        client.put_object(Bucket=bucket, Key=key, Body=body)
        anonymous = httpx.get(f"{S3_ENDPOINT}/{bucket}/{key}", timeout=10)
        assert anonymous.status_code == 200, anonymous.text
        assert anonymous.content == body
    finally:
        _delete_bucket(client, bucket, [key])


def test_init_storage_without_public_read_keeps_bucket_private(
    upload_client: TestClient,
) -> None:
    client = minio()
    bucket = f"init-priv-{uuid.uuid4().hex[:12]}"
    key = "probe/object.txt"
    with _env_override(S3_BUCKET=bucket):
        result = init_storage(public_read=False)
        assert result["created"] is True and result["public_read"] is False
    try:
        client.put_object(Bucket=bucket, Key=key, Body=b"private")
        anonymous = httpx.get(f"{S3_ENDPOINT}/{bucket}/{key}", timeout=10)
        assert anonymous.status_code == 403
        with pytest.raises(ClientError):
            client.get_bucket_policy(Bucket=bucket)
    finally:
        _delete_bucket(client, bucket, [key])


def test_ensure_bucket_on_media_sets_gateway_policy(upload_client: TestClient) -> None:
    result = init_storage(public_read=True)
    assert result["bucket"] == S3_BUCKET and result["created"] is False
    policy = minio().get_bucket_policy(Bucket=S3_BUCKET)["Policy"]
    assert "s3:GetObject" in policy
    assert f"arn:aws:s3:::{S3_BUCKET}/*" in policy


def test_init_storage_cli_outputs_json_and_fails_nonzero(upload_client: TestClient) -> None:
    env = {
        **os.environ,
        **ENV,
        "DATABASE_URL": os.environ.get(
            "DATABASE_URL", "postgresql+psycopg://app:app@127.0.0.1:6432/postgres"
        ),
    }
    ok = subprocess.run(
        [sys.executable, "scripts/init_storage.py"],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
    )
    assert ok.returncode == 0, ok.stderr
    assert json.loads(ok.stdout) == {
        "ok": True,
        "bucket": S3_BUCKET,
        "endpoint": S3_ENDPOINT,
        "created": False,
        "exists": True,
        "public_read": True,
    }
    bad = subprocess.run(
        [sys.executable, "scripts/init_storage.py"],
        cwd=BACKEND_DIR,
        env={**env, "S3_BUCKET": ""},
        capture_output=True,
        text=True,
    )
    assert bad.returncode != 0
    assert json.loads(bad.stderr)["ok"] is False


def test_storage_abstraction_uses_configured_endpoint_path_style(
    upload_client: TestClient,
) -> None:
    # Same local MinIO via S3_ENDPOINT, nginx upload proxy via custom S3_PUBLIC_ORIGIN.
    # erikwang2013/oss is S3-compatible too; it was not run live in this environment.
    key = f"tenants/storage-abstraction/{uuid.uuid4().hex}.bin"
    with _env_override(
        S3_ENDPOINT="http://127.0.0.1:9000",
        S3_UPSTREAM="minio:9000",
        S3_PUBLIC_ORIGIN="http://localhost:8090",
        S3_PRESIGN_MODE="put",
    ):
        storage = Storage()
        data = b"storage-abstraction"
        storage.put(key, data, "application/octet-stream")
        try:
            assert storage.get(key) == data
            assert storage.head(key) == {
                "size": len(data),
                "content_type": "application/octet-stream",
            }
            presigned = storage.presign_put(key, "application/octet-stream", 1024)
            assert presigned["url"].startswith(
                f"http://localhost:8090/{S3_BUCKET}/{key}?"
            )
            uploaded = httpx.put(
                presigned["url"],
                content=b"via-nginx",
                headers=presigned["headers"],
                timeout=30,
            )
            assert uploaded.status_code == 200, uploaded.text
            assert storage.head(key) == {
                "size": len(b"via-nginx"),
                "content_type": "application/octet-stream",
            }
        finally:
            storage.delete([key])
    assert storage.head(key) is None
