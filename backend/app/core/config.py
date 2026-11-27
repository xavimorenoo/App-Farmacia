from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache


def _as_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _bounded_int(name: str, default: int, minimum: int, maximum: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
        if minimum <= value <= maximum:
            return value
    except ValueError:
        pass
    raise ValueError(f"{name} fuera del rango permitido.")


@dataclass(frozen=True)
class Settings:
    app_env: str
    database_url: str | None
    allow_in_memory_repository: bool
    jwt_secret: str
    access_token_minutes: int
    refresh_token_days: int
    cookie_secure: bool
    registration_enabled: bool
    default_timezone: str
    ollama_base_url: str
    ollama_model: str
    mcp_internal_url: str | None
    vapid_public_key: str | None
    vapid_private_key: str | None
    vapid_subject: str
    notification_poll_seconds: int
    auto_create_tables: bool
    smtp_host: str | None
    smtp_port: int
    smtp_username: str | None
    smtp_password: str | None
    smtp_from_email: str | None
    smtp_from_name: str
    smtp_starttls: bool
    smtp_use_ssl: bool
    smtp_timeout_seconds: int
    db_pool_size: int = 5
    db_max_overflow: int = 5
    db_pool_timeout_seconds: int = 5
    db_command_timeout_seconds: int = 30

    @property
    def is_test(self) -> bool:
        return self.app_env == "test"


@lru_cache
def get_settings() -> Settings:
    app_env = os.getenv("APP_ENV", "development").strip().lower()
    database_url = os.getenv("DATABASE_URL", "").strip() or None
    allow_memory_default = app_env == "test"
    return Settings(
        app_env=app_env,
        database_url=database_url,
        allow_in_memory_repository=_as_bool("ALLOW_IN_MEMORY_REPOSITORY", allow_memory_default),
        jwt_secret=os.getenv("JWT_SECRET", "development-only-change-me"),
        access_token_minutes=int(os.getenv("ACCESS_TOKEN_MINUTES", "15")),
        refresh_token_days=int(os.getenv("REFRESH_TOKEN_DAYS", "30")),
        cookie_secure=_as_bool("COOKIE_SECURE", app_env == "production"),
        registration_enabled=_as_bool("REGISTRATION_ENABLED", True),
        default_timezone=os.getenv("DEFAULT_TIMEZONE", "Europe/Madrid"),
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/"),
        ollama_model=os.getenv("OLLAMA_MODEL", "qwen3:8b"),
        mcp_internal_url=os.getenv("MCP_INTERNAL_URL", "").strip() or None,
        vapid_public_key=os.getenv("VAPID_PUBLIC_KEY", "").strip() or None,
        vapid_private_key=os.getenv("VAPID_PRIVATE_KEY", "").strip() or None,
        vapid_subject=os.getenv("VAPID_SUBJECT", "mailto:admin@localhost"),
        notification_poll_seconds=max(15, int(os.getenv("NOTIFICATION_POLL_SECONDS", "60"))),
        auto_create_tables=_as_bool("AUTO_CREATE_TABLES", app_env == "development"),
        smtp_host=os.getenv("SMTP_HOST", "").strip() or None,
        smtp_port=int(os.getenv("SMTP_PORT", "587")),
        smtp_username=os.getenv("SMTP_USERNAME", "").strip() or None,
        smtp_password=os.getenv("SMTP_PASSWORD", "").strip() or None,
        smtp_from_email=os.getenv("SMTP_FROM_EMAIL", "").strip() or None,
        smtp_from_name=os.getenv("SMTP_FROM_NAME", "App Medica").strip(),
        smtp_starttls=_as_bool("SMTP_STARTTLS", True),
        smtp_use_ssl=_as_bool("SMTP_USE_SSL", False),
        smtp_timeout_seconds=max(3, int(os.getenv("SMTP_TIMEOUT_SECONDS", "10"))),
        db_pool_size=_bounded_int("DB_POOL_SIZE", 5, 1, 20),
        db_max_overflow=_bounded_int("DB_MAX_OVERFLOW", 5, 0, 20),
        db_pool_timeout_seconds=_bounded_int("DB_POOL_TIMEOUT_SECONDS", 5, 1, 30),
        db_command_timeout_seconds=_bounded_int("DB_COMMAND_TIMEOUT_SECONDS", 30, 1, 120),
    )


def reset_settings_cache() -> None:
    get_settings.cache_clear()
