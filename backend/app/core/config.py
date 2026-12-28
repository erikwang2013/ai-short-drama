# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
import base64
import binascii
import re
from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_ENVS = {"dev", "development", "local", "test"}
_PLACEHOLDER_SECRETS = {"change-me", "test-jwt-secret"}
_MEDIA_SIGN_SECRET_RE = re.compile(r"[A-Za-z0-9._~-]{32,}")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    APP_ENV: str
    DATABASE_URL: str
    REDIS_URL: str
    RABBITMQ_URL: str
    S3_ENDPOINT: str
    S3_ACCESS_KEY: str
    S3_SECRET_KEY: str
    S3_BUCKET: str
    # Public S3 upload proxy origin (nginx :8090) used to build browser presigned URLs.
    S3_PUBLIC_ORIGIN: str = "http://127.0.0.1:8090"
    # Browser upload style: "post" (presigned POST policy) or "put" (presigned PUT).
    S3_PRESIGN_MODE: Literal["post", "put"] = "post"
    # nginx S3 proxy upstream host:port (rendered into nginx.conf via envsubst).
    S3_UPSTREAM: str = "minio:9000"
    MAX_UPLOAD_MB_DEFAULT: int = 200
    MEDIA_SIGN_SECRET: str
    JWT_SECRET: str
    JWT_ISSUER: str = "ai-short-drama"
    JWT_AUDIENCE: str = "api"
    JWT_KID: str = "hs256-1"
    JWT_EDDSA_PUBLIC_KEY: str = ""
    TRUSTED_PROXIES: str = ""
    # JSON API bodies only; media uploads go presigned through nginx, not the API.
    MAX_REQUEST_BODY_BYTES: int = 1024 * 1024
    APP_BASE_URL: str = "http://localhost:5173"
    # Optional SMTP delivery for verification/reset/invite emails; empty = console logging.
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = "no-reply@ai-short-drama.local"
    SMTP_STARTTLS: bool = True
    SMTP_TIMEOUT_S: int = 10
    # Comma-separated emails granted platform admin (/admin/*); empty = nobody.
    PLATFORM_ADMIN_EMAILS: str = ""
    # One-time token required to register an allowlisted platform-admin email.
    # Provisioned automatically by deploy/scripts/install.sh; set it for manual deploys.
    PLATFORM_ADMIN_BOOTSTRAP_TOKEN: str = ""
    # Comma-separated exact hosts or .suffix entries allowed for provider base_url; empty disables.
    PROVIDER_BASE_URL_ALLOWLIST: str = ""
    # Base64-encoded 32-byte AES-256 key for credential secret_cipher; empty = KMS unavailable.
    CREDENTIAL_ENC_KEY: str = ""
    MODERATION_POLICY_VERSION: str = "v1"
    # Comma-separated case-insensitive substrings blocked locally before any provider call.
    MODERATION_BLOCKLIST: str = ""
    # ClamAV daemon (clamd TCP INSTREAM); disable in local tests via CLAMAV_ENABLED=false.
    CLAMAV_HOST: str = "clamav"
    CLAMAV_PORT: int = 3310
    CLAMAV_ENABLED: bool = True
    # Global per-IP API limit; per-tenant api_rpm (plan limit) is enforced separately.
    API_RATE_LIMIT_ENABLED: bool = True
    API_RATE_LIMIT_PER_MINUTE: int = 3000
    RATE_LIMIT_FAIL_CLOSED: bool = False
    # FFmpeg render/export and CJK caption font (installed in backend image).
    FFMPEG_BIN: str = "ffmpeg"
    FFPROBE_BIN: str = "ffprobe"
    RENDER_FONT_PATH: str = (
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
    )
    # Running render jobs older than this lease may be reclaimed by a redelivered task.
    RENDER_JOB_LEASE_S: int = 2400
    RENDER_MAX_SOURCE_DURATION_S: int = 7200
    # ASR captions: cap extracted source duration and WAV size to bound worker memory.
    ASR_MAX_SOURCE_DURATION_S: int = 3600
    ASR_MAX_AUDIO_MB: int = 128
    # Abandoned pending/scanning uploads older than this are rejected and removed.
    UPLOAD_PENDING_TTL_S: int = 3600

    @model_validator(mode="after")
    def _validate_production_secrets(self) -> "Settings":
        if self.APP_ENV.lower() in _DEV_ENVS:
            return self
        if len(self.JWT_SECRET) < 32 or self.JWT_SECRET in _PLACEHOLDER_SECRETS:
            raise ValueError(
                "JWT_SECRET must be at least 32 characters and not a placeholder outside dev"
            )
        if (
            self.MEDIA_SIGN_SECRET in _PLACEHOLDER_SECRETS
            or not _MEDIA_SIGN_SECRET_RE.fullmatch(self.MEDIA_SIGN_SECRET)
        ):
            raise ValueError(
                "MEDIA_SIGN_SECRET must be at least 32 characters from [A-Za-z0-9._~-] "
                "and not a placeholder outside dev"
            )
        if not self.CLAMAV_ENABLED:
            raise ValueError("CLAMAV_ENABLED must be enabled outside dev")
        raw_key = self.CREDENTIAL_ENC_KEY.strip()
        if not raw_key:
            raise ValueError("CREDENTIAL_ENC_KEY is required outside dev")
        try:
            decoded = base64.b64decode(raw_key, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError("CREDENTIAL_ENC_KEY must be valid base64") from exc
        if len(decoded) != 32:
            raise ValueError("CREDENTIAL_ENC_KEY must decode to 32 bytes")
        for key, value in (
            ("APP_BASE_URL", self.APP_BASE_URL),
            ("S3_PUBLIC_ORIGIN", self.S3_PUBLIC_ORIGIN),
        ):
            if not value.strip().lower().startswith("https://"):
                raise ValueError(f"{key} must use https outside dev")
            host = value.split("://", 1)[1].split("/", 1)[0].split(":", 1)[0].lower()
            if host in {"localhost", "127.0.0.1", "::1", "[::1]"}:
                raise ValueError(f"{key} must not point at localhost outside dev")
        if self.PLATFORM_ADMIN_EMAILS.strip():
            token = self.PLATFORM_ADMIN_BOOTSTRAP_TOKEN.strip()
            if len(token) < 16 or token in _PLACEHOLDER_SECRETS:
                raise ValueError(
                    "PLATFORM_ADMIN_BOOTSTRAP_TOKEN must be a strong value (>=16 chars) "
                    "when PLATFORM_ADMIN_EMAILS is configured outside dev"
                )
        return self


@lru_cache
def get_settings() -> Settings:
    # Required fields are populated from env vars, which mypy cannot see.
    return Settings()  # type: ignore[call-arg]
