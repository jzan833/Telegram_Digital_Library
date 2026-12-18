from __future__ import annotations

from contextlib import asynccontextmanager
from uuid import UUID, uuid4

import pytest

from telegram_library.application.policies import DatabaseConflictError
from telegram_library.application.services.tags import TagService
from telegram_library.bot.keyboards.tags import (
    item_tag_button,
    tag_actions_keyboard,
    tag_menu_keyboard,
)
from telegram_library.infrastructure.database.repositories.tags import normalize_tag_name

OWNER_A = 910000001
OWNER_B = 910000002


class FakeTags:
    def __init__(self) -> None:
        tag_id = uuid4()
        self.rows: dict[int, dict[UUID, dict[str, object]]] = {
            OWNER_A: {
                tag_id: {
                    "id": tag_id,
                    "owner_telegram_user_id": OWNER_A,
                    "name": "Work Notes",
                    "name_normalized": "work notes",
                }
            },
            OWNER_B: {},
        }
        self.links: set[tuple[int, UUID, UUID]] = set()

    async def get_by_id(self, owner_id: int, tag_id: UUID | str) -> dict[str, object] | None:
        return self.rows[owner_id].get(UUID(str(tag_id)))

    async def list(self, owner_id: int, *, limit: int, offset: int) -> list[dict[str, object]]:
        values = list(self.rows[owner_id].values())
        return values[offset : offset + limit]

    async def create(self, owner_id: int, *, name: str) -> dict[str, object]:
        normalized = normalize_tag_name(name)
        if any(row["name_normalized"] == normalized for row in self.rows[owner_id].values()):
            raise DatabaseConflictError("duplicate")
        tag_id = uuid4()
        row = {
            "id": tag_id,
            "owner_telegram_user_id": owner_id,
            "name": " ".join(name.split()),
            "name_normalized": normalized,
        }
        self.rows[owner_id][tag_id] = row
        return row

    async def list_item_ids(self, owner_id: int, tag_id: UUID | str) -> list[UUID]:
        parsed_tag = UUID(str(tag_id))
        return [
            item_id
            for owner, item_id, linked_tag in self.links
            if owner == owner_id and linked_tag == parsed_tag
        ]

    async def list_items(
        self,
        owner_id: int,
        tag_id: UUID | str,
        *,
        limit: int,
        offset: int,
    ) -> list[dict[str, object]]:
        item_ids = await self.list_item_ids(owner_id, tag_id)
        rows = [
            {
                "id": item_id,
                "content_kind": "pdf",
                "filename": "guide.pdf",
            }
            for item_id in item_ids
        ]
        return rows[offset : offset + limit]

    async def rename(self, owner_id: int, tag_id: UUID | str, *, name: str) -> dict[str, object]:
        row = self.rows[owner_id][UUID(str(tag_id))]
        row["name"] = " ".join(name.split())
        row["name_normalized"] = normalize_tag_name(name)
        return row

    async def delete(self, owner_id: int, tag_id: UUID | str) -> bool:
        parsed_tag = UUID(str(tag_id))
        if self.rows[owner_id].pop(parsed_tag, None) is None:
            return False
        self.links = {
            link for link in self.links if not (link[0] == owner_id and link[2] == parsed_tag)
        }
        return True

    async def list_for_item(self, owner_id: int, item_id: UUID | str) -> list[dict[str, object]]:
        parsed_item = UUID(str(item_id))
        linked_tags = {
            tag_id
            for owner, linked_item, tag_id in self.links
            if owner == owner_id and linked_item == parsed_item
        }
        return [row for tag_id, row in self.rows[owner_id].items() if tag_id in linked_tags]


class FakeItems:
    def __init__(self, item_id: UUID) -> None:
        self.rows = {OWNER_A: {item_id: {"id": item_id}}, OWNER_B: {}}

    async def get_by_id(self, owner_id: int, item_id: UUID | str) -> dict[str, object] | None:
        return self.rows[owner_id].get(UUID(str(item_id)))


class FakeOrganization:
    def __init__(self, tags: FakeTags) -> None:
        self.tags = tags

    async def assign_tag(self, owner_id: int, *, item_id: UUID | str, tag_id: UUID | str) -> bool:
        link = (owner_id, UUID(str(item_id)), UUID(str(tag_id)))
        if link in self.tags.links:
            return False
        self.tags.links.add(link)
        return True

    async def remove_tag(self, owner_id: int, *, item_id: UUID | str, tag_id: UUID | str) -> bool:
        link = (owner_id, UUID(str(item_id)), UUID(str(tag_id)))
        if link not in self.tags.links:
            return False
        self.tags.links.remove(link)
        return True


class FakeSearch:
    def __init__(self) -> None:
        self.refresh_calls: list[tuple[int, UUID]] = []

    async def refresh_for_item(self, owner_id: int, item_id: UUID | str) -> None:
        self.refresh_calls.append((owner_id, UUID(str(item_id))))


class FakeWork:
    def __init__(self, item_id: UUID) -> None:
        self.tags = FakeTags()
        self.items = FakeItems(item_id)
        self.organization = FakeOrganization(self.tags)
        self.search = FakeSearch()


