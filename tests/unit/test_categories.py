from __future__ import annotations

from contextlib import asynccontextmanager
from uuid import uuid4

import pytest

from telegram_library.application.policies import ProtectedCategoryError
from telegram_library.application.services.categories import CategoryService, CategoryView
from telegram_library.application.services.shell import _category_page_text
from telegram_library.bot.keyboards.categories import (
    category_delete_confirmation,
    category_detail_keyboard,
    category_items_delete_confirmation,
    category_keyboard,
    item_actions_keyboard,
    item_category_keyboard,
    item_delete_confirmation,
)
from telegram_library.localization.my import messages

OWNER_ID = 910000001


class FakeCategories:
    def __init__(self) -> None:
        self.inbox = {"id": uuid4(), "name": "Inbox", "is_system": True, "parent_category_id": None}
        self.parent = {
            "id": uuid4(),
            "name": "Work",
            "is_system": False,
            "parent_category_id": self.inbox["id"],
        }
        self.child = {
            "id": uuid4(),
            "name": "Projects",
            "is_system": False,
            "parent_category_id": self.parent["id"],
        }
        self.rows = {
            self.inbox["id"]: self.inbox,
            self.parent["id"]: self.parent,
            self.child["id"]: self.child,
        }
        self.reparent_calls: list[tuple[object, object]] = []

    async def get_or_create_inbox(self, owner_id: int) -> dict[str, object]:
        assert owner_id == OWNER_ID
        return self.inbox

    async def get_by_id(self, owner_id: int, category_id: object) -> dict[str, object] | None:
        assert owner_id == OWNER_ID
        return self.rows.get(category_id)

    async def list_children(
        self,
        owner_id: int,
        *,
        parent_category_id: object | None = None,
    ) -> list[dict[str, object]]:
        assert owner_id == OWNER_ID
        return [
            row for row in self.rows.values() if row["parent_category_id"] == parent_category_id
        ]

    async def create(self, owner_id: int, **kwargs: object) -> dict[str, object]:
        assert owner_id == OWNER_ID
        row = {
            "id": uuid4(),
            "name": kwargs["name"],
            "parent_category_id": kwargs["parent_category_id"],
            "is_system": False,
        }
        self.rows[row["id"]] = row
        return row

    async def rename(self, owner_id: int, category_id: object, *, name: str) -> dict[str, object]:
        assert owner_id == OWNER_ID
        row = self.rows[category_id]
        row["name"] = name
        return row

    async def reparent_children(
        self,
        owner_id: int,
        category_id: object,
        *,
        parent_category_id: object,
    ) -> int:
        assert owner_id == OWNER_ID
        self.reparent_calls.append((category_id, parent_category_id))
        for row in self.rows.values():
            if row["parent_category_id"] == category_id:
                row["parent_category_id"] = parent_category_id
        return 1

    async def delete(self, owner_id: int, category_id: object) -> dict[str, object]:
        assert owner_id == OWNER_ID
        return self.rows.pop(category_id)


class FakeOrganization:
    def __init__(self) -> None:
        self.reassign_calls: list[tuple[object, object]] = []
        self.assign_calls: list[tuple[object, object]] = []
        self.move_calls: list[tuple[object, object]] = []
        self.list_items_calls: list[tuple[object, int, int]] = []
        self.category_items: list[dict[str, object]] = []

    async def assign_category(
        self,
        owner_id: int,
        *,
        item_id: object,
        category_id: object,
    ) -> bool:
        assert owner_id == OWNER_ID
        self.assign_calls.append((item_id, category_id))
        return True

    async def list_item_ids_for_category(
        self,
        owner_id: int,
        category_id: object,
    ) -> list[object]:
        assert owner_id == OWNER_ID
        return []

    async def list_items_for_category(
        self,
        owner_id: int,
        category_id: object,
        *,
        limit: int = 10,
        offset: int = 0,
    ) -> list[dict[str, object]]:
        assert owner_id == OWNER_ID
        self.list_items_calls.append((category_id, limit, offset))
        return self.category_items[offset : offset + limit]

    async def move_item_to_category(
        self,
        owner_id: int,
        *,
        item_id: object,
        category_id: object,
    ) -> bool:
        assert owner_id == OWNER_ID
        self.move_calls.append((item_id, category_id))
        return True

    async def reassign_category(
        self,
        owner_id: int,
        *,
        from_category_id: object,
        to_category_id: object,
    ) -> int:
        assert owner_id == OWNER_ID
        self.reassign_calls.append((from_category_id, to_category_id))
        return 1


