"""Request ID, security headers, body size limit and real client IP helpers."""

import ipaddress
import json
import re
import uuid
from contextvars import ContextVar

from pydantic import ValidationError
from starlette.datastructures import Headers, MutableHeaders
from starlette.requests import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import Settings, get_settings

DEFAULT_MAX_BODY_BYTES = 1024 * 1024
REQUEST_ID_HEADER = "X-Request-Id"
API_VERSION_HEADER = "X-API-Version"
_API_VERSION_PREFIX = "/api/v1"
_REQUEST_ID_RE = re.compile(r"[A-Za-z0-9._-]{1,64}")
_DEV_ENVS = {"dev", "development", "local", "test"}
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
_BASE_SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
}
_HSTS_VALUE = "max-age=31536000; includeSubDomains"

request_id_var: ContextVar[str] = ContextVar("request_id", default="")


def _settings_or_none() -> Settings | None:
    # app.main is imported without env vars at test collection time; requests made
    # before Settings is configured fall back to safe defaults.
    try:
        return get_settings()
    except ValidationError:
        return None


def sanitize_request_id(value: str | None) -> str | None:
    if value is not None and _REQUEST_ID_RE.fullmatch(value):
        return value
    return None


def _is_local_host(host: str) -> bool:
    host = host.strip().lower()
    if host.startswith("["):
        host = host[1:].split("]", 1)[0]
    elif ":" in host:
        host = host.split(":", 1)[0]
    return host in _LOCAL_HOSTS or host.endswith(".localhost")


def security_headers_for(request: Request) -> dict[str, str]:
    headers = dict(_BASE_SECURITY_HEADERS)
    settings = _settings_or_none()
    if (
        settings is not None
        and settings.APP_ENV.lower() not in _DEV_ENVS
        and not _is_local_host(request.headers.get("host", ""))
    ):
        headers["Strict-Transport-Security"] = _HSTS_VALUE
    return headers


class RequestIdMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        rid = sanitize_request_id(headers.get("x-request-id")) or uuid.uuid4().hex
        scope.setdefault("state", {})["request_id"] = rid
        path = scope.get("path", "")
        is_v1 = path == _API_VERSION_PREFIX or path.startswith(f"{_API_VERSION_PREFIX}/")
        token = request_id_var.set(rid)

        async def send_with_request_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                out = MutableHeaders(scope=message)
                out[REQUEST_ID_HEADER] = rid
                if is_v1:
                    out[API_VERSION_HEADER] = "v1"
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            request_id_var.reset(token)


class SecurityHeadersMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request = Request(scope)

        async def send_with_security_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                out = MutableHeaders(scope=message)
                for key, value in security_headers_for(request).items():
                    if key not in out:
                        out[key] = value
            await send(message)

        await self.app(scope, receive, send_with_security_headers)


class _BodyTooLarge(Exception):
    pass


class BodySizeLimitMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        settings = _settings_or_none()
        limit = settings.MAX_REQUEST_BODY_BYTES if settings else DEFAULT_MAX_BODY_BYTES
        content_length = Headers(scope=scope).get("content-length")
        if content_length is not None:
            try:
                if int(content_length) > limit:
                    await self._reject(scope, send)
                    return
            except ValueError:
                pass

        received = 0
        response_started = False

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise _BodyTooLarge
            return message

        async def track_send(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, track_send)
        except _BodyTooLarge:
            if response_started:
                raise
            await self._reject(scope, send)

    async def _reject(self, scope: Scope, send: Send) -> None:
        state = scope.get("state") or {}
        rid = state.get("request_id") or uuid.uuid4().hex
        body = json.dumps(
            {
                "code": "PAYLOAD_TOO_LARGE",
                "message": "Request body too large",
                "request_id": rid,
            }
        ).encode()
        await send(
            {
                "type": "http.response.start",
                "status": 413,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})


def _parse_ip(raw: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        return ipaddress.ip_address(raw.strip())
    except ValueError:
        return None


def _trusted_networks() -> list[ipaddress.IPv4Network | ipaddress.IPv6Network]:
    settings = _settings_or_none()
    if settings is None or not settings.TRUSTED_PROXIES.strip():
        return []
    networks: list[ipaddress.IPv4Network | ipaddress.IPv6Network] = []
    for item in settings.TRUSTED_PROXIES.split(","):
        item = item.strip()
        if not item:
            continue
        try:
            networks.append(ipaddress.ip_network(item, strict=False))
        except ValueError:
            continue
    return networks


def _is_trusted(
    addr: ipaddress.IPv4Address | ipaddress.IPv6Address,
    networks: list[ipaddress.IPv4Network | ipaddress.IPv6Network],
) -> bool:
    return any(net.version == addr.version and addr in net for net in networks)


def client_ip(request: Request) -> str:
    """Real client IP: trust X-Forwarded-For only from TRUSTED_PROXIES peers."""
    peer_raw = request.client.host if request.client is not None else ""
    peer = _parse_ip(peer_raw)
    if peer is None:
        return "unknown"
    trusted = _trusted_networks()
    if not trusted or not _is_trusted(peer, trusted):
        return str(peer)
    for entry in reversed(request.headers.get("x-forwarded-for", "").split(",")):
        candidate = _parse_ip(entry)
        if candidate is None or _is_trusted(candidate, trusted):
            continue
        return str(candidate)
    return str(peer)
