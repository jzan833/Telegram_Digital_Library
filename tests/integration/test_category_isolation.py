from __future__ import annotations

import os
from uuid import uuid4

import pytest
from sqlalchemy import delete, select

from telegram_library.application.policies import RecordNotFoundError
from telegram_library.application.services.categories import CategoryService
from telegram_library.config import Settings
from telegram_library.infrastructure.database.connection import Database
from telegram_library.infrastructure.database.tables import (
    categories,
    item_categories,
    users,
)

pytestmark = pytest.mark.integration


def _integration_database() -> Database:
    if os.getenv("RUN_DATABASE_INTEGRATION") != "1":
        pytest.skip("Set RUN_DATABASE_INTEGRATION=1 to run live PostgreSQL category tests")
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        pytest.skip("DATABASE_URL is required for live PostgreSQL category tests")
    return Database.from_settings(
        Settings(
            telegram_bot_token="integration-test-only",
            database_url=database_url,
            database_pool_size=1,
            database_max_overflow=0,
        )
    )


@pytest.mark.asyncio
async def test_category_tree_and_delete_are_owner_scoped() -> None:
    database = _integration_database()
    owner_a = 830000000 + (uuid4().int % 1000000)
    owner_b = owner_a + 1000000
    parent_id = child_id = item_id = None

    try:
        async with database.transaction(owner_a) as work:
            await work.users.upsert(owner_a, username="category-a")
            inbox = await work.categories.get_or_create_inbox(owner_a)
            parent = await work.categories.create(
                owner_a,
                name="Work",
                parent_category_id=inbox["id"],
            )
            child = await work.categories.create(
                owner_a,
                name="Projects",
                parent_category_id=parent["id"],
            )
            item = await work.items.create(
                owner_a,
                content_kind="text",
                plain_text="category isolation item",
            )
            await work.organization.assign_category(
                owner_a,
                item_id=item["id"],
                category_id=parent["id"],
            )
            parent_id, child_id, item_id = parent["id"], child["id"], item["id"]

        service = CategoryService(database)
        async with database.transaction(owner_b) as work:
            await work.users.upsert(owner_b, username="category-b")
            assert await work.categories.get_by_id(owner_b, parent_id) is None
            assert await work.categories.list_children(owner_b, parent_category_id=None) == []

        with pytest.raises(RecordNotFoundError):
            await service.browse(owner_b, parent_id)

        await service.delete(owner_a, parent_id)

        async with database.session(owner_a) as session:
            child = (
                (await session.execute(select(categories).where(categories.c.id == child_id)))
                .mappings()
                .one()
            )
            inbox = (
                (
                    await session.execute(
                        select(categories).where(
                            categories.c.owner_telegram_user_id == owner_a,
                            categories.c.name_normalized == "inbox",
                        )
                    )
                )
                .mappings()
                .one()
            )
            links = (
                (
                    await session.execute(
                        select(item_categories).where(item_categories.c.item_id == item_id)
                    )
                )
                .mappings()
                .all()
            )

        assert child["parent_category_id"] == inbox["id"]
        assert [link["category_id"] for link in links] == [inbox["id"]]
    finally:
        if parent_id is not None:
            async with database.transaction(owner_a) as work:
                await work.session.execute(delete(users).where(users.c.telegram_user_id == owner_a))
        async with database.transaction(owner_b) as work:
            await work.session.execute(delete(users).where(users.c.telegram_user_id == owner_b))
        await database.dispose()
