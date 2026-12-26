# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Shared helpers and fixtures for upload integration tests."""

import base64
import json
import os
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from types import ModuleType
from typing import Any

import boto3
import pytest
from botocore.config import Config
from botocore.exceptions import ClientError
from fastapi.testclient import TestClient
from redis import Redis
from sqlalchemy import text

from app.core.config import get_settings
from app.main import create_app

REDIS_DB15 = "redis://127.0.0.1:6379/15"
TEST_EMAIL_DOMAIN = "@example.test"
PASSWORD = "CorrectHorse!1"
S3_ENDPOINT = "http://127.0.0.1:9000"
S3_PUBLIC_ORIGIN = "http://127.0.0.1:8090"
S3_BUCKET = "media"
MINIO_USER = "minioadmin"
MINIO_PASSWORD = "minioadmin"

ENV = {
    "APP_ENV": "test",
    "REDIS_URL": REDIS_DB15,
    "RABBITMQ_URL": "amqp://guest:guest@127.0.0.1:5672//",
    "S3_ENDPOINT": S3_ENDPOINT,
    "S3_ACCESS_KEY": MINIO_USER,
    "S3_SECRET_KEY": MINIO_PASSWORD,
    "S3_BUCKET": S3_BUCKET,
    "S3_PUBLIC_ORIGIN": S3_PUBLIC_ORIGIN,
    "S3_PRESIGN_MODE": "post",
    "MEDIA_SIGN_SECRET": "test-sign-secret",
    "JWT_SECRET": "test-jwt-secret-0123456789abcdef0123456789abcdef",
    "APP_BASE_URL": "https://drama.example.test",
}


@contextmanager
def presign_mode(mode: str) -> Iterator[None]:
    """Temporarily override S3_PRESIGN_MODE (get_storage cache keys include it)."""
    saved = os.environ.get("S3_PRESIGN_MODE")
    os.environ["S3_PRESIGN_MODE"] = mode
    get_settings.cache_clear()
    try:
        yield
    finally:
        if saved is None:
            os.environ.pop("S3_PRESIGN_MODE", None)
        else:
            os.environ["S3_PRESIGN_MODE"] = saved
        get_settings.cache_clear()


def minio() -> Any:
    return boto3.client(
        "s3",
        endpoint_url=S3_ENDPOINT,
        aws_access_key_id=MINIO_USER,
        aws_secret_access_key=MINIO_PASSWORD,
        region_name="us-east-1",
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


def ensure_bucket() -> None:
    client = minio()
    try:
        client.head_bucket(Bucket=S3_BUCKET)
    except ClientError:
        client.create_bucket(Bucket=S3_BUCKET)


def _delete_prefixes(prefixes: list[str]) -> None:
    if not prefixes:
        return
    client = minio()
    for prefix in prefixes:
        keys: list[str] = []
        paginator = client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=S3_BUCKET, Prefix=prefix):
            keys.extend(obj["Key"] for obj in page.get("Contents", []))
        if keys:
            client.delete_objects(
                Bucket=S3_BUCKET,
                Delete={"Objects": [{"Key": key} for key in keys], "Quiet": True},
            )


def _clear_redis_keys() -> None:
    client = Redis.from_url(REDIS_DB15, decode_responses=True)
    try:
        keys = list(client.scan_iter(match=f"rl:*{TEST_EMAIL_DOMAIN}*"))
        keys += list(client.scan_iter(match="ent:*"))
        if keys:
            client.delete(*keys)
    finally:
        client.close()


def _test_tenant_ids(app_db: ModuleType) -> list[str]:
    with app_db.engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT DISTINCT t.id FROM erik_tenant t "
                "JOIN erik_tenant_member tm ON tm.tenant_id = t.id "
                "JOIN erik_app_user u ON u.id = tm.user_id "
                "WHERE u.email LIKE :pattern OR u.pending_email LIKE :pattern"
            ),
            {"pattern": f"%{TEST_EMAIL_DOMAIN}"},
        ).all()
    return [str(row[0]) for row in rows]


