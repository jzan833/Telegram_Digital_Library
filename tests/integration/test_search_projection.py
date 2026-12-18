from __future__ import annotations

import os
from uuid import uuid4

import pytest
from sqlalchemy import delete

from telegram_library.application.services.categories import CategoryService
from telegram_library.application.services.notes import NoteService
from telegram_library.application.services.search import SearchService
from telegram_library.application.services.tags import TagService
from telegram_library.config import Settings
from telegram_library.infrastructure.database.connection import Database
from telegram_library.infrastructure.database.tables import library_items, users

pytestmark = pytest.mark.integration


def _integration_database() -> Database:
    if os.getenv("RUN_DATABASE_INTEGRATION") != "1":
        pytest.skip("Set RUN_DATABASE_INTEGRATION=1 to run live PostgreSQL projection tests")
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        pytest.skip("DATABASE_URL is required for live PostgreSQL projection tests")
    return Database.from_settings(
        Settings(
            telegram_bot_token="integration-test-only",
            database_url=database_url,
            database_pool_size=1,
            database_max_overflow=0,
        )
    )


@pytest.mark.asyncio
async def test_search_projection_tracks_save_organization_notes_delete_and_rollback() -> None:
    database = _integration_database()
    owner_a = 870000000 + (uuid4().int % 1000000)
    owner_b = owner_a + 1000000
    item_id = None
    try:
        async with database.transaction(owner_a) as work:
            await work.users.upsert(owner_a, first_name="Projection A")
            item = await work.items.create(
                owner_a,
                content_kind="text",
                plain_text="projection baseline",
            )
            await work.search.upsert(
                owner_a,
                item_id=item["id"],
                plain_text="projection baseline",
            )
            item_id = item["id"]

        search = SearchService(database)
        categories = CategoryService(database)
        tags = TagService(database)
        notes = NoteService(database)

        saved = await search.search(owner_a, "baseline")
        assert saved.success is True
        assert [row["item_id"] for row in saved.items] == [item_id]

        category = await categories.create(owner_a, name="Old Category")
        assigned_category = await categories.assign_item(
            owner_a,
            item_id=item_id,
            category_id=category["id"],
        )
        assert assigned_category is True
        assert (await search.search(owner_a, "Old Category")).items

        await categories.rename(owner_a, category["id"], name="New Category")
        assert (await search.search(owner_a, "Old Category")).items == []
        assert (await search.search(owner_a, "New Category")).items

        tag = await tags.create(owner_a, name="Old Tag")
        assert tag.success is True
        assert tag.tag is not None
        assigned_tag = await tags.assign(owner_a, item_id=item_id, tag_id=tag.tag["id"])
        assert assigned_tag.success is True
        assert (await search.search(owner_a, "Old Tag")).items

        renamed_tag = await tags.rename(owner_a, tag.tag["id"], name="New Tag")
        assert renamed_tag.success is True
        assert (await search.search(owner_a, "Old Tag")).items == []
        assert (await search.search(owner_a, "New Tag")).items

        created_note = await notes.create(owner_a, item_id=item_id, body="Old Note")
        assert created_note.success is True
        assert (await search.search(owner_a, "Old Note")).items
        assert created_note.note is not None

        updated_note = await notes.update(
            owner_a,
            item_id=item_id,
            note_id=created_note.note["id"],
            body="New Note",
        )
        assert updated_note.success is True
        assert (await search.search(owner_a, "Old Note")).items == []
        assert (await search.search(owner_a, "New Note")).items

        deleted_note = await notes.delete(
            owner_a,
            item_id=item_id,
            note_id=created_note.note["id"],
        )
        assert deleted_note.success is True
        assert (await search.search(owner_a, "New Note")).items == []

        await categories.delete(owner_a, category["id"])
        assert (await search.search(owner_a, "New Category")).items == []
        assert (await search.search(owner_a, "Inbox")).items

        rollback_category = await categories.create(owner_a, name="Rollback Category")
        with pytest.raises(RuntimeError, match="rollback projection update"):
            async with database.transaction(owner_a) as work:
                await work.organization.assign_category(
                    owner_a,
                    item_id=item_id,
                    category_id=rollback_category["id"],
                )
                await work.search.refresh_for_item(owner_a, item_id)
                raise RuntimeError("rollback projection update")

        assert (await search.search(owner_a, "Rollback Category")).items == []
        assert (await search.search(owner_a, "Inbox")).items

        async with database.transaction(owner_b) as work:
            await work.users.upsert(owner_b, first_name="Projection B")
        assert (await search.search(owner_b, "projection")).items == []

        async with database.transaction(owner_a) as work:
            await work.session.execute(
                delete(library_items).where(
                    library_items.c.owner_telegram_user_id == owner_a,
                    library_items.c.id == item_id,
                )
            )
        assert (await search.search(owner_a, "baseline")).items == []
    finally:
        async with database.transaction(owner_a) as work:
            await work.session.execute(delete(users).where(users.c.telegram_user_id == owner_a))
        async with database.transaction(owner_b) as work:
            await work.session.execute(delete(users).where(users.c.telegram_user_id == owner_b))
        await database.dispose()