class FakeWork:
    def __init__(self) -> None:
        self.categories = FakeCategories()
        self.organization = FakeOrganization()
        self.items = FakeItems()
        self.search = FakeSearch()


class FakeItems:
    def __init__(self) -> None:
        self.item_id = uuid4()

    async def get_by_id(self, owner_id: int, item_id: object) -> dict[str, object] | None:
        assert owner_id == OWNER_ID
        return {"id": self.item_id} if item_id == self.item_id else None


class FakeSearch:
    def __init__(self) -> None:
        self.refresh_calls: list[tuple[int, object]] = []

    async def refresh_for_item(self, owner_id: int, item_id: object) -> None:
        assert owner_id == OWNER_ID
        self.refresh_calls.append((owner_id, item_id))


class FakeDatabase:
    def __init__(self) -> None:
        self.work = FakeWork()
        self.transaction_owner_ids: list[int] = []

    @asynccontextmanager
    async def transaction(self, owner_id: int):
        self.transaction_owner_ids.append(owner_id)
        yield self.work


@pytest.mark.asyncio
async def test_category_creation_is_owner_bound_and_supports_nesting() -> None:
    database = FakeDatabase()
    service = CategoryService(database)  # type: ignore[arg-type]

    created = await service.create(
        OWNER_ID,
        name="  Personal Projects ",
        parent_category_id=database.work.categories.parent["id"],
    )

    assert created["name"] == "Personal Projects"
    assert created["parent_category_id"] == database.work.categories.parent["id"]
    assert database.transaction_owner_ids == [OWNER_ID]


@pytest.mark.asyncio
async def test_inbox_cannot_contain_new_subfolders() -> None:
    database = FakeDatabase()
    service = CategoryService(database)  # type: ignore[arg-type]

    with pytest.raises(ProtectedCategoryError, match="cannot contain subfolders"):
        await service.create(
            OWNER_ID,
            name="Not inside Inbox",
            parent_category_id=database.work.categories.inbox["id"],
        )


@pytest.mark.asyncio
async def test_deleting_category_moves_children_to_inbox_in_one_service_flow() -> None:
    database = FakeDatabase()
    service = CategoryService(database)  # type: ignore[arg-type]
    parent_id = database.work.categories.parent["id"]
    inbox_id = database.work.categories.inbox["id"]

    deleted = await service.delete(OWNER_ID, parent_id)

    assert deleted["id"] == parent_id
    assert database.work.categories.child["parent_category_id"] == inbox_id
    assert database.work.categories.reparent_calls == [(parent_id, inbox_id)]
    assert database.work.organization.reassign_calls == [(parent_id, inbox_id)]
    assert parent_id not in database.work.categories.rows


@pytest.mark.asyncio
async def test_inbox_cannot_be_renamed_or_deleted() -> None:
    database = FakeDatabase()
    service = CategoryService(database)  # type: ignore[arg-type]
    inbox_id = database.work.categories.inbox["id"]

    with pytest.raises(ProtectedCategoryError):
        await service.rename(OWNER_ID, inbox_id, name="Archive")
    with pytest.raises(ProtectedCategoryError):
        await service.delete(OWNER_ID, inbox_id)


@pytest.mark.asyncio
async def test_item_can_be_assigned_only_through_the_owner_bound_service() -> None:
    database = FakeDatabase()
    service = CategoryService(database)  # type: ignore[arg-type]
    changed = await service.assign_item(
        OWNER_ID,
        item_id=database.work.items.item_id,
        category_id=database.work.categories.parent["id"],
    )

    assert changed is True
    assert database.work.organization.reassign_calls == []
    assert database.work.organization.assign_calls == [
        (database.work.items.item_id, database.work.categories.parent["id"])
    ]


@pytest.mark.asyncio
async def test_item_move_replaces_folder_link_and_refreshes_search() -> None:
    database = FakeDatabase()
    service = CategoryService(database)  # type: ignore[arg-type]

    moved = await service.move_item(
        OWNER_ID,
        item_id=database.work.items.item_id,
        category_id=database.work.categories.parent["id"],
    )

    assert moved is True
    assert database.work.organization.move_calls == [
        (database.work.items.item_id, database.work.categories.parent["id"])
    ]
    assert database.work.search.refresh_calls == [(OWNER_ID, database.work.items.item_id)]


