from __future__ import annotations

from contextlib import asynccontextmanager
from uuid import uuid4

import pytest

from telegram_library.application.services.library import LibraryBrowseService, LibraryPage
from telegram_library.bot.keyboards.types import (
    type_items_delete_confirmation,
    type_menu_keyboard,
    type_page_keyboard,
)
from telegram_library.localization.my import messages

OWNER_ID = 940000001


class FakeItems:
    def __init__(self) -> None:
        self.rows = [
            {"id": uuid4(), "content_kind": "pdf", "caption": "Physics PDF"},
            {"id": uuid4(), "content_kind": "pdf", "caption": "Math PDF"},
            {"id": uuid4(), "content_kind": "photo", "caption": "Lab photo"},
        ]
        self.calls: list[tuple[int, str, int, int]] = []

    async def list_by_content_kind(
        self,
        owner_id: int,
        content_kind: str,
        *,
        limit: int,
        offset: int,
    ) -> list[dict[str, object]]:
        self.calls.append((owner_id, content_kind, limit, offset))
        rows = [row for row in self.rows if row["content_kind"] == content_kind]
        return rows[offset : offset + limit]


class FakeWork:
    def __init__(self) -> None:
        self.items = FakeItems()


class FakeDatabase:
    def __init__(self) -> None:
        self.work = FakeWork()

    @asynccontextmanager
    async def transaction(self, owner_id: int):
        yield self.work


@pytest.mark.asyncio
async def test_content_type_folder_is_owner_scoped_and_paginated() -> None:
    database = FakeDatabase()
    service = LibraryBrowseService(database)  # type: ignore[arg-type]

    first = await service.list_page(OWNER_ID, "pdf", page=1, page_size=1)
    second = await service.list_page(OWNER_ID, "pdf", page=2, page_size=1)
    invalid = await service.list_page(OWNER_ID, "spreadsheet")

    assert first.success is True
    assert first.title == "📕 PDF"
    assert len(first.items) == 1
    assert first.has_next is True
    assert second.items[0]["caption"] == "Math PDF"
    assert invalid.success is False
    assert invalid.error_code == "invalid_type"
    assert database.work.items.calls == [
        (OWNER_ID, "pdf", 2, 0),
        (OWNER_ID, "pdf", 2, 1),
    ]


def test_type_keyboards_use_clear_emoji_navigation_without_uuid_text() -> None:
    menu = type_menu_keyboard()
    menu_buttons = [button for row in menu.inline_keyboard for button in row]
    assert any(button.text == "📕 PDF" for button in menu_buttons)
    assert menu_buttons[-1].callback_data == "category:root"

    item_id = uuid4()
    page = type_page_keyboard(
        LibraryPage(
            success=True,
            items=[{"id": item_id, "content_kind": "pdf", "caption": "Physics"}],
            page=1,
            has_next=False,
            content_kind="pdf",
        )
    )
    visible_text = " ".join(button.text for row in page.inline_keyboard for button in row)
    assert str(item_id) not in visible_text
    assert "Physics" in visible_text
    assert messages.ITEM_HOME_BUTTON in visible_text
    assert messages.ITEMS_DELETE_ALL_BUTTON in visible_text

    confirmation = type_items_delete_confirmation("pdf")
    confirmation_callbacks = [
        button.callback_data for row in confirmation.inline_keyboard for button in row
    ]
    assert "type:delete:confirm:pdf" in confirmation_callbacks
