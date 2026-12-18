from __future__ import annotations

import os
from uuid import uuid4

import pytest
from sqlalchemy import delete

from telegram_library.application.services.search import SearchService
from telegram_library.config import Settings
from telegram_library.infrastructure.database.connection import Database
from telegram_library.infrastructure.database.tables import users

pytestmark = pytest.mark.integration


def _integration_database() -> Database:
    if os.getenv("RUN_DATABASE_INTEGRATION") != "1":
        pytest.skip("Set RUN_DATABASE_INTEGRATION=1 to run live PostgreSQL search tests")
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        pytest.skip("DATABASE_URL is required for live PostgreSQL search tests")
    return Database.from_settings(
        Settings(
            telegram_bot_token="integration-test-only",
            database_url=database_url,
            database_pool_size=1,
            database_max_overflow=0,
        )
    )


@pytest.mark.asyncio
async def test_search_returns_only_owner_metadata_and_supports_projection_fields() -> None:
    database = _integration_database()
    owner_a = 860000000 + (uuid4().int % 1000000)
    owner_b = owner_a + 1000000
    try:
        async with database.transaction(owner_a) as work:
            await work.users.upsert(owner_a, first_name="Search A")
            item = await work.items.create(
                owner_a,
                content_kind="text",
                plain_text="private search phrase",
                caption="owner A caption",
                url="https://owner-a.example",
            )
            await work.search.upsert(
                owner_a,
                item_id=item["id"],
                caption="owner A caption",
                url="https://owner-a.example",
                plain_text="private search phrase",
                notes="owner A note",
                category_names="Owner A category",
                tag_names="owner-a-tag",
            )

        async with database.transaction(owner_b) as work:
            await work.users.upsert(owner_b, first_name="Search B")

        service = SearchService(database)
        owner_a_result = await service.search(owner_a, "owner A")
        owner_b_result = await service.search(owner_b, "owner A")

        assert owner_a_result.success is True
        assert len(owner_a_result.items) == 1
        assert owner_a_result.items[0]["owner_telegram_user_id"] == owner_a
        assert owner_b_result.success is True
        assert owner_b_result.items == []
    finally:
        async with database.transaction(owner_a) as work:
            await work.session.execute(delete(users).where(users.c.telegram_user_id == owner_a))
        async with database.transaction(owner_b) as work:
            await work.session.execute(delete(users).where(users.c.telegram_user_id == owner_b))
        await database.dispose()