@pytest.mark.asyncio
async def test_category_browse_returns_a_clear_folder_breadcrumb() -> None:
    database = FakeDatabase()
    service = CategoryService(database)  # type: ignore[arg-type]

    view = await service.browse(OWNER_ID, database.work.categories.parent["id"])

    assert [row["name"] for row in view.breadcrumb] == ["Inbox", "Work"]


@pytest.mark.asyncio
async def test_inbox_browse_keeps_all_content_types_and_supports_next_page() -> None:
    database = FakeDatabase()
    database.work.organization.category_items = [
        {"id": uuid4(), "content_kind": "text"},
        {"id": uuid4(), "content_kind": "video"},
        {"id": uuid4(), "content_kind": "photo"},
    ]
    service = CategoryService(database)  # type: ignore[arg-type]

    first = await service.browse(
        OWNER_ID,
        database.work.categories.inbox["id"],
        page_size=2,
    )
    second = await service.browse(
        OWNER_ID,
        database.work.categories.inbox["id"],
        page=2,
        page_size=2,
    )

    assert [row["content_kind"] for row in first.items] == ["text", "video"]
    assert first.has_next is True
    assert [row["content_kind"] for row in second.items] == ["photo"]
    assert second.has_next is False
    assert database.work.organization.list_items_calls == [
        (database.work.categories.inbox["id"], 3, 0),
        (database.work.categories.inbox["id"], 3, 2),
    ]


def test_category_keyboard_contains_owner_validated_actions() -> None:
    database = FakeDatabase()
    view = CategoryView(
        parent=None,
        children=[database.work.categories.inbox, database.work.categories.parent],
    )
    markup = category_keyboard(view)
    callbacks = [button.callback_data for row in markup.inline_keyboard for button in row]

    assert f"category:detail:{database.work.categories.parent['id']}" in callbacks
    assert "category:create:root" in callbacks
    assert "type:menu" in callbacks

    detail = category_detail_keyboard(database.work.categories.parent)
    detail_callbacks = [button.callback_data for row in detail.inline_keyboard for button in row]
    assert f"category:create:{database.work.categories.parent['id']}" in detail_callbacks
    assert f"category:rename:{database.work.categories.parent['id']}" in detail_callbacks
    assert f"category:delete:{database.work.categories.parent['id']}" in detail_callbacks

    child = {**database.work.categories.parent, "id": uuid4(), "name": "Algebra"}
    nested_detail = category_detail_keyboard(
        database.work.categories.parent,
        children=[child],
    )
    nested_callbacks = [
        button.callback_data for row in nested_detail.inline_keyboard for button in row
    ]
    assert f"category:detail:{child['id']}" in nested_callbacks

    inbox_detail = category_detail_keyboard(database.work.categories.inbox)
    inbox_callbacks = [
        button.callback_data for row in inbox_detail.inline_keyboard for button in row
    ]
    assert f"category:create:{database.work.categories.inbox['id']}" not in inbox_callbacks
    assert f"category:enter:{database.work.categories.inbox['id']}" not in inbox_callbacks
    assert f"category:rename:{database.work.categories.inbox['id']}" not in inbox_callbacks
    assert f"category:delete:{database.work.categories.inbox['id']}" not in inbox_callbacks

    confirmation = category_delete_confirmation(str(database.work.categories.parent["id"]))
    confirmation_callbacks = [
        button.callback_data for row in confirmation.inline_keyboard for button in row
    ]
    assert confirmation_callbacks[0].startswith("category:confirm_delete:")
    assert messages.CATEGORY_DELETE_CANCEL_BUTTON


def test_category_page_does_not_show_uuid_instructions_to_users() -> None:
    database = FakeDatabase()
    view = CategoryView(parent=None, children=[database.work.categories.parent])

    page = _category_page_text(view)

    assert str(database.work.categories.parent["id"]) not in page
    assert messages.CATEGORY_LIST_TITLE in page
    assert messages.CATEGORY_FOLDER_COUNT.format(count=1) in page
    assert page.count(messages.CATEGORY_LIST_TITLE) == 1
    markup = category_keyboard(view)
    visible_text = " ".join(button.text for row in markup.inline_keyboard for button in row)
    assert database.work.categories.parent["name"] in visible_text


