import os
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


BASE_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Shared runtime/migration settings; existing environment names stay valid."""

    app_env: Literal["development", "test", "production"] = "development"
    postgres_db: str
    postgres_user: str
    postgres_password: str = Field(repr=False)
    postgres_host: str = "localhost"
    postgres_port: int = Field(default=5432, ge=1, le=65535)
    database_echo: bool = False
    database_connect_timeout_seconds: float = Field(default=5, gt=0, le=60)
    database_pool_timeout_seconds: float = Field(default=5, gt=0, le=60)
    database_pool_size: int = Field(default=5, ge=1, le=100)
    database_max_overflow: int = Field(default=10, ge=0, le=100)
    database_statement_timeout_ms: int = Field(default=30000, ge=100, le=300000)
    database_lock_timeout_ms: int = Field(default=5000, ge=100, le=60000)
    database_idle_transaction_timeout_ms: int = Field(default=60000, ge=1000, le=600000)
    readiness_timeout_seconds: float = Field(default=3, gt=0, le=30)
    allowed_hosts: list[str] = ["*"]
    file_storage_backend: Literal["local"] = "local"
    file_storage_root: Path = BASE_DIR / "backend" / "var" / "uploads"

    jwt_secret_key: str = Field(repr=False)
    jwt_algorithm: Literal["HS256"] = "HS256"
    jwt_access_token_expire_minutes: int = Field(default=30, gt=0, le=1440)
    login_peer_limit: int = Field(default=120, ge=1)
    login_account_limit: int = Field(default=12, ge=1)
    login_window_seconds: int = Field(default=300, ge=1, le=3600)
    customer_portal_enabled: bool = False
    customer_portal_smtp_host: str | None = None
    customer_portal_smtp_port: int = Field(default=465, ge=1, le=65535)
    customer_portal_smtp_sender: str | None = None
    customer_portal_smtp_username: str | None = None
    customer_portal_smtp_password: str | None = Field(default=None, repr=False)
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://test-beauty.localhost:5173",
    ]

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    @model_validator(mode="after")
    def validate_operational_settings(self):
        if "*" in self.cors_origins:
            raise ValueError("CORS_ORIGINS must list explicit origins when credentials are enabled")
        if self.database_lock_timeout_ms > self.database_statement_timeout_ms:
            raise ValueError("DATABASE_LOCK_TIMEOUT_MS must not exceed DATABASE_STATEMENT_TIMEOUT_MS")
        if not self.allowed_hosts or any(not host or '/' in host or ':' in host or ('*' in host and host != '*' and not (host.startswith('*.') and '*' not in host[2:])) for host in self.allowed_hosts):
            raise ValueError("ALLOWED_HOSTS requires hostnames or leading subdomain wildcards, without scheme or port")
        for origin in self.cors_origins:
            parsed = urlsplit(origin)
            if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment:
                raise ValueError("CORS_ORIGINS requires explicit HTTP(S) origins without paths or credentials")
        if self.app_env == "production" and self.database_echo:
            raise ValueError("DATABASE_ECHO must be disabled in production")
        if self.app_env == "production" and len(self.jwt_secret_key.encode()) < 32:
            raise ValueError("Production JWT_SECRET_KEY requires at least 32 bytes")
        if self.app_env == "production":
            if any(secret.lower().startswith(('replace-with', 'change-me', 'synthetic-test-'))
                   for secret in (self.jwt_secret_key, self.postgres_password)):
                raise ValueError("Production credentials must not use development or test placeholders")
            if "*" in self.allowed_hosts:
                raise ValueError("Production requires explicit ALLOWED_HOSTS")
            if any(urlsplit(origin).scheme != "https" for origin in self.cors_origins):
                raise ValueError("Production CORS_ORIGINS must use HTTPS; use [] for same-origin only")
            if "file_storage_root" not in self.model_fields_set or not self.file_storage_root.is_absolute():
                raise ValueError("Production requires an explicit absolute persistent FILE_STORAGE_ROOT")
        return self

    @property
    def resolved_storage_root(self) -> Path:
        root = self.file_storage_root
        return root if root.is_absolute() else BASE_DIR / "backend" / root

    @property
    def database_url(self) -> URL:
        # URL.create handles reserved characters without interpolating secrets.
        return URL.create(
            "postgresql+asyncpg",
            username=self.postgres_user,
            password=self.postgres_password,
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )


# Tests must supply synthetic settings, never silently load the salon .env.
settings = Settings(_env_file=None) if os.getenv("APP_ENV") == "test" else Settings()
