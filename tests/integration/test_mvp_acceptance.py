from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from aiogram.types import Chat, Document, Message, User
from sqlalchemy import select

from telegram_library.application.policies import RecordNotFoundError
from telegram_library.application.services.categories import CategoryService
from telegram_library.application.services.favorites import FavoriteService
from telegram_library.application.services.ingestion import IngestionService
from telegram_library.application.services.library import LibraryBrowseService
from telegram_library.application.services.notes import NoteService
from telegram_library.application.services.onboarding import OnboardingService
from telegram_library.application.services.recent import RecentService
from telegram_library.application.services.retrieval import RetrievalService
from telegram_library.application.services.search import SearchService
from telegram_library.application.services.tags import TagService
from telegram_library.infrastructure.database.tables import ingestion_events, library_items
from telegram_library.infrastructure.telegram.adapter import TelegramAdapter
from telegram_library.localization.my import messages
from tests.fixtures.integration import delete_integration_users, integration_database

pytestmark = pytest.mark.integration


class RecordingTelegram:
    """Synthetic Telegram transport that records resends without network calls."""

    def __init__(self) -> None:
        self.asset_calls: list[tuple[int, str, str | None]] = []

    async def send_asset(
        self,
        chat_id: int,
        asset: dict[str, object],
        *,
        caption: str | None,
    ) -> None:
        self.asset_calls.append((chat_id, str(asset["telegram_file_id"]), caption))

    async def send_text(self, chat_id: int, text: str) -> None:
        raise AssertionError(f"unexpected text resend for {chat_id}: {text}")


def _document_message(owner_id: int) -> Message:
    return Message(
        message_id=uuid4().int % 100000000,
        date=datetime.now(UTC),
        chat=Chat(id=owner_id, type="private"),
        from_user=User(id=owner_id, is_bot=False, first_name="Task 8.2"),
        caption="Task 8.2 acceptance document",
        document=Document(
            file_id="task-8-2-file-id",
            file_unique_id="task-8-2-file-unique-id",
            file_name="task-8-2.pdf",
            mime_type="application/pdf",
            file_size=1234,
        ),
    )


