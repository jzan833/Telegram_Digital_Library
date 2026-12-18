from __future__ import annotations

from contextlib import asynccontextmanager
from uuid import UUID, uuid4

import pytest

from telegram_library.application.services.notes import NoteService
from telegram_library.bot.keyboards.categories import item_actions_keyboard
from telegram_library.bot.keyboards.notes import item_note_keyboard, note_list_keyboard
from telegram_library.localization.my import messages

OWNER_A = 920000001
OWNER_B = 920000002
ITEM_A = uuid4()
ITEM_B = uuid4()


class FakeItems:
    def __init__(self) -> None:
        self.rows = {
            OWNER_A: {ITEM_A: {"id": ITEM_A}, ITEM_B: {"id": ITEM_B}},
            OWNER_B: {},
        }

    async def get_by_id(self, owner_id: int, item_id: UUID | str) -> dict[str, object] | None:
        return self.rows[owner_id].get(UUID(str(item_id)))


class FakeNotes:
    def __init__(self) -> None:
        self.rows: dict[int, dict[UUID, dict[str, object]]] = {
            OWNER_A: {},
            OWNER_B: {},
        }

    async def get_by_id(self, owner_id: int, note_id: UUID | str) -> dict[str, object] | None:
        return self.rows[owner_id].get(UUID(str(note_id)))

    async def list_for_item(
        self,
        owner_id: int,
        item_id: UUID | str,
        *,
        limit: int,
        offset: int,
    ) -> list[dict[str, object]]:
        parsed_item_id = UUID(str(item_id))
        values = [
            note for note in self.rows[owner_id].values() if note["item_id"] == parsed_item_id
        ]
        return values[offset : offset + limit]

    async def create(
        self,
        owner_id: int,
        *,
        item_id: UUID | str,
        body: str,
    ) -> dict[str, object]:
        if not body.strip():
            raise ValueError("note body must not be empty")
        note_id = uuid4()
        note = {"id": note_id, "item_id": UUID(str(item_id)), "body": body.strip()}
        self.rows[owner_id][note_id] = note
        return note

    async def update_body(
        self,
        owner_id: int,
        note_id: UUID | str,
        *,
        body: str,
    ) -> dict[str, object]:
        if not body.strip():
            raise ValueError("note body must not be empty")
        note = self.rows[owner_id][UUID(str(note_id))]
        note["body"] = body.strip()
        return note

    async def delete(self, owner_id: int, note_id: UUID | str) -> bool:
        return self.rows[owner_id].pop(UUID(str(note_id)), None) is not None


class FakeSearch:
    def __init__(self) -> None:
        self.refresh_calls: list[tuple[int, UUID]] = []

    async def refresh_for_item(self, owner_id: int, item_id: UUID | str) -> None:
        self.refresh_calls.append((owner_id, UUID(str(item_id))))


class FakeWork:
    def __init__(self) -> None:
        self.items = FakeItems()
        self.notes = FakeNotes()
        self.search = FakeSearch()


class FakeDatabase:
    def __init__(self) -> None:
        self.work = FakeWork()
        self.transaction_owner_ids: list[int] = []

    @asynccontextmanager
    async def transaction(self, owner_id: int):
        self.transaction_owner_ids.append(owner_id)
        yield self.work


@pytest.mark.asyncio
async def test_notes_crud_refreshes_owner_search_projection() -> None:
    database = FakeDatabase()
    service = NoteService(database)  # type: ignore[arg-type]

    first = await service.create(OWNER_A, item_id=ITEM_A, body="First note")
    second = await service.create(OWNER_A, item_id=ITEM_A, body="Second note")
    assert first.success is True
    assert second.success is True
    assert first.note is not None
    assert second.note is not None

    listed = await service.list(OWNER_A, ITEM_A)
    assert listed.success is True
    assert [note["body"] for note in listed.notes] == ["First note", "Second note"]

    updated = await service.update(
        OWNER_A,
        item_id=ITEM_A,
        note_id=first.note["id"],
        body="Edited note",
    )
    deleted = await service.delete(
        OWNER_A,
        item_id=ITEM_A,
        note_id=second.note["id"],
    )
    remaining = await service.list(OWNER_A, ITEM_A)

    assert updated.success is True
    assert deleted.success is True
    assert [note["body"] for note in remaining.notes] == ["Edited note"]
    assert database.work.search.refresh_calls == [
        (OWNER_A, ITEM_A),
        (OWNER_A, ITEM_A),
        (OWNER_A, ITEM_A),
        (OWNER_A, ITEM_A),
    ]


@pytest.mark.asyncio
async def test_notes_cannot_cross_owner_or_item_boundaries() -> None:
    database = FakeDatabase()
    service = NoteService(database)  # type: ignore[arg-type]

    note = await service.create(OWNER_A, item_id=ITEM_B, body="Private note")
    assert note.note is not None

    other_owner = await service.list(OWNER_B, ITEM_A)
    wrong_item = await service.update(
        OWNER_A,
        item_id=ITEM_A,
        note_id=note.note["id"],
        body="Should not change",
    )
    wrong_delete = await service.delete(
        OWNER_A,
        item_id=ITEM_A,
        note_id=note.note["id"],
    )

    assert other_owner.success is False
    assert other_owner.error_code == "item_not_found"
    assert wrong_item.success is False
    assert wrong_item.error_code == "note_not_found"
    assert wrong_delete.success is False
    assert wrong_delete.error_code == "note_not_found"
    assert database.work.notes.rows[OWNER_A][note.note["id"]]["body"] == "Private note"


@pytest.mark.asyncio
async def test_empty_note_body_is_rejected_without_a_note() -> None:
    database = FakeDatabase()
    service = NoteService(database)  # type: ignore[arg-type]

    result = await service.create(OWNER_A, item_id=ITEM_A, body="  ")

    assert result.success is False
    assert result.error_code == "invalid_body_or_id"
    assert database.work.notes.rows[OWNER_A] == {}


def test_note_buttons_keep_ids_in_callback_data_and_hide_them_from_users() -> None:
    note_id = uuid4()
    item_id = str(ITEM_A)
    note_rows = [{"id": note_id, "item_id": ITEM_A, "body": "Private note"}]

    list_markup = note_list_keyboard(item_id, note_rows)
    item_markup = item_note_keyboard(item_id)
    action_markup = item_actions_keyboard(item_id)
    visible_text = " ".join(
        button.text
        for markup in (list_markup, item_markup, action_markup)
        for row in markup.inline_keyboard
        for button in row
    )
    callback_data = " ".join(
        button.callback_data or ""
        for markup in (list_markup, item_markup, action_markup)
        for row in markup.inline_keyboard
        for button in row
    )

    assert str(note_id) not in visible_text
    assert str(ITEM_A) not in visible_text
    assert messages.NOTE_ADD_BUTTON in visible_text
    assert messages.NOTE_LIST_BUTTON in visible_text
    assert str(note_id) in callback_data
    assert str(ITEM_A) in callback_data
