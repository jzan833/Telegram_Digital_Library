from __future__ import annotations

import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from aiogram.types import Chat, Document, Message, Update, User
from sqlalchemy import delete, select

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
        pytest.skip("Set RUN_DATABASE_INTEGRATION=1 to run live PostgreSQL content tests")
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        pytest.skip("DATABASE_URL is required for live PostgreSQL content tests")
    return Database.from_settings(
        Settings(
            telegram_bot_token="integration-test-only",
            database_url=database_url,
            database_pool_size=1,
            database_max_overflow=0,
        )
    )


@pytest.mark.asyncio
async def test_pdf_is_saved_with_metadata_and_inbox_category() -> None:
    database = _integration_database()
    owner_id = 820000000 + (uuid4().int % 1000000)
    item_id = None
    try:
        message = Message(
            message_id=77,
            date=datetime.now(UTC),
            chat=Chat(id=owner_id, type="private"),
            from_user=User(id=owner_id, is_bot=False, first_name="Integration"),
            caption="Integration PDF",
            document=Document(
                file_id="integration-file-id",
                file_unique_id="integration-file-unique-id",
                file_name="integration.pdf",
                mime_type="application/pdf",
                file_size=1234,
            ),
        )
        update = Update(update_id=uuid4().int % 100000000, message=message)
        result = await IngestionService(database, TelegramAdapter()).ingest(
            message,
            telegram_update_id=update.update_id,
        )

        assert result.success is True
        assert result.item_id is not None
        item_id = result.item_id

        async with database.session(owner_id) as session:
            item = (
                (await session.execute(select(library_items).where(library_items.c.id == item_id)))
                .mappings()
                .one()
            )
            asset = (
                (
                    await session.execute(
                        select(telegram_assets).where(telegram_assets.c.item_id == item_id)
                    )
                )
                .mappings()
                .one()
            )
            reference = (
                (
                    await session.execute(
                        select(telegram_message_refs).where(
                            telegram_message_refs.c.item_id == item_id
                        )
                    )
                )
                .mappings()
                .one()
            )
            event = (
                (
                    await session.execute(
                        select(ingestion_events).where(ingestion_events.c.item_id == item_id)
                    )
                )
                .mappings()
                .one()
            )
            category = (
                (
                    await session.execute(
                        select(categories)
                        .join(
                            item_categories,
                            (
                                categories.c.owner_telegram_user_id
                                == item_categories.c.owner_telegram_user_id
                            )
                            & (categories.c.id == item_categories.c.category_id),
                        )
                        .where(item_categories.c.item_id == item_id)
                    )
                )
                .mappings()
                .one()
            )
            projection = (
                (await session.execute(select(item_search).where(item_search.c.item_id == item_id)))
                .mappings()
                .one()
            )

        assert item["content_kind"] == "pdf"
        assert item["caption"] == "Integration PDF"
        assert asset["telegram_file_id"] == "integration-file-id"
        assert asset["telegram_file_unique_id"] == "integration-file-unique-id"
        assert asset["file_name"] == "integration.pdf"
        assert asset["mime_type"] == "application/pdf"
        assert asset["file_size_bytes"] == 1234
        assert reference["telegram_chat_id"] == owner_id
        assert reference["telegram_message_id"] == 77
        assert event["telegram_update_id"] == update.update_id
        assert event["status"] == "succeeded"
        assert category["name"] == "Inbox"
        assert projection["category_names"] == "Inbox"
    finally:
        if item_id is not None:
            async with database.transaction(owner_id) as work:
                await work.session.execute(
                    delete(users).where(users.c.telegram_user_id == owner_id)
                )
        await database.dispose()
