from __future__ import annotations

import inspect
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError

from telegram_library.application.policies import (
    DatabaseConfigurationError,
    DatabaseConflictError,
    OwnershipViolationError,
    TransactionRequiredError,
    translate_database_error,
)
from telegram_library.config import Settings, load_settings
from telegram_library.infrastructure.database.connection import (
    Database,
    normalize_database_url,
)
from telegram_library.infrastructure.database.repositories.ingestion import (
    IngestionRepository,
)
from telegram_library.infrastructure.database.repositories.items import LibraryItemRepository
from telegram_library.infrastructure.database.unit_of_work import DatabaseUnitOfWork


class FakeResult:
    def __init__(self, row: dict[str, Any] | None = None) -> None:
        self.row = row

    def mappings(self) -> FakeResult:
        return self

    def first(self) -> dict[str, Any] | None:
        return self.row

    def all(self) -> list[dict[str, Any]]:
        return [self.row] if self.row is not None else []


class FakeSession:
    def __init__(self, *, transaction: bool) -> None:
        self.transaction = transaction
        self.statements: list[Any] = []
        self.info: dict[str, Any] = {}

    def in_transaction(self) -> bool:
        return self.transaction

    async def execute(self, statement: Any) -> FakeResult:
        self.statements.append(statement)
        return FakeResult()


def test_database_url_is_normalized_to_asyncpg_without_revealing_configuration() -> None:
    normalized = normalize_database_url("postgresql://user:secret@localhost/library")

    assert normalized == "postgresql+asyncpg://user:secret@localhost/library"

    with pytest.raises(DatabaseConfigurationError, match="PostgreSQL"):
        normalize_database_url("sqlite:///library.db")


def test_neon_libpq_options_are_normalized_for_asyncpg() -> None:
    normalized = normalize_database_url(
        "postgresql://user:secret@localhost/library"
        "?sslmode=require&channel_binding=require&connect_timeout=30"
    )

    assert "ssl=require" in normalized
    assert "timeout=30" in normalized
    assert "channel_binding" not in normalized


def test_settings_load_database_pool_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
    monkeypatch.setenv("DATABASE_URL", "postgresql://localhost/library")
    monkeypatch.setenv("DATABASE_ECHO", "true")
    monkeypatch.setenv("DATABASE_POOL_SIZE", "3")
    monkeypatch.setenv("DATABASE_MAX_OVERFLOW", "4")
    monkeypatch.setenv("HEALTH_HOST", "0.0.0.0")
    monkeypatch.setenv("PORT", "9000")

    settings = load_settings()

    assert settings.database_echo is True
    assert settings.database_pool_size == 3
    assert settings.database_max_overflow == 4
    assert settings.health_host == "0.0.0.0"
    assert settings.port == 9000


def test_settings_load_local_env_file_without_overwriting_process_env(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    original_cwd = Path.cwd()
    (tmp_path / ".env").write_text(
        "TELEGRAM_BOT_TOKEN=file-token\nDATABASE_URL='postgresql://localhost/from-file'\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)

    try:
        settings = load_settings()

        assert settings.telegram_bot_token == "file-token"
        assert settings.database_url == "postgresql://localhost/from-file"
    finally:
        # Windows cannot remove a temporary directory while it is the process cwd.
        monkeypatch.chdir(original_cwd)


@pytest.mark.asyncio
async def test_database_from_settings_creates_async_engine_without_connecting() -> None:
    settings = Settings(
        telegram_bot_token="test-token",
        database_url="postgresql://user:secret@localhost/library",
    )
    database = Database.from_settings(settings)

    try:
        assert database.engine.url.drivername == "postgresql+asyncpg"
        assert database.engine.pool._pre_ping is True
    finally:
        await database.dispose()


@pytest.mark.asyncio
async def test_owned_repository_query_contains_owner_filter() -> None:
    session = FakeSession(transaction=False)
    item_id = uuid4()

    await LibraryItemRepository(session).get_by_id(42, item_id)

    compiled = str(session.statements[0].compile(dialect=postgresql.dialect()))
    assert "library_items.owner_telegram_user_id" in compiled
    params = session.statements[0].compile(dialect=postgresql.dialect()).params
    assert any(key.startswith("owner_telegram_user_id") for key in params)


@pytest.mark.asyncio
async def test_mutating_repository_requires_explicit_transaction() -> None:
    session = FakeSession(transaction=False)

    with pytest.raises(TransactionRequiredError):
        await LibraryItemRepository(session).create(42, content_kind="text", plain_text="hello")

    with pytest.raises(TransactionRequiredError):
        await IngestionRepository(session).save_item(
            42,
            telegram_update_id=7,
            content_kind="text",
            plain_text="hello",
        )


@pytest.mark.asyncio
async def test_repository_rejects_owner_mismatch_with_bound_session() -> None:
    session = FakeSession(transaction=True)
    session.info["owner_telegram_user_id"] = 42

    with pytest.raises(OwnershipViolationError):
        await LibraryItemRepository(session).get_by_id(43, uuid4())


def test_unit_of_work_exposes_all_repository_boundaries() -> None:
    work = DatabaseUnitOfWork(FakeSession(transaction=True))

    assert work.items.session is work.session
    assert work.ingestion.session is work.session
    assert work.organization.session is work.session
    assert work.search.session is work.session


def test_database_driver_errors_are_translated_to_safe_application_errors() -> None:
    error = IntegrityError("INSERT secret content", {}, RuntimeError("private driver detail"))

    translated = translate_database_error(error)

    assert isinstance(translated, DatabaseConflictError)
    assert "secret" not in str(translated).lower()
    assert "private" not in str(translated).lower()


def test_owned_repository_methods_require_an_owner_parameter() -> None:
    for method_name in ("get_by_id", "list", "create", "touch_last_accessed"):
        signature = inspect.signature(getattr(LibraryItemRepository, method_name))
        assert "owner_telegram_user_id" in signature.parameters
