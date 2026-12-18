"""Opt-in PostgreSQL helpers shared by integration acceptance tests."""

from __future__ import annotations

import os

import pytest
from sqlalchemy import delete

from telegram_library.config import Settings
from telegram_library.infrastructure.database.connection import Database
from telegram_library.infrastructure.database.tables import users


def integration_database(test_name: str) -> Database:
    """Open the configured test database without ever printing its URL."""
    if os.getenv("RUN_DATABASE_INTEGRATION") != "1":
        pytest.skip(f"Set RUN_DATABASE_INTEGRATION=1 to run live PostgreSQL {test_name} tests")
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        pytest.skip(f"DATABASE_URL is required for live PostgreSQL {test_name} tests")
    return Database.from_settings(
        Settings(
            telegram_bot_token="integration-test-only",
            database_url=database_url,
            database_pool_size=1,
            database_max_overflow=0,
        )
    )


async def delete_integration_users(database: Database, *owner_ids: int) -> None:
    """Remove synthetic owners and all composite-FK child rows after a test."""
    for owner_id in owner_ids:
        async with database.transaction(owner_id) as work:
            await work.session.execute(delete(users).where(users.c.telegram_user_id == owner_id))


__all__ = ["delete_integration_users", "integration_database"]
