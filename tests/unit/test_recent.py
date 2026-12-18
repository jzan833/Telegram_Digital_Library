from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from telegram_library.application.services.recent import RecentService
from telegram_library.application.services.retrieval import RetrievalService
from telegram_library.domain.errors import TelegramDeliveryError

OWNER_A = 920000001
OWNER_B = 920000002
CHAT_ID = 920000003


class FakeRecentItems:
    def __init__(self, rows: dict[int, list[dict[str, object]]]) -> None:
        self.rows = rows
        self.list_calls: list[tuple[int, int, int]] = []

    async def list_recent(
        self,
        owner_id: int,
        *,
        limit: int,
        offset: int,
    ) -> list[dict[str, object]]:
        self.list_calls.append((owner_id, limit, offset))
        rows = [
            row for row in self.rows.get(owner_id, []) if row.get("last_accessed_at") is not None
        ]
        rows.sort(
            key=lambda row: (
                row["last_accessed_at"],
                row["created_at"],
                str(row["id"]),
            ),
            reverse=True,
        )
        return rows[offset : offset + limit]

    async def get_by_id(self, owner_id: int, item_id: UUID | str) -> dict[str, object] | None:
        parsed_id = UUID(str(item_id))
        return next(
            (row for row in self.rows.get(owner_id, []) if row["id"] == parsed_id),
            None,
        )

    async def touch_last_accessed(self, owner_id: int, item_id: UUID | str) -> None:
        parsed_id = UUID(str(item_id))
        accessed_at = datetime.now(UTC)
        for row in self.rows.get(owner_id, []):
            if row["id"] == parsed_id:
                row["last_accessed_at"] = accessed_at
                return


class FakeWork:
    def __init__(self, rows: dict[int, list[dict[str, object]]]) -> None:
        self.items = FakeRecentItems(rows)
        self.assets = SimpleNamespace(list_for_item=self.list_assets)
        self.messages = SimpleNamespace(list_for_item=self.list_messages)

    async def list_assets(self, owner_id: int, item_id: UUID | str) -> list[dict[str, object]]:
        return []

    async def list_messages(self, owner_id: int, item_id: UUID | str) -> list[dict[str, object]]:
        return []


class FakeDatabase:
    def __init__(self, rows: dict[int, list[dict[str, object]]]) -> None:
        self.work = FakeWork(rows)

    @asynccontextmanager
    async def transaction(self, owner_id: int):
        yield self.work


class FailingTelegram:
    async def send_asset(
        self,
        chat_id: int,
        asset: dict[str, object],
        *,
        caption: str | None,
    ) -> None:
        raise TelegramDeliveryError("test delivery failure")

    async def send_text(self, chat_id: int, text: str) -> None:
        raise TelegramDeliveryError("test delivery failure")


def make_item(
    owner_id: int,
    *,
    accessed_at: datetime | None,
    created_at: datetime,
    text: str,
) -> dict[str, object]:
    return {
        "id": uuid4(),
        "owner_telegram_user_id": owner_id,
        "content_kind": "text",
        "plain_text": text,
        "caption": None,
        "url": None,
        "created_at": created_at,
        "last_accessed_at": accessed_at,
    }


@pytest.mark.asyncio
async def test_recent_items_are_ordered_by_last_successful_access() -> None:
    now = datetime.now(UTC)
    newest = make_item(
        OWNER_A,
        accessed_at=now - timedelta(minutes=1),
        created_at=now - timedelta(days=2),
        text="newest access",
    )
    older = make_item(
        OWNER_A,
        accessed_at=now - timedelta(minutes=5),
        created_at=now,
        text="older access",
    )
    never_accessed = make_item(
        OWNER_A,
        accessed_at=None,
        created_at=now + timedelta(minutes=1),
        text="not recent",
    )
    database = FakeDatabase({OWNER_A: [older, never_accessed, newest], OWNER_B: []})

    result = await RecentService(database).list(OWNER_A)

    assert result.success is True
    assert [row["plain_text"] for row in result.items] == ["newest access", "older access"]
    assert database.work.items.list_calls == [(OWNER_A, 11, 0)]


@pytest.mark.asyncio
async def test_recent_items_are_paginated_and_owner_scoped() -> None:
    now = datetime.now(UTC)
    owner_a_rows = [
        make_item(
            OWNER_A,
            accessed_at=now - timedelta(minutes=index),
            created_at=now - timedelta(minutes=index),
            text=f"owner A {index}",
        )
        for index in range(3)
    ]
    owner_b_row = make_item(
        OWNER_B,
        accessed_at=now,
        created_at=now,
        text="owner B private",
    )
    database = FakeDatabase({OWNER_A: owner_a_rows, OWNER_B: [owner_b_row]})

    page = await RecentService(database).list(OWNER_A, limit=2, offset=1)
    other_owner_page = await RecentService(database).list(OWNER_B)

    assert page.success is True
    assert [row["plain_text"] for row in page.items] == ["owner A 1", "owner A 2"]
    assert page.has_next is False
    assert [row["plain_text"] for row in other_owner_page.items] == ["owner B private"]
    assert database.work.items.list_calls == [(OWNER_A, 3, 1), (OWNER_B, 11, 0)]


@pytest.mark.asyncio
async def test_failed_retrieval_does_not_change_recent_ordering() -> None:
    now = datetime.now(UTC)
    first = make_item(
        OWNER_A,
        accessed_at=now - timedelta(minutes=1),
        created_at=now - timedelta(minutes=1),
        text="first",
    )
    second = make_item(
        OWNER_A,
        accessed_at=now - timedelta(minutes=2),
        created_at=now - timedelta(minutes=2),
        text="second",
    )
    database = FakeDatabase({OWNER_A: [first, second]})
    retrieval = RetrievalService(database, FailingTelegram())  # type: ignore[arg-type]

    result = await retrieval.retrieve(OWNER_A, item_id=second["id"], chat_id=CHAT_ID)
    recent = await RecentService(database).list(OWNER_A)

    assert result.success is False
    assert [row["plain_text"] for row in recent.items] == ["first", "second"]
    assert first["last_accessed_at"] == now - timedelta(minutes=1)
    assert second["last_accessed_at"] == now - timedelta(minutes=2)


@pytest.mark.asyncio
async def test_invalid_recent_pagination_is_safe() -> None:
    result = await RecentService(FakeDatabase({OWNER_A: []})).list(OWNER_A, limit=0)

    assert result.success is False
    assert result.error_code == "invalid_pagination"
