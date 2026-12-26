# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""SSRF-safe URL validation and an HTTP client that pins connections to validated IPs."""

from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable, Sequence
from typing import Any
from urllib.parse import urlsplit

import httpx

from app.providers.base import ProviderError

IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address
Resolver = Callable[[str], Sequence[str]]


def _default_resolver(host: str) -> list[str]:
    infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    return list(dict.fromkeys(str(info[4][0]) for info in infos))


def _is_public_ip(ip: IPAddress) -> bool:
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            return _is_public_ip(ip.ipv4_mapped)
        if ip.sixtofour is not None and not _is_public_ip(ip.sixtofour):
            return False
        if ip.teredo is not None:
            return False
    return (
        ip.is_global
        and not ip.is_multicast
        and not ip.is_private
        and not ip.is_reserved
        and not ip.is_loopback
        and not ip.is_link_local
        and not ip.is_unspecified
    )


def validate_public_url(url: str, resolver: Resolver | None = None) -> tuple[str, str]:
    """Validate an https URL and return ``(host, ip)``.

    ``host`` is the lowercased URL host (used for the Host header and TLS SNI) and ``ip``
    is the first address that ``host`` resolves to. Every resolved address must be public,
    so a mixed public/private answer set is rejected outright.
    """
    try:
        parsed = urlsplit(url)
        host = parsed.hostname
        parsed.port  # raises ValueError on an invalid port
    except ValueError as exc:
        raise ProviderError("invalid", f"Malformed URL: {exc}", retryable=False) from exc
    if parsed.scheme != "https":
        raise ProviderError("invalid", "URL must use https", retryable=False)
    if not host:
        raise ProviderError("invalid", "URL has no host", retryable=False)

    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None

    if literal is not None:
        candidates: Sequence[str] = (str(literal),)
    else:
        resolve = resolver if resolver is not None else _default_resolver
        try:
            candidates = resolve(host)
        except Exception as exc:
            raise ProviderError(
                "invalid", f"Cannot resolve host {host!r}: {exc}", retryable=False
            ) from exc
    if not candidates:
        raise ProviderError("invalid", f"Host {host!r} has no addresses", retryable=False)

    validated: list[IPAddress] = []
    for raw in candidates:
        try:
            ip = ipaddress.ip_address(raw)
        except ValueError as exc:
            raise ProviderError(
                "invalid", f"Host {host!r} resolved to invalid address {raw!r}", retryable=False
            ) from exc
        if not _is_public_ip(ip):
            raise ProviderError(
                "invalid", f"Host {host!r} resolves to non-public address {ip}", retryable=False
            )
        validated.append(ip)
    return host, str(validated[0])


def host_allowlisted(url: str, allowlist: str) -> bool:
    """Check url host against comma-separated exact hosts or leading-dot suffixes.

    An empty allowlist disables the check. Leading-dot entries match the suffix
    itself and any subdomain; malformed URLs never match a non-empty allowlist.
    """
    entries: list[str] = []
    for raw in allowlist.split(","):
        entry = raw.strip().lower().rstrip(".")
        if entry.startswith("[") and entry.endswith("]"):
            entry = entry[1:-1]
        if entry:
            entries.append(entry)
    if not entries:
        return True
    try:
        parsed_host = urlsplit(url).hostname
    except ValueError:
        return False
    if not parsed_host:
        return False
    host = parsed_host.lower().rstrip(".")
    for entry in entries:
        if entry.startswith("."):
            suffix = entry[1:]
            if suffix and (host == suffix or host.endswith("." + suffix)):
                return True
        elif host == entry:
            return True
    return False


def _host_header(host: str, port: int) -> str:
    host_part = f"[{host}]" if ":" in host else host
    return host_part if port == 443 else f"{host_part}:{port}"


class _PinnedTransport(httpx.BaseTransport):
    def __init__(self, resolver: Resolver, transport: httpx.BaseTransport | None) -> None:
        self._resolver = resolver
        self._inner = transport if transport is not None else httpx.HTTPTransport()

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        host, ip = validate_public_url(str(request.url), resolver=self._resolver)
        pinned_url = request.url.copy_with(host=ip)
        headers = httpx.Headers(request.headers)
        headers["host"] = _host_header(host, pinned_url.port or 443)
        pinned = httpx.Request(
            method=request.method,
            url=pinned_url,
            headers=headers,
            stream=request.stream,
            extensions={**request.extensions, "sni_hostname": host},
        )
        return self._inner.handle_request(pinned)

    def close(self) -> None:
        self._inner.close()


class SafeHttpClient:
    def __init__(
        self,
        timeout_s: float = 30.0,
        resolver: Resolver | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._resolver = resolver if resolver is not None else _default_resolver
        self._client = httpx.Client(
            timeout=timeout_s,
            follow_redirects=False,
            trust_env=False,
            transport=_PinnedTransport(self._resolver, transport),
        )

    def request(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        params: dict[str, Any] | None = None,
        content: bytes | str | None = None,
        data: dict[str, Any] | None = None,
        json: Any = None,
        files: Any = None,
    ) -> httpx.Response:
        return self._client.request(
            method,
            url,
            headers=headers,
            params=params,
            content=content,
            data=data,
            json=json,
            files=files,
            follow_redirects=False,
        )

    def get(self, url: str, **kwargs: Any) -> httpx.Response:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs: Any) -> httpx.Response:
        return self.request("POST", url, **kwargs)

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> SafeHttpClient:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()
