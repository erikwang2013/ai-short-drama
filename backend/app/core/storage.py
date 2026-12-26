"""Object storage boundary (boto3 S3-compatible) and storage quota helpers."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Any, cast

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings

STORAGE_PERIOD = date(1970, 1, 1)
PRESIGN_TTL_S = 600
_MISSING_CODES = frozenset({"404", "NoSuchKey", "NotFound"})


def _client(access_key: str, secret_key: str, endpoint_url: str) -> Any:
    return boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name="us-east-1",
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


class Storage:
    """Thin S3 wrapper; presign_post signs against the public media origin."""

    def __init__(self) -> None:
        settings = get_settings()
        self.bucket = settings.S3_BUCKET
        self._client = _client(
            settings.S3_ACCESS_KEY, settings.S3_SECRET_KEY, settings.S3_ENDPOINT
        )
        self._public_client = _client(
            settings.S3_ACCESS_KEY,
            settings.S3_SECRET_KEY,
            settings.S3_PUBLIC_ORIGIN.rstrip("/"),
        )

    def put(self, key: str, data: bytes, content_type: str) -> None:
        self._client.put_object(
            Bucket=self.bucket, Key=key, Body=data, ContentType=content_type
        )

    def get(self, key: str) -> bytes:
        response = self._client.get_object(Bucket=self.bucket, Key=key)
        return cast(bytes, response["Body"].read())

    def head(self, key: str) -> dict[str, Any] | None:
        try:
            response = self._client.head_object(Bucket=self.bucket, Key=key)
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code")
            status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
            if code in _MISSING_CODES or status == 404:
                return None
            raise
        return {
            "size": int(response["ContentLength"]),
            "content_type": response.get("ContentType"),
        }

    def delete(self, keys: list[str]) -> None:
        for start in range(0, len(keys), 1000):
            batch = keys[start : start + 1000]
            if batch:
                self._client.delete_objects(
                    Bucket=self.bucket,
                    Delete={"Objects": [{"Key": key} for key in batch], "Quiet": True},
                )

    def presign_post(self, key: str, content_type: str, max_size: int) -> dict[str, Any]:
        """Presigned POST against the public origin; key is fixed, size bounded."""
        # boto3 signs Content-Type and key (from Key=) into the policy automatically.
        result = self._public_client.generate_presigned_post(
            Bucket=self.bucket,
            Key=key,
            Fields={"Content-Type": content_type},
            Conditions=[
                ["content-length-range", 0, max_size],
                {"Content-Type": content_type},
            ],
            ExpiresIn=PRESIGN_TTL_S,
        )
        return {"url": result["url"], "fields": result["fields"]}


_storage_cache: dict[tuple[str, str, str, str, str], Storage] = {}


def get_storage() -> Storage:
    settings = get_settings()
    cache_key = (
        settings.S3_ENDPOINT,
        settings.S3_PUBLIC_ORIGIN,
        settings.S3_ACCESS_KEY,
        settings.S3_SECRET_KEY,
        settings.S3_BUCKET,
    )
    storage = _storage_cache.get(cache_key)
    if storage is None:
        storage = Storage()
        _storage_cache[cache_key] = storage
    return storage


def storage_used_bytes(session: Session, tenant_id: uuid.UUID) -> int:
    used = session.scalar(
        text(
            "SELECT used FROM quota_usage "
            "WHERE tenant_id = :tid AND metric = 'storage_bytes' AND period_start = :p"
        ),
        {"tid": tenant_id, "p": STORAGE_PERIOD},
    )
    return int(used) if used is not None else 0


def add_storage_usage(session: Session, tenant_id: uuid.UUID, delta_bytes: int) -> None:
    """Upsert delta into quota_usage.storage_bytes in the caller's transaction."""
    session.execute(
        text(
            "INSERT INTO quota_usage (tenant_id, metric, period_start, used) "
            "VALUES (:tid, 'storage_bytes', :p, :delta) "
            "ON CONFLICT (tenant_id, metric, period_start) "
            "DO UPDATE SET used = quota_usage.used + :delta"
        ),
        {"tid": tenant_id, "p": STORAGE_PERIOD, "delta": delta_bytes},
    )
    session.flush()