def _cleanup(app_db: ModuleType) -> None:
    _delete_prefixes([f"tenants/{tid}/" for tid in _test_tenant_ids(app_db)])
    pattern = f"%{TEST_EMAIL_DOMAIN}"
    subquery = (
        "SELECT tm.tenant_id FROM erik_tenant_member tm "
        "JOIN erik_app_user u ON u.id = tm.user_id "
        "WHERE u.email LIKE :pattern OR u.pending_email LIKE :pattern"
    )
    with app_db.engine.begin() as conn:
        for table in ("erik_quota_usage", "erik_upload"):
            conn.execute(
                text(f"DELETE FROM {table} WHERE tenant_id IN ({subquery})"),
                {"pattern": pattern},
            )
        conn.execute(
            text(f"DELETE FROM erik_tenant WHERE id IN ({subquery})"),
            {"pattern": pattern},
        )
        conn.execute(
            text(
                "DELETE FROM erik_app_user "
                "WHERE email LIKE :pattern OR pending_email LIKE :pattern"
            ),
            {"pattern": pattern},
        )


@pytest.fixture()
def upload_client(pg_url: str, app_db: ModuleType) -> Iterator[TestClient]:
    saved = {key: os.environ.get(key) for key in ENV}
    os.environ.update(ENV)
    get_settings.cache_clear()
    ensure_bucket()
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


@pytest.fixture(autouse=True)
def sent_tasks(
    upload_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> list[dict[str, Any]]:
    from app.workers.celery_app import celery_app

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
    return calls


def email() -> str:
    return f"upload-{uuid.uuid4().hex}{TEST_EMAIL_DOMAIN}"


def register(client: TestClient, addr: str) -> dict[str, Any]:
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": addr, "password": PASSWORD, "display_name": "Upload User"},
    )
    assert resp.status_code == 201, resp.text
    body: dict[str, Any] = resp.json()
    return body


def login(client: TestClient, addr: str) -> dict[str, Any]:
    resp = client.post("/api/v1/auth/login", json={"email": addr, "password": PASSWORD})
    assert resp.status_code == 200, resp.text
    body: dict[str, Any] = resp.json()
    return body


def headers(tokens: dict[str, Any], tenant_id: str | None = None) -> dict[str, str]:
    out = {"Authorization": f"Bearer {tokens['access_token']}"}
    if tenant_id is not None:
        out["X-Tenant-Id"] = tenant_id
    return out


def owner_team(
    client: TestClient, suffix: str = "A1"
) -> tuple[dict[str, Any], dict[str, Any], str]:
    addr = email()
    user = register(client, addr)
    tokens = login(client, addr)
    resp = client.post(
        "/api/v1/tenants",
        json={"name": f"{suffix} Studio", "type": "team"},
        headers=headers(tokens),
    )
    assert resp.status_code == 201, resp.text
    tid: str = resp.json()["id"]
    return user, tokens, tid


def member(
    client: TestClient, app_db: ModuleType, team_id: str, role: str
) -> tuple[dict[str, Any], dict[str, Any]]:
    addr = email()
    user = register(client, addr)
    tokens = login(client, addr)
    with app_db.engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO erik_tenant_member (tenant_id, user_id, role) "
                "VALUES (:t, :u, :r)"
            ),
            {"t": team_id, "u": user["id"], "r": role},
        )
    return user, tokens


def presign(client: TestClient, hdrs: dict[str, str], **overrides: Any) -> Any:
    payload: dict[str, Any] = {
        "filename": "hero.png",
        "content_type": "image/png",
        "size": 1024,
        "purpose": "asset_ref",
    }
    payload.update(overrides)
    return client.post("/api/v1/uploads/presign", json=payload, headers=hdrs)


def rows(app_db: ModuleType, sql: str, **params: Any) -> list[Any]:
    with app_db.engine.connect() as conn:
        return list(conn.execute(text(sql), params).all())


def scalar(app_db: ModuleType, sql: str, **params: Any) -> Any:
    with app_db.engine.connect() as conn:
        return conn.execute(text(sql), params).scalar()


def put_object(key: str, data: bytes, content_type: str = "image/png") -> None:
    minio().put_object(Bucket=S3_BUCKET, Key=key, Body=data, ContentType=content_type)


def policy(fields: dict[str, str]) -> dict[str, Any]:
    raw = fields.get("policy") or fields.get("Policy")
    assert raw, fields
    decoded = json.loads(base64.b64decode(raw))
    assert isinstance(decoded, dict)
    return decoded


def has_condition(pol: dict[str, Any], expected: Any) -> bool:
    return any(condition == expected for condition in pol["conditions"])