class FakeDatabase:
    def __init__(self, item_id: UUID) -> None:
        self.work = FakeWork(item_id)
        self.transaction_owner_ids: list[int] = []

    @asynccontextmanager
    async def transaction(self, owner_id: int):
        self.transaction_owner_ids.append(owner_id)
        yield self.work


@pytest.mark.asyncio
async def test_tag_crud_assignment_and_projection_refresh_are_owner_scoped() -> None:
    item_id = uuid4()
    database = FakeDatabase(item_id)
    service = TagService(database)  # type: ignore[arg-type]
    original_id = next(iter(database.work.tags.rows[OWNER_A]))

    created = await service.create(OWNER_A, name="  Personal   Notes ")
    assert created.success is True
    assert created.tag is not None
    assert created.tag["name"] == "Personal Notes"

    assigned = await service.assign(OWNER_A, item_id=item_id, tag_id=original_id)
    assert assigned.success is True
    assert assigned.changed is True
    assert database.work.search.refresh_calls == [(OWNER_A, item_id)]

    listed = await service.list_for_item(OWNER_A, item_id)
    assert listed.success is True
    assert [tag["name"] for tag in listed.tags] == ["Work Notes"]

    renamed = await service.rename(OWNER_A, original_id, name="  Project   Notes ")
    assert renamed.success is True
    assert renamed.tag is not None
    assert renamed.tag["name"] == "Project Notes"

    unassigned = await service.unassign(OWNER_A, item_id=item_id, tag_id=original_id)
    assert unassigned.success is True
    assert unassigned.changed is True

    removed = await service.remove(OWNER_A, original_id)
    assert removed.success is True
    empty = await service.list_for_item(OWNER_A, item_id)
    assert empty.success is True
    assert empty.tags == []


@pytest.mark.asyncio
async def test_other_owner_cannot_display_or_assign_known_tag_and_item_ids() -> None:
    item_id = uuid4()
    database = FakeDatabase(item_id)
    service = TagService(database)  # type: ignore[arg-type]
    tag_id = next(iter(database.work.tags.rows[OWNER_A]))

    listed = await service.list(OWNER_B)
    assert listed.success is True
    assert listed.tags == []

    assigned = await service.assign(OWNER_B, item_id=item_id, tag_id=tag_id)
    assert assigned.success is False
    assert assigned.error_code == "item_not_found"

    displayed = await service.list_for_item(OWNER_B, item_id)
    assert displayed.success is False
    assert displayed.error_code == "item_not_found"


@pytest.mark.asyncio
async def test_tag_browse_returns_the_items_assigned_to_the_tag() -> None:
    item_id = uuid4()
    database = FakeDatabase(item_id)
    service = TagService(database)  # type: ignore[arg-type]
    tag_id = next(iter(database.work.tags.rows[OWNER_A]))

    assigned = await service.assign(OWNER_A, item_id=item_id, tag_id=tag_id)
    page = await service.list_items(OWNER_A, tag_id)

    assert assigned.success is True
    assert page.success is True
    assert page.tag is not None and page.tag["id"] == tag_id
    assert page.items[0]["id"] == item_id
    assert page.items[0]["filename"] == "guide.pdf"


def test_tag_detail_keyboard_shows_tagged_item_names() -> None:
    tag_id = uuid4()
    item_id = uuid4()
    markup = tag_actions_keyboard(
        str(tag_id),
        [{"id": item_id, "content_kind": "pdf", "filename": "guide.pdf"}],
    )

    buttons = [button for row in markup.inline_keyboard for button in row]
    assert any(button.text == "📕 guide.pdf" for button in buttons)
    assert any(button.callback_data == f"item:{item_id}" for button in buttons)


@pytest.mark.asyncio
async def test_duplicate_and_invalid_tag_names_are_rejected_safely() -> None:
    database = FakeDatabase(uuid4())
    service = TagService(database)  # type: ignore[arg-type]

    duplicate = await service.create(OWNER_A, name=" work   notes ")
    invalid = await service.create(OWNER_A, name="   ")

    assert duplicate.success is False
    assert duplicate.error_code == "duplicate_name"
    assert invalid.success is False
    assert invalid.error_code == "invalid_name"
    assert normalize_tag_name("  Work   Notes ") == "work notes"


def test_tag_keyboards_show_names_and_hide_uuid_steps_from_the_user() -> None:
    tag_id = uuid4()
    item_id = uuid4()
    menu = tag_menu_keyboard([{"id": tag_id, "name": "Work Notes"}])
    item_menu = item_tag_button(str(item_id))

    menu_buttons = [button for row in menu.inline_keyboard for button in row]
    item_buttons = [button for row in item_menu.inline_keyboard for button in row]

    assert menu_buttons[0].text == "🏷️ Work Notes"
    assert str(tag_id) not in menu_buttons[0].text
    assert menu_buttons[-1].callback_data == "tag:add"
    assert item_buttons[0].callback_data == f"tag:item:{item_id}"
