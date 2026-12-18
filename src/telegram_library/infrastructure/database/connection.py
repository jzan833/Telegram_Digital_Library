"""SQLAlchemy Async connection and transaction boundary."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

from sqlalchemy import exc as sqlalchemy_exc
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from telegram_library.application.policies import (
    DatabaseConfigurationError,
    require_owner_telegram_user_id,
    translate_database_error,
)

if TYPE_CHECKING:
    from telegram_library.config import Settings
    from telegram_library.infrastructure.database.unit_of_work import DatabaseUnitOfWork


def normalize_database_url(database_url: str) -> str:
    """Return an asyncpg URL while normalizing libpq/Neon query parameters."""
    if not database_url.strip():
        raise DatabaseConfigurationError("DATABASE_URL must not be empty.")

    try:
        parsed = make_url(database_url)
    except Exception as error:  # SQLAlchemy raises multiple URL parse exceptions.
        raise DatabaseConfigurationError("DATABASE_URL is invalid.") from error

    if parsed.drivername in {"postgres", "postgresql"}:
        parsed = parsed.set(drivername="postgresql+asyncpg")
    elif parsed.drivername != "postgresql+asyncpg":
        raise DatabaseConfigurationError("DATABASE_URL must use PostgreSQL.")

    # Neon provides a libpq-style URL. SQLAlchemy passes URL query parameters
    # as keyword arguments to asyncpg, so translate supported names and remove
    # channel_binding, which asyncpg does not expose as a connect() argument.
    query = dict(parsed.query)
    if "sslmode" in query and "ssl" not in query:
        query["ssl"] = query.pop("sslmode")
    if "connect_timeout" in query and "timeout" not in query:
        query["timeout"] = query.pop("connect_timeout")
    query.pop("channel_binding", None)
    parsed = parsed.set(query=query)
    return parsed.render_as_string(hide_password=False)


def create_database_engine(
    database_url: str,
    *,
    echo: bool = False,
    pool_size: int = 5,
    max_overflow: int = 10,
) -> AsyncEngine:
    """Create an async PostgreSQL engine from environment-backed settings."""
    if pool_size < 1:
        raise DatabaseConfigurationError("database pool size must be positive.")
    if max_overflow < 0:
        raise DatabaseConfigurationError("database max overflow must not be negative.")

    return create_async_engine(
        normalize_database_url(database_url),
        echo=echo,
        pool_pre_ping=True,
        pool_size=pool_size,
        max_overflow=max_overflow,
    )


def create_session_factory(
    engine: AsyncEngine,
) -> async_sessionmaker[AsyncSession]:
    """Create non-expiring async sessions for repository operations."""
    return async_sessionmaker(engine, expire_on_commit=False, autoflush=False)


async def _bind_owner_context(session: AsyncSession, owner_telegram_user_id: int) -> int:
    """Bind the authenticated owner to the current PostgreSQL transaction."""
    owner_id = require_owner_telegram_user_id(owner_telegram_user_id)
    try:
        await session.execute(
            text("SELECT set_config('app.current_telegram_user_id', :owner_id, true)"),
            {"owner_id": str(owner_id)},
        )
    except sqlalchemy_exc.SQLAlchemyError as error:
        raise translate_database_error(error) from error
    session.info["owner_telegram_user_id"] = owner_id
    return owner_id


class Database:
    """Own the engine and expose safe read and transactional session scopes."""

    def __init__(
        self,
        database_url: str,
        *,
        echo: bool = False,
        pool_size: int = 5,
        max_overflow: int = 10,
    ) -> None:
        self.engine = create_database_engine(
            database_url,
            echo=echo,
            pool_size=pool_size,
            max_overflow=max_overflow,
        )
        self.session_factory = create_session_factory(self.engine)

    @classmethod
    def from_settings(cls, settings: Settings) -> Database:
        """Build the database boundary from environment-backed application settings."""
        return cls(
            settings.database_url,
            echo=settings.database_echo,
            pool_size=settings.database_pool_size,
            max_overflow=settings.database_max_overflow,
        )

    @asynccontextmanager
    async def session(self, owner_telegram_user_id: int) -> AsyncIterator[AsyncSession]:
        """Yield a session bound to one authenticated Telegram owner."""
        async with self.session_factory() as session:
            try:
                await _bind_owner_context(session, owner_telegram_user_id)
                yield session
            except sqlalchemy_exc.SQLAlchemyError as error:
                raise translate_database_error(error) from error

    @asynccontextmanager
    async def transaction(self, owner_telegram_user_id: int) -> AsyncIterator[DatabaseUnitOfWork]:
        """Yield owner-bound repositories in an all-or-nothing transaction."""
        from telegram_library.infrastructure.database.unit_of_work import DatabaseUnitOfWork

        try:
            async with self.session_factory.begin() as session:
                owner_id = await _bind_owner_context(session, owner_telegram_user_id)
                yield DatabaseUnitOfWork(session, owner_id)
        except sqlalchemy_exc.SQLAlchemyError as error:
            raise translate_database_error(error) from error

    async def dispose(self) -> None:
        """Close all pooled database connections during application shutdown."""
        await self.engine.dispose()
