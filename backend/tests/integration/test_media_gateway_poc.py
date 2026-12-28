# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""PoC-2: nginx secure_link media gateway in front of MinIO."""

import base64
import hashlib
import json
import os
import re
import time
from collections.abc import Iterator

import boto3
import httpx
import pytest
from botocore.exceptions import ClientError

GATEWAY_URL = os.environ.get("MEDIA_GATEWAY_URL", "http://127.0.0.1:8080")
MINIO_URL = os.environ.get("MEDIA_MINIO_URL", "http://127.0.0.1:9000")
UPLOAD_PROXY_URL = os.environ.get("UPLOAD_PROXY_URL", "http://127.0.0.1:8090")
SIGN_SECRET = os.environ.get("MEDIA_SIGN_SECRET", "change-me")
BUCKET = "media"
KEY = "tenants/t1/a.txt"
URI = f"/media/{KEY}"
BODY = b"hello-media-gateway"


def _sign(uri: str, expires: int, secret: str = SIGN_SECRET) -> str:
    digest = hashlib.md5(f"{expires}{uri} {secret}".encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def _signed_url(expires: int | None = None) -> str:
    exp = int(time.time()) + 60 if expires is None else expires
    return f"{GATEWAY_URL}{URI}?e={exp}&s={_sign(URI, exp)}"


@pytest.fixture(scope="module")
def media_object() -> Iterator[None]:
    client = boto3.client(
        "s3",
        endpoint_url=MINIO_URL,
        aws_access_key_id=os.environ.get("MINIO_ROOT_USER", "minioadmin"),
        aws_secret_access_key=os.environ.get("MINIO_ROOT_PASSWORD", "minioadmin"),
        region_name="us-east-1",
    )
    try:
        client.head_bucket(Bucket=BUCKET)
    except ClientError:
        client.create_bucket(Bucket=BUCKET)
    # The gateway is the access-control layer; MinIO only needs to serve object reads.
    client.put_bucket_policy(
        Bucket=BUCKET,
        Policy=json.dumps(
            {
                "Version": "2012-10-17",
                "Statement": [
                    {
                        "Effect": "Allow",
                        "Principal": {"AWS": ["*"]},
                        "Action": ["s3:GetObject"],
                        "Resource": [f"arn:aws:s3:::{BUCKET}/*"],
                    }
                ],
            }
        ),
    )
    client.put_object(Bucket=BUCKET, Key=KEY, Body=BODY)
    yield


def _assert_media_headers(response: httpx.Response) -> None:
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "private"


def test_media_get_returns_object(media_object: None) -> None:
    response = httpx.get(_signed_url())
    assert response.status_code == 200
    assert response.content == BODY
    _assert_media_headers(response)


def test_media_range_returns_partial_content(media_object: None) -> None:
    response = httpx.get(_signed_url(), headers={"Range": "bytes=0-2"})
    assert response.status_code == 206
    assert response.content == BODY[:3]
    _assert_media_headers(response)


def test_media_tampered_key_is_forbidden(media_object: None) -> None:
    exp = int(time.time()) + 60
    response = httpx.get(
        f"{GATEWAY_URL}/media/tenants/t1/b.txt?e={exp}&s={_sign(URI, exp)}"
    )
    assert response.status_code == 403


def test_media_head_with_get_signature_is_forbidden(media_object: None) -> None:
    response = httpx.head(_signed_url())
    assert response.status_code == 403


def test_media_expired_signature_is_forbidden(media_object: None) -> None:
    response = httpx.get(_signed_url(expires=int(time.time()) - 60))
    assert response.status_code == 403


def _error_code(response: httpx.Response) -> str:
    match = re.search(r"<Code>([^<]*)</Code>", response.text)
    assert match, response.text
    return match.group(1)


def test_legacy_upload_route_removed_and_upload_proxy_rejects_reads(
    media_object: None,
) -> None:
    with httpx.Client() as client:
        legacy = client.get(f"{GATEWAY_URL}/upload/{KEY}")
        assert legacy.status_code == 404
        assert client.head(f"{GATEWAY_URL}/upload/{KEY}").status_code == 404
        # The upload proxy only accepts presigned POST/PUT; anonymous reads must be rejected.
        assert client.get(f"{UPLOAD_PROXY_URL}/{BUCKET}/{KEY}").status_code == 403
        assert client.get(f"{UPLOAD_PROXY_URL}/media/{KEY}").status_code == 403
        assert client.head(f"{UPLOAD_PROXY_URL}/media/{KEY}").status_code == 403
