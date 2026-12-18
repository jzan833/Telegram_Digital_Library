from __future__ import annotations

import os
from uuid import uuid4

import pytest
from sqlalchemy import delete, text

from telegram_library.config import Settings
from telegram_library.infrastructure.database.connection import Database
from telegram_library.infrastructure.database.tables import users

pytestmark = pytest.mark.integration


def _integration_database() -> Database:
    if os.getenv("RUN_DATABASE_INTEGRATION") != "1":
        pytest.skip("Set RUN_DATABASE_INTEGRATION=1 to run live PostgreSQL isolation tests")
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        pytest.skip("DATABASE_URL is required for live PostgreSQL isolation tests")
    return Database.from_settings(
        Settings(
            telegram_bot_token="integration-test-only",
            database_url=database_url,
            database_pool_size=1,
            database_max_overflow=0,
        )
    )


@pytest.mark.asyncio
async def test_user_a_records_are_invisible_to_user_b() -> None:
    database = _integration_database()
    owner_a = 810000000 + (uuid4().int % 1000000)
    owner_b = owner_a + 1000000
    item_id = category_id = tag_id = None

    try:
        async with database.transaction(owner_a) as work:
            await work.users.upsert(owner_a, username="isolation-a")
            item = await work.items.create(
                owner_a,
                content_kind="text",
                plain_text="private isolation content",
            )
            category = await work.categories.create(owner_a, name="Private A")
            tag = await work.tags.create(owner_a, name="owner-a")
            await work.notes.create(
                owner_a,
                item_id=item["id"],
                body="private note A",
            )
            await work.organization.assign_category(
                owner_a,
                item_id=item["id"],
                category_id=category["id"],
            )
            await work.organization.assign_tag(
                owner_a,
                item_id=item["id"],
                tag_id=tag["id"],
            )
            await work.favorites.add(owner_a, item_id=item["id"])
            await work.search.upsert(
                owner_a,
                item_id=item["id"],
                plain_text="private isolation content",
                notes="private note A",
                category_names="Private A",
                tag_names="owner-a",
            )
            item_id, category_id, tag_id = (
                item["id"],
                category["id"],
                tag["id"],
            )

        async with database.transaction(owner_b) as work:
            await work.users.upsert(owner_b, username="isolation-b")
            assert await work.items.get_by_id(owner_b, item_id) is None
            assert await work.search.search(owner_b, "private isolation") == []
            assert await work.categories.get_by_id(owner_b, category_id) is None
            assert await work.tags.get_by_id(owner_b, tag_id) is None
            assert await work.notes.list_for_item(owner_b, item_id) == []
            assert await work.favorites.list(owner_b) == []
            assert not await work.organization.remove_category(
                owner_b,
                item_id=item_id,
                category_id=category_id,
            )

        async with database.session(owner_b) as session:
            rls_enabled = await session.execute(
                text(
                    "SELECT relforcerowsecurity FROM pg_class WHERE oid = 'library_items'::regclass"
                )
            )
            assert rls_enabled.scalar_one() is True
    finally:
        if item_id is not None:
            async with database.transaction(owner_a) as work:
                await work.session.execute(delete(users).where(users.c.telegram_user_id == owner_a))
        if database.engine is not None:
            await database.dispose()
