from __future__ import annotations

from contextlib import asynccontextmanager
from uuid import UUID, uuid4

import pytest

from telegram_library.application.services.items import ItemService

OWNER_ID = 950000001


class FakeItems:
    def __init__(self) -> None:
        self.item_id = uuid4()
        self.deleted: list[tuple[int, UUID | str]] = []
        self.folder_deleted: list[tuple[int, UUID | str]] = []
        self.type_deleted: list[tuple[int, str]] = []

    async def delete(self, owner_id: int, item_id: UUID | str) -> bool:
        assert owner_id == OWNER_ID
        if item_id != self.item_id:
            return False
        self.deleted.append((owner_id, item_id))
        return True

    async def delete_by_category(self, owner_id: int, category_id: UUID | str) -> int:
        assert owner_id == OWNER_ID
        self.folder_deleted.append((owner_id, category_id))
        return 3

    async def delete_by_content_kind(self, owner_id: int, content_kind: str) -> int:
        assert owner_id == OWNER_ID
        self.type_deleted.append((owner_id, content_kind))
        return 2


class FakeCategories:
    def __init__(self) -> None:
        self.folder_id = uuid4()

    async def get_by_id(self, owner_id: int, category_id: UUID | str) -> dict[str, object] | None:
        assert owner_id == OWNER_ID
        return {"id": self.folder_id} if category_id == self.folder_id else None


class FakeWork:
    def __init__(self) -> None:
        self.items = FakeItems()
        self.categories = FakeCategories()


class FakeDatabase:
    def __init__(self) -> None:
        self.work = FakeWork()

    @asynccontextmanager
    async def transaction(self, owner_id: int):
        assert owner_id == OWNER_ID
        yield self.work


@pytest.mark.asyncio
async def test_item_delete_is_owner_bound_and_returns_safe_result() -> None:
    database = FakeDatabase()
    service = ItemService(database)  # type: ignore[arg-type]

    result = await service.delete(OWNER_ID, database.work.items.item_id)
    missing = await service.delete(OWNER_ID, uuid4())

    assert result.success is True
    assert result.user_message == "Item ကို ဖျက်ပြီးပါပြီ။"
    assert missing.success is False
    assert missing.error_code == "not_found"
    assert database.work.items.deleted == [(OWNER_ID, database.work.items.item_id)]


@pytest.mark.asyncio
async def test_item_delete_rejects_an_invalid_owner_before_database_access() -> None:
    database = FakeDatabase()
    service = ItemService(database)  # type: ignore[arg-type]

    result = await service.delete(0, database.work.items.item_id)

    assert result.success is False
    assert result.error_code == "invalid_item"
    assert database.work.items.deleted == []


@pytest.mark.asyncio
async def test_bulk_delete_supports_folder_and_automatic_type_scopes() -> None:
    database = FakeDatabase()
    service = ItemService(database)  # type: ignore[arg-type]

    folder_result = await service.delete_folder_items(
        OWNER_ID,
        database.work.categories.folder_id,
    )
    type_result = await service.delete_content_kind(OWNER_ID, "pdf")

    assert folder_result.success is True
    assert folder_result.user_message == "✅ 3 ခု"
    assert type_result.success is True
    assert type_result.user_message == "✅ 2 ခု"
    assert database.work.items.folder_deleted == [(OWNER_ID, database.work.categories.folder_id)]
    assert database.work.items.type_deleted == [(OWNER_ID, "pdf")]
