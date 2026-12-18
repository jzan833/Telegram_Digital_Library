from __future__ import annotations

import os
from uuid import uuid4

import pytest
from sqlalchemy import delete, select

from telegram_library.application.services.notes import NoteService
from telegram_library.config import Settings
from telegram_library.infrastructure.database.connection import Database
from telegram_library.infrastructure.database.tables import item_notes, item_search, users

pytestmark = pytest.mark.integration


def _integration_database() -> Database:
    if os.getenv("RUN_DATABASE_INTEGRATION") != "1":
        pytest.skip("Set RUN_DATABASE_INTEGRATION=1 to run live PostgreSQL note tests")
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        pytest.skip("DATABASE_URL is required for live PostgreSQL note tests")
    return Database.from_settings(
        Settings(
            telegram_bot_token="integration-test-only",
            database_url=database_url,
            database_pool_size=1,
            database_max_overflow=0,
        )
    )


@pytest.mark.asyncio
async def test_notes_crud_updates_search_and_remains_owner_scoped() -> None:
    database = _integration_database()
    owner_a = 850000000 + (uuid4().int % 1000000)
    owner_b = owner_a + 1000000
    item_id = note_id = None
    try:
        async with database.transaction(owner_a) as work:
            await work.users.upsert(owner_a, username="notes-a")
            item = await work.items.create(
                owner_a,
                content_kind="text",
                plain_text="note search item",
            )
            await work.search.upsert(
                owner_a,
                item_id=item["id"],
                plain_text="note search item",
            )
            item_id = item["id"]

        service = NoteService(database)
        created = await service.create(owner_a, item_id=item_id, body="alpha note")
        assert created.success is True
        assert created.note is not None
        note_id = created.note["id"]

        async with database.session(owner_a) as session:
            projection = (
                (
                    await session.execute(
                        select(item_search).where(
                            item_search.c.owner_telegram_user_id == owner_a,
                            item_search.c.item_id == item_id,
                        )
                    )
                )
                .mappings()
                .one()
            )
        assert projection["notes"] == "alpha note"

        updated = await service.update(
            owner_a,
            item_id=item_id,
            note_id=note_id,
            body="updated note",
        )
        listed = await service.list(owner_a, item_id)
        assert updated.success is True
        assert listed.success is True
        assert [note["body"] for note in listed.notes] == ["updated note"]

        async with database.session(owner_a) as session:
            projection = (
                (await session.execute(select(item_search).where(item_search.c.item_id == item_id)))
                .mappings()
                .one()
            )
        assert projection["notes"] == "updated note"

        other_owner = await service.list(owner_b, item_id)
        assert other_owner.success is False
        assert other_owner.error_code == "item_not_found"

        deleted = await service.delete(owner_a, item_id=item_id, note_id=note_id)
        assert deleted.success is True

        async with database.session(owner_a) as session:
            notes = (
                (await session.execute(select(item_notes).where(item_notes.c.item_id == item_id)))
                .mappings()
                .all()
            )
            projection = (
                (await session.execute(select(item_search).where(item_search.c.item_id == item_id)))
                .mappings()
                .one()
            )
        assert notes == []
        assert projection["notes"] == ""
    finally:
        async with database.transaction(owner_a) as work:
            await work.session.execute(delete(users).where(users.c.telegram_user_id == owner_a))
        async with database.transaction(owner_b) as work:
            await work.session.execute(delete(users).where(users.c.telegram_user_id == owner_b))
        await database.dispose()
