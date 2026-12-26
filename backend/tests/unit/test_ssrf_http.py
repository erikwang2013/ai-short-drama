# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Unit tests for SSRF-safe URL validation and the IP-pinned HTTP client."""

import json

import httpx
import pytest

from app.providers.base import ProviderError
from app.providers.http import SafeHttpClient, validate_public_url

PUBLIC_IP = "93.184.216.34"


def _public_resolver(host: str) -> list[str]:
    return [PUBLIC_IP]


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com/",
        "http://93.184.216.34/",
        "ftp://example.com/",
        "https:///missing-host",
        "https://127.0.0.1/",
        "https://10.0.0.5/",
        "https://169.254.169.254/latest/meta-data/",
        "https://[::1]/",
        "https://[::ffff:10.0.0.1]/",
        "https://0.0.0.0/",
        "https://[fc00::1]/",
        "https://[fe80::1]/",
    ],
)
def test_rejects_http_private_loopback_metadata(url: str) -> None:
    with pytest.raises(ProviderError) as exc:
        validate_public_url(url, resolver=_public_resolver)
    assert exc.value.code == "invalid"
    assert exc.value.retryable is False


@pytest.mark.parametrize(
    "resolved",
    ["127.0.0.1", "10.0.0.5", "169.254.169.254", "::1", "fd00::1", "ff02::1"],
)
def test_rejects_private_resolved_addresses(resolved: str) -> None:
    with pytest.raises(ProviderError) as exc:
        validate_public_url("https://api.example.com/v1", resolver=lambda host: [resolved])
    assert exc.value.code == "invalid"
    assert exc.value.retryable is False


def test_accepts_public_https_and_returns_host_and_ip() -> None:
    host, ip = validate_public_url(
        "https://API.Example.com:8443/v1?x=1", resolver=_public_resolver
    )
    assert (host, ip) == ("api.example.com", PUBLIC_IP)


def test_dns_rebinding_rejected() -> None:
    def rebinding_resolver(host: str) -> list[str]:
        return ["1.2.3.4", "10.0.0.1"]

    with pytest.raises(ProviderError) as exc:
        validate_public_url("https://api.example.com/", resolver=rebinding_resolver)
    assert exc.value.code == "invalid"
    assert exc.value.retryable is False


def test_revalidates_resolution_on_every_request() -> None:
    answers = iter([["1.2.3.4"], ["127.0.0.1"]])

    def rotating_resolver(host: str) -> list[str]:
        return next(answers)

    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200)

    client = SafeHttpClient(resolver=rotating_resolver, transport=httpx.MockTransport(handler))
    assert client.get("https://api.example.com/").status_code == 200
    with pytest.raises(ProviderError):
        client.get("https://api.example.com/")
    assert calls == 1


def test_redirects_not_followed() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            302, headers={"Location": "https://169.254.169.254/latest/meta-data/"}
        )

    client = SafeHttpClient(resolver=_public_resolver, transport=httpx.MockTransport(handler))
    response = client.get("https://api.example.com/redirect")
    assert response.status_code == 302
    assert response.headers["location"].startswith("https://169.254.169.254/")
    assert len(seen) == 1
    assert seen[0].url.host == PUBLIC_IP
    assert seen[0].headers["host"] == "api.example.com"


def test_pins_validated_ip_and_preserves_host() -> None:
    captured: list[tuple[httpx.Request, bytes]] = []
    resolved_hosts: list[str] = []

    def resolver(host: str) -> list[str]:
        resolved_hosts.append(host)
        return [PUBLIC_IP]

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append((request, request.read()))
        return httpx.Response(200, json={"ok": True})

    client = SafeHttpClient(
        timeout_s=5.0, resolver=resolver, transport=httpx.MockTransport(handler)
    )
    response = client.request(
        "POST", "https://api.example.com:8443/v1/jobs?q=1", json={"a": 1}
    )
    assert response.status_code == 200
    assert resolved_hosts == ["api.example.com"]
    assert len(captured) == 1
    sent, body = captured[0]
    assert sent.url.host == PUBLIC_IP
    assert sent.url.port == 8443
    assert sent.url.path == "/v1/jobs"
    assert sent.url.query == b"q=1"
    assert sent.headers["host"] == "api.example.com:8443"
    assert sent.extensions.get("sni_hostname") == "api.example.com"
    assert sent.extensions.get("timeout", {}).get("read") == 5.0
    assert sent.method == "POST"
    assert json.loads(body) == {"a": 1}
