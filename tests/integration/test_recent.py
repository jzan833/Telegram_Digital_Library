from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import delete

from telegram_library.config import Settings
from telegram_library.infrastructure.database.connection import Database
from telegram_library.infrastructure.database.tables import users

pytestmark = pytest.mark.integration


def _integration_database() -> Database:
    if os.getenv("RUN_DATABASE_INTEGRATION") != "1":
        pytest.skip("Set RUN_DATABASE_INTEGRATION=1 to run live PostgreSQL recent tests")
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        pytest.skip("DATABASE_URL is required for live PostgreSQL recent tests")
    return Database.from_settings(
        Settings(
            telegram_bot_token="integration-test-only",
            database_url=database_url,
            database_pool_size=1,
            database_max_overflow=0,
        )
    )


@pytest.mark.asyncio
async def test_recent_query_orders_accesses_and_isolates_owners() -> None:
    database = _integration_database()
    owner_a = 840000000 + (uuid4().int % 1000000)
    owner_b = owner_a + 1000000
    try:
        now = datetime.now(UTC)
        async with database.transaction(owner_a) as work:
            await work.users.upsert(owner_a, first_name="Recent A")
            old_item = await work.items.create(
                owner_a,
                content_kind="text",
                plain_text="old access",
            )
            new_item = await work.items.create(
                owner_a,
                content_kind="text",
                plain_text="new access",
            )
            never_accessed = await work.items.create(
                owner_a,
                content_kind="text",
                plain_text="not recent",
            )
            await work.items.touch_last_accessed(
                owner_a,
                old_item["id"],
                accessed_at=now - timedelta(minutes=5),
            )
            await work.items.touch_last_accessed(
                owner_a,
                new_item["id"],
                accessed_at=now - timedelta(minutes=1),
            )

        async with database.transaction(owner_b) as work:
            await work.users.upsert(owner_b, first_name="Recent B")
            owner_b_item = await work.items.create(
                owner_b,
                content_kind="text",
                plain_text="owner B private",
            )
            await work.items.touch_last_accessed(owner_b, owner_b_item["id"], accessed_at=now)

        async with database.transaction(owner_a) as work:
            rows = await work.items.list_recent(owner_a, limit=10)

        assert [row["plain_text"] for row in rows] == ["new access", "old access"]
        assert never_accessed["id"] not in {row["id"] for row in rows}
        assert all(row["owner_telegram_user_id"] == owner_a for row in rows)
    finally:
        async with database.transaction(owner_a) as work:
            await work.session.execute(delete(users).where(users.c.telegram_user_id == owner_a))
        async with database.transaction(owner_b) as work:
            await work.session.execute(delete(users).where(users.c.telegram_user_id == owner_b))
        await database.dispose()
