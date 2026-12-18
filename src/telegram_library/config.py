"""Configuration boundary for the Telegram library application."""

from __future__ import annotations

from dataclasses import dataclass
from os import environ, getenv
from pathlib import Path


def _load_local_env() -> None:
    """Load simple local `.env` values without overwriting real environment variables."""
    env_path = Path.cwd() / ".env"
    if not env_path.is_file():
        return

    try:
        lines = env_path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return

    for raw_line in lines:
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        name = name.strip()
        value = value.strip()
        if not name or name.startswith("export "):
            if name.startswith("export "):
                name = name.removeprefix("export ").strip()
            if not name:
                continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        environ.setdefault(name, value)


@dataclass(frozen=True, slots=True)
class Settings:
    """Environment-backed settings used by future application services."""

    telegram_bot_token: str
    database_url: str
    telegram_webhook_secret: str | None = None
    app_env: str = "development"
    log_level: str = "INFO"
    database_echo: bool = False
    database_pool_size: int = 5
    database_max_overflow: int = 10
    health_host: str = "127.0.0.1"
    port: int = 8080


def _load_bool(name: str, default: bool) -> bool:
    value = getenv(name)
    if value is None:
        return default
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise RuntimeError(f"{name} must be a boolean")


def _load_int(
    name: str,
    default: int,
    *,
    minimum: int = 0,
    maximum: int | None = None,
) -> int:
    value = getenv(name)
    if value is None:
        return default
    try:
        parsed = int(value)
    except ValueError as error:
        raise RuntimeError(f"{name} must be an integer") from error
    if parsed < minimum:
        qualifier = "positive" if minimum == 1 else f"at least {minimum}"
        raise RuntimeError(f"{name} must be {qualifier}")
    if maximum is not None and parsed > maximum:
        raise RuntimeError(f"{name} must be at most {maximum}")
    return parsed


def load_settings() -> Settings:
    """Load required settings without reading or storing secret values in source control."""
    _load_local_env()
    telegram_bot_token = getenv("TELEGRAM_BOT_TOKEN")
    database_url = getenv("DATABASE_URL")

    missing = [
        name
        for name, value in (
            ("TELEGRAM_BOT_TOKEN", telegram_bot_token),
            ("DATABASE_URL", database_url),
        )
        if not value
    ]
    if missing:
        raise RuntimeError(f"Missing required environment variables: {', '.join(missing)}")

    assert telegram_bot_token is not None
    assert database_url is not None

    return Settings(
        telegram_bot_token=telegram_bot_token,
        database_url=database_url,
        telegram_webhook_secret=getenv("TELEGRAM_WEBHOOK_SECRET") or None,
        app_env=getenv("APP_ENV", "development"),
        log_level=getenv("LOG_LEVEL", "INFO"),
        database_echo=_load_bool("DATABASE_ECHO", False),
        database_pool_size=_load_int("DATABASE_POOL_SIZE", 5, minimum=1),
        database_max_overflow=_load_int("DATABASE_MAX_OVERFLOW", 10),
        health_host=getenv("HEALTH_HOST", "127.0.0.1"),
        port=_load_int("PORT", 8080, minimum=1, maximum=65535),
    )
