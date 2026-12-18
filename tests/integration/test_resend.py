from __future__ import annotations

import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import delete, select

from telegram_library.application.services.retrieval import RetrievalService
from telegram_library.config import Settings
from telegram_library.infrastructure.database.connection import Database
from telegram_library.infrastructure.database.tables import library_items, users

pytestmark = pytest.mark.integration


class RecordingTelegram:
    def __init__(self) -> None:
        self.text_calls: list[tuple[int, str]] = []

    async def send_text(self, chat_id: int, text: str) -> None:
        self.text_calls.append((chat_id, text))

    async def send_asset(
        self, chat_id: int, asset: dict[str, object], *, caption: str | None
    ) -> None:
        raise AssertionError("text integration fixture should not send an asset")


def _integration_database() -> Database:
    if os.getenv("RUN_DATABASE_INTEGRATION") != "1":
        pytest.skip("Set RUN_DATABASE_INTEGRATION=1 to run live PostgreSQL resend tests")
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        pytest.skip("DATABASE_URL is required for live PostgreSQL resend tests")
    return Database.from_settings(
        Settings(
            telegram_bot_token="integration-test-only",
            database_url=database_url,
            database_pool_size=1,
            database_max_overflow=0,
        )
    )


@pytest.mark.asyncio
async def test_text_resend_is_owner_scoped_and_updates_recent_timestamp() -> None:
    database = _integration_database()
    owner_a = 830000000 + (uuid4().int % 1000000)
    owner_b = owner_a + 1000000
    item_id = None
    try:
        async with database.transaction(owner_a) as work:
            await work.users.upsert(owner_a, first_name="Resend A")
            item = await work.items.create(
                owner_a,
                content_kind="text",
                plain_text="owner A private text",
            )
            item_id = item["id"]
        async with database.transaction(owner_b) as work:
            await work.users.upsert(owner_b, first_name="Resend B")

        telegram = RecordingTelegram()
        service = RetrievalService(database, telegram)  # type: ignore[arg-type]

        owner_b_result = await service.retrieve(owner_b, item_id=item_id, chat_id=owner_b)
        owner_a_result = await service.retrieve(owner_a, item_id=item_id, chat_id=owner_a)

        assert owner_b_result.success is False
        assert owner_b_result.error_code == "not_found"
        assert owner_a_result.success is True
        assert telegram.text_calls == [(owner_a, "owner A private text")]

        async with database.session(owner_a) as session:
            row = (
                (await session.execute(select(library_items).where(library_items.c.id == item_id)))
                .mappings()
                .one()
            )
        assert row["last_accessed_at"] is not None
        assert row["last_accessed_at"] <= datetime.now(UTC)
    finally:
        if item_id is not None:
            async with database.transaction(owner_a) as work:
                await work.session.execute(delete(users).where(users.c.telegram_user_id == owner_a))
            async with database.transaction(owner_b) as work:
                await work.session.execute(delete(users).where(users.c.telegram_user_id == owner_b))
        await database.dispose()
