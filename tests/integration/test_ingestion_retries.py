from __future__ import annotations

import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from aiogram.types import Chat, Document, Message, User
from sqlalchemy import func, select

from telegram_library.application.services.ingestion import IngestionService
from telegram_library.config import Settings
from telegram_library.infrastructure.database.connection import Database
from telegram_library.infrastructure.database.tables import (
    categories,
    ingestion_events,
    item_categories,
    item_search,
    library_items,
    telegram_assets,
    telegram_message_refs,
    users,
)
from telegram_library.infrastructure.telegram.adapter import TelegramAdapter

pytestmark = pytest.mark.integration


def _integration_database() -> Database:
    if os.getenv("RUN_DATABASE_INTEGRATION") != "1":
        pytest.skip("Set RUN_DATABASE_INTEGRATION=1 to run live PostgreSQL retry tests")
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        pytest.skip("DATABASE_URL is required for live PostgreSQL retry tests")
    return Database.from_settings(
        Settings(
            telegram_bot_token="integration-test-only",
            database_url=database_url,
            database_pool_size=1,
            database_max_overflow=0,
        )
    )


def _document_message(
    owner_id: int,
    *,
    message_id: int,
    protected: bool = False,
) -> Message:
    return Message(
        message_id=message_id,
        date=datetime.now(UTC),
        chat=Chat(id=owner_id, type="private"),
        from_user=User(id=owner_id, is_bot=False, first_name="Retry test"),
        has_protected_content=protected,
        caption="Retry PDF",
        document=Document(
            file_id="retry-file-id",
            file_unique_id="retry-file-unique-id",
            file_name="retry.pdf",
            mime_type="application/pdf",
            file_size=1234,
        ),
    )


async def _count_owned(session: object, table: object, owner_id: int) -> int:
    result = await session.execute(
        select(func.count()).select_from(table).where(table.c.owner_telegram_user_id == owner_id)
    )
    return int(result.scalar_one())


@pytest.mark.asyncio
async def test_repeated_update_is_idempotent_but_new_duplicate_message_is_saved() -> None:
    database = _integration_database()
    owner_id = 830000000 + (uuid4().int % 1000000)
    try:
        service = IngestionService(database, TelegramAdapter())
        original = _document_message(owner_id, message_id=77)
        duplicate_message = _document_message(owner_id, message_id=78)

        first = await service.ingest(original, telegram_update_id=910001)
        retry = await service.ingest(original, telegram_update_id=910001)
        intentional_duplicate = await service.ingest(
            duplicate_message,
            telegram_update_id=910002,
        )

        assert first.success is True
        assert retry.success is True
        assert retry.duplicate is True
        assert intentional_duplicate.success is True
        assert intentional_duplicate.duplicate is False
        assert first.item_id != intentional_duplicate.item_id

        async with database.session(owner_id) as session:
            counts = {
                "items": await _count_owned(session, library_items, owner_id),
                "assets": await _count_owned(session, telegram_assets, owner_id),
                "message_refs": await _count_owned(session, telegram_message_refs, owner_id),
                "events": await _count_owned(session, ingestion_events, owner_id),
                "categories": await _count_owned(session, categories, owner_id),
                "item_categories": await _count_owned(session, item_categories, owner_id),
                "search": await _count_owned(session, item_search, owner_id),
            }

        assert counts == {
            "items": 2,
            "assets": 2,
            "message_refs": 2,
            "events": 2,
            "categories": 1,
            "item_categories": 2,
            "search": 2,
        }
    finally:
        async with database.transaction(owner_id) as work:
            await work.session.execute(users.delete().where(users.c.telegram_user_id == owner_id))
        await database.dispose()


@pytest.mark.asyncio
async def test_failed_update_is_recorded_and_can_be_retried() -> None:
    database = _integration_database()
    owner_id = 840000000 + (uuid4().int % 1000000)
    try:
        service = IngestionService(database, TelegramAdapter())
        protected = _document_message(owner_id, message_id=88, protected=True)
        retry = _document_message(owner_id, message_id=88)

        failed = await service.ingest(protected, telegram_update_id=920001)

        async with database.session(owner_id) as session:
            failed_event = (
                (
                    await session.execute(
                        select(ingestion_events).where(
                            ingestion_events.c.owner_telegram_user_id == owner_id,
                            ingestion_events.c.telegram_update_id == 920001,
                        )
                    )
                )
                .mappings()
                .one()
            )

        saved = await service.ingest(retry, telegram_update_id=920001)

        assert failed.success is False
        assert failed.error_code == "protected"
        assert failed_event["status"] == "failed"
        assert failed_event["error_code"] == "protected"
        assert saved.success is True
        assert saved.duplicate is False

        async with database.session(owner_id) as session:
            item_count = await _count_owned(session, library_items, owner_id)
            event = (
                (
                    await session.execute(
                        select(ingestion_events).where(
                            ingestion_events.c.owner_telegram_user_id == owner_id,
                            ingestion_events.c.telegram_update_id == 920001,
                        )
                    )
                )
                .mappings()
                .one()
            )

        assert item_count == 1
        assert event["status"] == "succeeded"
        assert event["error_code"] is None
    finally:
        async with database.transaction(owner_id) as work:
            await work.session.execute(users.delete().where(users.c.telegram_user_id == owner_id))
        await database.dispose()