@pytest.mark.asyncio
async def test_complete_mvp_workflow_is_owner_scoped() -> None:
    """Exercise the approved MVP services together, including every owner boundary."""
    database = integration_database("MVP acceptance")
    owner_a = 890000000 + (uuid4().int % 1000000)
    owner_b = owner_a + 1000000
    item_id = None
    try:
        onboarding = OnboardingService(database)
        await onboarding.start(owner_a, username="task-8-2-a", first_name="A")
        await onboarding.start(owner_b, username="task-8-2-b", first_name="B")

        saved = await IngestionService(database, TelegramAdapter()).ingest(
            _document_message(owner_a),
            telegram_update_id=uuid4().int % 100000000,
        )
        assert saved.success is True
        assert saved.item_id is not None
        item_id = saved.item_id

        categories = CategoryService(database)
        root = await categories.browse(owner_a)
        assert any(row["name"] == "Inbox" for row in root.children)
        parent = await categories.create(owner_a, name="Task82Parent")
        child = await categories.create(
            owner_a,
            name="Task82Child",
            parent_category_id=parent["id"],
        )
        branch = await categories.browse(owner_a, parent["id"])
        assert [row["id"] for row in branch.children] == [child["id"]]
        assert (
            await categories.assign_item(
                owner_a,
                item_id=item_id,
                category_id=child["id"],
            )
            is True
        )

        tags = TagService(database)
        created_tag = await tags.create(owner_a, name="Task82Tag")
        assert created_tag.success is True
        assert created_tag.tag is not None
        tag_id = created_tag.tag["id"]
        assigned_tag = await tags.assign(owner_a, item_id=item_id, tag_id=tag_id)
        assert assigned_tag.success is True
        assert [row["id"] for row in (await tags.list_for_item(owner_a, item_id)).tags] == [tag_id]

        notes = NoteService(database)
        created_note = await notes.create(owner_a, item_id=item_id, body="Task 8.2 note")
        assert created_note.success is True
        assert created_note.note is not None
        note_id = created_note.note["id"]
        updated_note = await notes.update(
            owner_a,
            item_id=item_id,
            note_id=note_id,
            body="Task 8.2 updated note",
        )
        assert updated_note.success is True
        assert (await notes.list(owner_a, item_id)).notes[0]["body"] == "Task 8.2 updated note"

        search = SearchService(database)
        tag_search = await search.search(owner_a, "Task82Tag")
        note_search = await search.search(owner_a, "Task 8.2 updated note")
        assert tag_search.success is True and tag_search.items
        assert note_search.success is True and note_search.items

        favorites = FavoriteService(database)
        favorite = await favorites.favorite(owner_a, item_id=item_id)
        assert favorite.success is True and favorite.changed is True
        assert (await favorites.list_page(owner_a)).favorites

        telegram = RecordingTelegram()
        retrieval = RetrievalService(database, telegram)  # type: ignore[arg-type]
        resent = await retrieval.retrieve(owner_a, item_id=item_id, chat_id=owner_a)
        assert resent.success is True
        assert telegram.asset_calls == [
            (owner_a, "task-8-2-file-id", "Task 8.2 acceptance document")
        ]

        recent = await RecentService(database).list(owner_a)
        assert recent.success is True
        assert any(row["id"] == item_id for row in recent.items)
        type_page = await LibraryBrowseService(database).list_page(owner_a, "document")
        assert type_page.success is True
        assert any(row["id"] == item_id for row in type_page.items)

        with pytest.raises(RecordNotFoundError):
            await categories.browse(owner_b, parent["id"])
        with pytest.raises(RecordNotFoundError):
            await categories.assign_item(owner_b, item_id=item_id, category_id=child["id"])
        assert (await retrieval.retrieve(owner_b, item_id=item_id, chat_id=owner_b)).error_code == (
            "not_found"
        )
        assert (await tags.list_for_item(owner_b, item_id)).error_code == "item_not_found"
        assert (await tags.assign(owner_b, item_id=item_id, tag_id=tag_id)).error_code == (
            "item_not_found"
        )
        assert (await tags.rename(owner_b, tag_id, name="stolen")).error_code == "not_found"
        assert (await notes.list(owner_b, item_id)).error_code == "item_not_found"
        assert (await notes.get(owner_b, note_id)).error_code == "note_not_found"
        assert (await favorites.favorite(owner_b, item_id=item_id)).error_code == "item_not_found"
        assert (await favorites.unfavorite(owner_b, item_id=item_id)).error_code == "item_not_found"
        assert (await favorites.list_page(owner_b)).favorites == []
        assert (await RecentService(database).list(owner_b)).items == []
        assert (await LibraryBrowseService(database).list_page(owner_b, "document")).items == []
        assert (await search.search(owner_b, "Task 8.2")).items == []

        deleted_category = await categories.delete(owner_a, parent["id"])
        assert deleted_category["id"] == parent["id"]
        deleted_note = await notes.delete(owner_a, item_id=item_id, note_id=note_id)
        assert deleted_note.success is True
        assert (await favorites.unfavorite(owner_a, item_id=item_id)).success is True
        assert (await tags.unassign(owner_a, item_id=item_id, tag_id=tag_id)).success is True
        assert (await tags.remove(owner_a, tag_id)).success is True
    finally:
        await delete_integration_users(database, owner_a, owner_b)
        await database.dispose()


@pytest.mark.asyncio
async def test_unsupported_content_returns_safe_error_and_records_failure() -> None:
    """Unsupported Telegram updates must not create items or expose internals."""
    database = integration_database("unsupported-content")
    owner_id = 891000000 + (uuid4().int % 1000000)
    update_id = uuid4().int % 100000000
    try:
        message = Message(
            message_id=uuid4().int % 100000000,
            date=datetime.now(UTC),
            chat=Chat(id=owner_id, type="private"),
            from_user=User(id=owner_id, is_bot=False, first_name="Unsupported"),
        )
        result = await IngestionService(database, TelegramAdapter()).ingest(
            message,
            telegram_update_id=update_id,
        )

        assert result.success is False
        assert result.error_code == "unsupported"
        assert result.user_message == messages.CONTENT_UNSUPPORTED
        async with database.session(owner_id) as session:
            event = (
                (
                    await session.execute(
                        select(ingestion_events).where(
                            ingestion_events.c.owner_telegram_user_id == owner_id,
                            ingestion_events.c.telegram_update_id == update_id,
                        )
                    )
                )
                .mappings()
                .one()
            )
            item_count = (
                await session.execute(
                    select(library_items.c.id).where(
                        library_items.c.owner_telegram_user_id == owner_id
                    )
                )
            ).all()
        assert event["status"] == "failed"
        assert event["error_code"] == "unsupported"
        assert item_count == []
    finally:
        await delete_integration_users(database, owner_id)
        await database.dispose()
