from __future__ import annotations

from contextlib import asynccontextmanager
from uuid import UUID, uuid4

import pytest

from telegram_library.application.services.favorites import FavoriteService

OWNER_A = 920000001
OWNER_B = 920000002


class FakeItems:
    def __init__(self, item_ids: list[UUID]) -> None:
        self.rows = {
            OWNER_A: {item_id: {"id": item_id, "content_kind": "text"} for item_id in item_ids},
            OWNER_B: {},
        }

    async def get_by_id(self, owner_id: int, item_id: UUID | str) -> dict[str, object] | None:
        return self.rows[owner_id].get(UUID(str(item_id)))


class FakeFavorites:
    def __init__(self, item_ids: list[UUID]) -> None:
        self.rows: dict[int, list[dict[str, object]]] = {OWNER_A: [], OWNER_B: []}
        self.item_ids = item_ids

    async def add(self, owner_id: int, *, item_id: UUID | str) -> bool:
        parsed_item_id = UUID(str(item_id))
        if any(row["item_id"] == parsed_item_id for row in self.rows[owner_id]):
            return False
        self.rows[owner_id].append({"item_id": parsed_item_id, "content_kind": "text"})
        return True

    async def remove(self, owner_id: int, *, item_id: UUID | str) -> bool:
        parsed_item_id = UUID(str(item_id))
        before = len(self.rows[owner_id])
        self.rows[owner_id] = [
            row for row in self.rows[owner_id] if row["item_id"] != parsed_item_id
        ]
        return len(self.rows[owner_id]) != before

    async def list(
        self,
        owner_id: int,
        *,
        limit: int,
        offset: int,
    ) -> list[dict[str, object]]:
        rows = self.rows[owner_id]
        return rows[offset : offset + limit]


class FakeWork:
    def __init__(self, item_ids: list[UUID]) -> None:
        self.items = FakeItems(item_ids)
        self.favorites = FakeFavorites(item_ids)


class FakeDatabase:
    def __init__(self, item_ids: list[UUID]) -> None:
        self.work = FakeWork(item_ids)
        self.transaction_owner_ids: list[int] = []

    @asynccontextmanager
    async def transaction(self, owner_id: int):
        self.transaction_owner_ids.append(owner_id)
        yield self.work


@pytest.mark.asyncio
async def test_user_can_favorite_and_unfavorite_without_duplicate_rows() -> None:
    item_id = uuid4()
    database = FakeDatabase([item_id])
    service = FavoriteService(database)  # type: ignore[arg-type]

    added = await service.favorite(OWNER_A, item_id=item_id)
    duplicate = await service.favorite(OWNER_A, item_id=item_id)
    removed = await service.unfavorite(OWNER_A, item_id=item_id)
    removed_again = await service.unfavorite(OWNER_A, item_id=item_id)

    assert added.success is True
    assert added.changed is True
    assert duplicate.success is True
    assert duplicate.changed is False
    assert removed.success is True
    assert removed.changed is True
    assert removed_again.success is True
    assert removed_again.changed is False
    assert database.work.favorites.rows[OWNER_A] == []


@pytest.mark.asyncio
async def test_favorites_are_owner_scoped_and_unknown_item_cannot_be_favorited() -> None:
    item_id = uuid4()
    database = FakeDatabase([item_id])
    service = FavoriteService(database)  # type: ignore[arg-type]

    owner_b_add = await service.favorite(OWNER_B, item_id=item_id)
    owner_a_list = await service.list_page(OWNER_A)
    owner_b_list = await service.list_page(OWNER_B)

    assert owner_b_add.success is False
    assert owner_b_add.error_code == "item_not_found"
    assert owner_a_list.success is True
    assert owner_a_list.favorites == []
    assert owner_b_list.success is True
    assert owner_b_list.favorites == []


@pytest.mark.asyncio
async def test_favorite_listing_is_paginated_and_reports_next_page() -> None:
    item_ids = [uuid4() for _ in range(3)]
    database = FakeDatabase(item_ids)
    service = FavoriteService(database)  # type: ignore[arg-type]
    for item_id in item_ids:
        result = await service.favorite(OWNER_A, item_id=item_id)
        assert result.success is True

    first_page = await service.list_page(OWNER_A, page=1, page_size=2)
    second_page = await service.list_page(OWNER_A, page=2, page_size=2)

    assert first_page.success is True
    assert len(first_page.favorites) == 2
    assert first_page.page == 1
    assert first_page.has_next is True
    assert second_page.success is True
    assert len(second_page.favorites) == 1
    assert second_page.page == 2
    assert second_page.has_next is False


@pytest.mark.asyncio
async def test_invalid_favorite_page_and_item_id_return_safe_errors() -> None:
    database = FakeDatabase([uuid4()])
    service = FavoriteService(database)  # type: ignore[arg-type]

    invalid_page = await service.list_page(OWNER_A, page=0)
    invalid_id = await service.favorite(OWNER_A, item_id="not-a-uuid")

    assert invalid_page.success is False
    assert invalid_page.error_code == "invalid_page"
    assert invalid_id.success is False
    assert invalid_id.error_code == "invalid_id"