def test_category_detail_shows_readable_folder_items_without_uuid_text() -> None:
    database = FakeDatabase()
    item_id = database.work.items.item_id
    markup = category_detail_keyboard(
        database.work.categories.parent,
        [{"id": item_id, "content_kind": "document", "caption": "Physics PDF"}],
    )
    buttons = [button for row in markup.inline_keyboard for button in row]

    assert any(button.callback_data == f"item:{item_id}" for button in buttons)
    assert any(button.text == "📕 Physics PDF" for button in buttons)
    assert all(str(item_id) not in button.text for button in buttons)


def test_folder_item_button_prefers_the_uploaded_filename() -> None:
    database = FakeDatabase()
    item_id = database.work.items.item_id
    markup = category_detail_keyboard(
        database.work.categories.parent,
        [
            {
                "id": item_id,
                "content_kind": "pdf",
                "caption": "A long caption that should not hide the file name",
                "filename": "chemistry-notes.pdf",
            }
        ],
    )
    buttons = [button for row in markup.inline_keyboard for button in row]

    assert any(button.text == "📕 chemistry-notes.pdf" for button in buttons)


def test_inbox_uses_a_clear_unsorted_label_in_user_facing_navigation() -> None:
    database = FakeDatabase()
    view = CategoryView(parent=None, children=[database.work.categories.inbox])

    markup = category_keyboard(view)
    visible_text = " ".join(button.text for row in markup.inline_keyboard for button in row)
    page = _category_page_text(
        CategoryView(parent=database.work.categories.inbox, children=[], items=[])
    )

    assert messages.CATEGORY_INBOX_LABEL in visible_text
    assert "Inbox" in visible_text
    assert "Default" in visible_text
    assert messages.CATEGORY_INBOX_LABEL in page


def test_library_root_puts_the_automatic_type_folder_first() -> None:
    database = FakeDatabase()
    markup = category_keyboard(CategoryView(parent=None, children=[database.work.categories.inbox]))

    first_button = markup.inline_keyboard[0][0]
    assert first_button.text == messages.TYPE_ROOT_BUTTON
    assert first_button.callback_data == "type:menu"


def test_item_category_picker_hides_item_and_category_id_steps() -> None:
    database = FakeDatabase()
    view = CategoryView(
        parent=None,
        children=[database.work.categories.inbox, database.work.categories.parent],
    )
    item_id = str(database.work.items.item_id)

    actions = item_actions_keyboard(item_id)
    action_texts = [button.text for row in actions.inline_keyboard for button in row]
    picker = item_category_keyboard(view)
    picker_texts = [button.text for row in picker.inline_keyboard for button in row]

    assert messages.ITEM_CATEGORY_BUTTON in action_texts
    assert messages.TAG_ITEM_BUTTON in action_texts
    assert messages.NOTE_ADD_BUTTON not in action_texts
    assert messages.NOTE_LIST_BUTTON not in action_texts
    assert messages.FAVORITE_ADD_BUTTON not in action_texts
    assert messages.ITEM_DELETE_BUTTON in action_texts
    callbacks = [button.callback_data for row in actions.inline_keyboard for button in row]
    assert f"tag:add-item:{item_id}" in callbacks
    assert f"item:folder-new:{item_id}" in callbacks
    assert any(database.work.categories.parent["name"] in text for text in picker_texts)
    assert item_id not in " ".join(picker_texts)


def test_item_delete_requires_a_confirmation_button() -> None:
    item_id = str(uuid4())
    markup = item_delete_confirmation(item_id)
    buttons = [button for row in markup.inline_keyboard for button in row]

    assert buttons[0].text == messages.ITEM_DELETE_CONFIRM_BUTTON
    assert buttons[0].callback_data == f"item:delete:confirm:{item_id}"
    assert buttons[1].text == messages.ITEM_DELETE_CANCEL_BUTTON


def test_folder_bulk_delete_callbacks_stay_within_telegram_limit() -> None:
    category_id = str(uuid4())
    markup = category_items_delete_confirmation(category_id)
    callbacks = [button.callback_data or "" for row in markup.inline_keyboard for button in row]

    assert f"category:confirm_items:{category_id}" in callbacks
    assert f"category:cancel_items:{category_id}" in callbacks
    assert all(len(callback.encode("utf-8")) <= 64 for callback in callbacks)
