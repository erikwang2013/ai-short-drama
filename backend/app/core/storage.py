# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Object storage boundary (boto3 S3-compatible) and storage quota helpers."""

from __future__ import annotations

import json
import logging
import uuid
from datetime import date
from decimal import Decimal
from typing import Any, cast

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings

logger = logging.getLogger(__name__)

STORAGE_PERIOD = date(1970, 1, 1)
PRESIGN_TTL_S = 600
_MISSING_CODES = frozenset({"NoSuchKey", "NotFound"})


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
            error = exc.response.get("Error", {})
            headers = exc.response.get("ResponseMetadata", {}).get("HTTPHeaders", {})
            code = error.get("Code")
            # HEAD errors have no XML body; MinIO exposes the real code in a header.
            header_code = headers.get("x-minio-error-code") or headers.get(
                "x-amz-error-code"
            )
            if code == "NoSuchBucket" or header_code == "NoSuchBucket":
                raise RuntimeError(
                    f"S3 bucket {self.bucket!r} does not exist; "
                    "run backend/scripts/init_storage.py"
                ) from exc
            status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
            # Stores without an error-code header (e.g. oss) only give a bare 404
            # here; treat it as a missing object.
            if code in _MISSING_CODES or header_code in _MISSING_CODES or status == 404:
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

    def copy(self, source_key: str, dest_key: str, content_type: str) -> None:
        """Server-side copy/rename with a fresh Content-Type (no body round-trip)."""
        self._client.copy_object(
            Bucket=self.bucket,
            Key=dest_key,
            CopySource={"Bucket": self.bucket, "Key": source_key},
            ContentType=content_type,
            MetadataDirective="REPLACE",
        )

    def presign_get(self, key: str, expires_s: int = PRESIGN_TTL_S) -> str:
        """Presigned GET against the public origin for a private object key."""
        if not self.bucket or not key:
            raise RuntimeError("S3 bucket/key not configured for download")
        return cast(
            str,
            self._public_client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self.bucket, "Key": key},
                ExpiresIn=expires_s,
            ),
        )

    def download_file(self, key: str, path: str) -> None:
        self._client.download_file(self.bucket, key, path)

    def upload_file(self, key: str, path: str, content_type: str) -> None:
        self._client.upload_file(
            path, self.bucket, key, ExtraArgs={"ContentType": content_type}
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

    def presign_put(self, key: str, content_type: str, max_size: int) -> dict[str, Any]:
        """Presigned PUT against the public origin, used when S3_PRESIGN_MODE=put.

        shortcut: a presigned PUT does not bound Content-Length, so the client can
        send more than max_size; complete_upload rejects actual size > declared size
        via head. Use POST mode if upload bandwidth abuse matters.
        """
        url = self._public_client.generate_presigned_url(
            "put_object",
            Params={"Bucket": self.bucket, "Key": key, "ContentType": content_type},
            ExpiresIn=PRESIGN_TTL_S,
            HttpMethod="PUT",
        )
        return {
            "url": url,
            "headers": {"Content-Type": content_type},
            "method": "PUT",
        }

    def ensure_bucket(self, public_read: bool = True) -> bool:
        """Create the bucket if missing; return True only when it was created.

        With public_read, grant anonymous s3:GetObject on the bucket so the nginx
        /media/ gateway can proxy GETs without S3 credentials. The bucket is
        internal-only and the gateway enforces secure_link; the policy is
        best-effort because some S3-compatible stores (e.g. oss) may reject it.
        """
        created = False
        try:
            self._client.head_bucket(Bucket=self.bucket)
        except ClientError as exc:
            error = exc.response.get("Error", {})
            headers = exc.response.get("ResponseMetadata", {}).get("HTTPHeaders", {})
            code = error.get("Code")
            header_code = headers.get("x-minio-error-code") or headers.get(
                "x-amz-error-code"
            )
            status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
            missing_bucket = (
                code in _MISSING_CODES
                or code == "NoSuchBucket"
                or header_code in _MISSING_CODES
                or header_code == "NoSuchBucket"
                or status == 404
            )
            if not missing_bucket:
                raise
            try:
                self._client.create_bucket(Bucket=self.bucket)
                created = True
            except ClientError as create_exc:
                create_code = create_exc.response.get("Error", {}).get("Code")
                if create_code not in {"BucketAlreadyOwnedByYou", "BucketAlreadyExists"}:
                    raise
        if public_read:
            self._set_public_read_policy()
        return created

    def _set_public_read_policy(self) -> None:
        policy = {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Effect": "Allow",
                    "Principal": {"AWS": ["*"]},
                    "Action": ["s3:GetObject"],
                    "Resource": [f"arn:aws:s3:::{self.bucket}/*"],
                }
            ],
        }
        try:
            self._client.put_bucket_policy(Bucket=self.bucket, Policy=json.dumps(policy))
        except ClientError as exc:
            logger.warning(
                "could not set public-read bucket policy on %s: %s", self.bucket, exc
            )


_storage_cache: dict[tuple[str, str, str, str, str, str, str], Storage] = {}


def get_storage() -> Storage:
    settings = get_settings()
    cache_key = (
        settings.S3_ENDPOINT,
        settings.S3_PUBLIC_ORIGIN,
        settings.S3_ACCESS_KEY,
        settings.S3_SECRET_KEY,
        settings.S3_BUCKET,
        settings.S3_PRESIGN_MODE,
        settings.S3_UPSTREAM,
    )
    storage = _storage_cache.get(cache_key)
    if storage is None:
        storage = Storage()
        _storage_cache[cache_key] = storage
    return storage


def storage_used_bytes(session: Session, tenant_id: uuid.UUID) -> Decimal:
    used = session.scalar(
        text(
            "SELECT used FROM erik_quota_usage "
            "WHERE tenant_id = :tid AND metric = 'storage_bytes' AND period_start = :p"
        ),
        {"tid": tenant_id, "p": STORAGE_PERIOD},
    )
    return Decimal(used) if used is not None else Decimal(0)


def add_storage_usage(session: Session, tenant_id: uuid.UUID, delta_bytes: int) -> None:
    """Upsert delta into quota_usage.storage_bytes in the caller's transaction.

    Negative deltas clamp the stored total at zero so rejects never go negative.
    """
    session.execute(
        text(
            "INSERT INTO erik_quota_usage (tenant_id, metric, period_start, used) "
            "VALUES (:tid, 'storage_bytes', :p, GREATEST(CAST(:delta AS numeric), 0)) "
            "ON CONFLICT (tenant_id, metric, period_start) "
            "DO UPDATE SET used = GREATEST(erik_quota_usage.used + CAST(:delta AS numeric), 0)"
        ),
        {"tid": tenant_id, "p": STORAGE_PERIOD, "delta": delta_bytes},
    )
    session.flush()
