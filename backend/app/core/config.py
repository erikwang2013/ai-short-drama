from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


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
    # Public media origin used to build browser-facing presigned upload URLs.
    S3_PUBLIC_ORIGIN: str = "http://127.0.0.1:8080"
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
    # Comma-separated emails granted platform admin (/admin/*); empty = nobody.
    PLATFORM_ADMIN_EMAILS: str = ""
    # Base64-encoded 32-byte AES-256 key for credential secret_cipher; empty = KMS unavailable.
    CREDENTIAL_ENC_KEY: str = ""
    MODERATION_POLICY_VERSION: str = "v1"
    # Comma-separated case-insensitive substrings blocked locally before any provider call.
    MODERATION_BLOCKLIST: str = ""
    # ClamAV daemon (clamd TCP INSTREAM); disable in local tests via CLAMAV_ENABLED=false.
    CLAMAV_HOST: str = "clamav"
    CLAMAV_PORT: int = 3310
    CLAMAV_ENABLED: bool = True


@lru_cache
def get_settings() -> Settings:
    # Required fields are populated from env vars, which mypy cannot see.
    return Settings()  # type: ignore[call-arg]
