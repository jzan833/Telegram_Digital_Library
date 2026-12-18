from __future__ import annotations

from contextlib import asynccontextmanager
from uuid import uuid4

import pytest

from telegram_library.application.services.search import SearchService
from telegram_library.infrastructure.database.repositories.search import _escape_like_pattern

OWNER_A = 930000001
OWNER_B = 930000002


class FakeSearchRepository:
    def __init__(self, rows: dict[int, list[dict[str, object]]]) -> None:
        self.rows = rows
        self.calls: list[tuple[int, str, int, int]] = []

    async def search(
        self,
        owner_id: int,
        query: str,
        *,
        limit: int,
        offset: int,
    ) -> list[dict[str, object]]:
        self.calls.append((owner_id, query, limit, offset))
        matching = [
            row
            for row in self.rows.get(owner_id, [])
            if query.casefold() in " ".join(str(value) for value in row.values()).casefold()
        ]
        return matching[offset : offset + limit]


class FakeWork:
    def __init__(self, search: FakeSearchRepository) -> None:
        self.search = search


class FakeDatabase:
    def __init__(self, rows: dict[int, list[dict[str, object]]]) -> None:
        self.search = FakeSearchRepository(rows)
        self.work = FakeWork(self.search)
        self.transaction_owner_ids: list[int] = []

    @asynccontextmanager
    async def transaction(self, owner_id: int):
        self.transaction_owner_ids.append(owner_id)
        yield self.work


def result_row(owner_id: int, label: str) -> dict[str, object]:
    return {
        "owner_telegram_user_id": owner_id,
        "item_id": uuid4(),
        "content_kind": "text",
        "filename": "",
        "caption": label,
        "url": "",
        "plain_text": label,
        "notes": "",
        "category_names": "",
        "tag_names": "",
    }


@pytest.mark.asyncio
async def test_search_is_paginated_and_owner_scoped() -> None:
    rows = [result_row(OWNER_A, f"owner A {index}") for index in range(3)]
    database = FakeDatabase({OWNER_A: rows, OWNER_B: []})
    service = SearchService(database)  # type: ignore[arg-type]

    first_page = await service.search(OWNER_A, "owner", page=1, page_size=2)
    second_page = await service.search(OWNER_A, "owner", page=2, page_size=2)
    other_owner = await service.search(OWNER_B, "owner")

    assert first_page.success is True
    assert [row["caption"] for row in first_page.items] == ["owner A 0", "owner A 1"]
    assert first_page.has_next is True
    assert second_page.success is True
    assert [row["caption"] for row in second_page.items] == ["owner A 2"]
    assert second_page.has_next is False
    assert other_owner.success is True
    assert other_owner.items == []
    assert database.search.calls == [
        (OWNER_A, "owner", 3, 0),
        (OWNER_A, "owner", 3, 2),
        (OWNER_B, "owner", 11, 0),
    ]


@pytest.mark.asyncio
async def test_search_supports_projection_metadata_and_no_result_is_clear() -> None:
    row = result_row(OWNER_A, "filename caption URL note category tag")
    database = FakeDatabase({OWNER_A: [row]})
    service = SearchService(database)  # type: ignore[arg-type]

    found = await service.search(OWNER_A, "filename")
    missing = await service.search(OWNER_A, "does not exist")

    assert found.success is True
    assert found.items[0]["caption"] == "filename caption URL note category tag"
    assert missing.success is True
    assert missing.items == []


@pytest.mark.asyncio
async def test_search_accepts_a_single_character_fragment() -> None:
    row = result_row(OWNER_A, "www.redhope.site")
    database = FakeDatabase({OWNER_A: [row]})
    service = SearchService(database)  # type: ignore[arg-type]

    result = await service.search(OWNER_A, "h")

    assert result.success is True
    assert result.items == [row]


def test_search_like_pattern_escapes_wildcards() -> None:
    assert _escape_like_pattern(r"100%_ready\now") == r"100\%\_ready\\now"


@pytest.mark.asyncio
async def test_empty_and_long_queries_are_rejected_before_database_access() -> None:
    database = FakeDatabase({OWNER_A: []})
    service = SearchService(database)  # type: ignore[arg-type]

    empty = await service.search(OWNER_A, "   ")
    long_query = await service.search(OWNER_A, "x" * 201)

    assert empty.success is False
    assert empty.error_code == "invalid_query"
    assert long_query.success is False
    assert long_query.error_code == "invalid_query"
    assert database.transaction_owner_ids == []


@pytest.mark.asyncio
async def test_invalid_search_page_is_safe() -> None:
    database = FakeDatabase({OWNER_A: []})
    service = SearchService(database)  # type: ignore[arg-type]

    result = await service.search(OWNER_A, "query", page=0)

    assert result.success is False
    assert result.error_code == "invalid_page"
    assert database.transaction_owner_ids == []
