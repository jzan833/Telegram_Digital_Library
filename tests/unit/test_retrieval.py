from __future__ import annotations

from contextlib import asynccontextmanager
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from telegram_library.application.services.retrieval import RetrievalService
from telegram_library.domain.errors import TelegramDeliveryError
from telegram_library.infrastructure.telegram.adapter import TelegramAdapter
from telegram_library.localization.my import messages

OWNER_A = 910000001
OWNER_B = 910000002
CHAT_ID = 910000003


class FakeWork:
    def __init__(self, item: dict[str, object] | None, assets: list[dict[str, object]]) -> None:
        self.item = item
        self.asset_rows = assets
        self.touch_calls: list[tuple[int, UUID]] = []
        self.items = SimpleNamespace(
            get_by_id=self.get_item,
            touch_last_accessed=self.touch_last_accessed,
        )
        self.assets_repository = SimpleNamespace(list_for_item=self.list_assets)
        self.assets = self.assets_repository
        self.messages = SimpleNamespace(list_for_item=self.list_messages)

    async def get_item(self, owner_id: int, item_id: UUID | str) -> dict[str, object] | None:
        if owner_id != OWNER_A or self.item is None:
            return None
        if UUID(str(item_id)) != self.item["id"]:
            return None
        return self.item

    async def list_assets(self, owner_id: int, item_id: UUID | str) -> list[dict[str, object]]:
        return self.asset_rows if owner_id == OWNER_A else []

    async def list_messages(self, owner_id: int, item_id: UUID | str) -> list[dict[str, object]]:
        return [{"telegram_message_id": 44}] if owner_id == OWNER_A else []

    async def touch_last_accessed(self, owner_id: int, item_id: UUID | str) -> None:
        self.touch_calls.append((owner_id, UUID(str(item_id))))


class FakeDatabase:
    def __init__(self, work: FakeWork) -> None:
        self.work = work
        self.transaction_owners: list[int] = []

    @asynccontextmanager
    async def transaction(self, owner_id: int):
        self.transaction_owners.append(owner_id)
        yield self.work


class FakeTelegram:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.asset_calls: list[tuple[int, dict[str, object], str | None]] = []
        self.text_calls: list[tuple[int, str]] = []

    async def send_asset(
        self,
        chat_id: int,
        asset: dict[str, object],
        *,
        caption: str | None = None,
    ) -> None:
        if self.fail:
            raise TelegramDeliveryError("test delivery failure")
        self.asset_calls.append((chat_id, asset, caption))

    async def send_text(self, chat_id: int, text: str) -> None:
        if self.fail:
            raise TelegramDeliveryError("test delivery failure")
        self.text_calls.append((chat_id, text))


def make_service(
    item: dict[str, object] | None,
    assets: list[dict[str, object]],
    telegram: FakeTelegram,
) -> tuple[RetrievalService, FakeWork, FakeDatabase]:
    work = FakeWork(item, assets)
    database = FakeDatabase(work)
    return RetrievalService(database, telegram), work, database


@pytest.mark.asyncio
async def test_retrieve_media_uses_file_id_caption_and_updates_recent_timestamp() -> None:
    item_id = uuid4()
    item = {
        "id": item_id,
        "owner_telegram_user_id": OWNER_A,
        "content_kind": "document",
        "caption": "Original caption",
        "plain_text": None,
        "url": None,
    }
    asset = {
        "asset_kind": "document",
        "telegram_file_id": "telegram-file-id",
        "file_name": "original.pdf",
    }
    telegram = FakeTelegram()
    service, work, database = make_service(item, [asset], telegram)

    result = await service.retrieve(OWNER_A, item_id=item_id, chat_id=CHAT_ID)

    assert result.success is True
    assert telegram.asset_calls == [(CHAT_ID, asset, "Original caption")]
    assert work.touch_calls == [(OWNER_A, item_id)]
    assert database.transaction_owners == [OWNER_A, OWNER_A]


@pytest.mark.asyncio
async def test_retrieve_collection_resends_all_assets_and_group_text() -> None:
    item_id = uuid4()
    item = {
        "id": item_id,
        "owner_telegram_user_id": OWNER_A,
        "content_kind": "collection",
        "caption": "📦 အစုလိုက်",
        "plain_text": "a saved link",
        "url": "www.example.com",
    }
    assets = [
        {"asset_kind": "photo", "telegram_file_id": "photo-id"},
        {"asset_kind": "video", "telegram_file_id": "video-id"},
    ]
    telegram = FakeTelegram()
    service, work, _ = make_service(item, assets, telegram)

    result = await service.retrieve(OWNER_A, item_id=item_id, chat_id=CHAT_ID)

    assert result.success is True
    assert [call[1]["telegram_file_id"] for call in telegram.asset_calls] == [
        "photo-id",
        "video-id",
    ]
    assert telegram.asset_calls[0][2] == "📦 Collection — 🖼️ Photo × 1 · 🎬 Video × 1"
    assert telegram.asset_calls[1][2] is None
    assert telegram.text_calls == [(CHAT_ID, "a saved link")]
    assert work.touch_calls == [(OWNER_A, item_id)]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("content_kind", "plain_text", "url", "expected"),
    [
        ("text", "plain text body", None, "plain text body"),
        ("url", "https://example.com", "https://example.com", "https://example.com"),
    ],
)
async def test_retrieve_text_and_url_sends_saved_text(
    content_kind: str,
    plain_text: str,
    url: str | None,
    expected: str,
) -> None:
    item_id = uuid4()
    item = {
        "id": item_id,
        "owner_telegram_user_id": OWNER_A,
        "content_kind": content_kind,
        "caption": None,
        "plain_text": plain_text,
        "url": url,
    }
    telegram = FakeTelegram()
    service, work, _ = make_service(item, [], telegram)

    result = await service.retrieve(OWNER_A, item_id=item_id, chat_id=CHAT_ID)

    assert result.success is True
    assert telegram.text_calls == [(CHAT_ID, expected)]
    assert work.touch_calls == [(OWNER_A, item_id)]


@pytest.mark.asyncio
async def test_other_owner_cannot_retrieve_item_by_known_uuid() -> None:
    item_id = uuid4()
    item = {
        "id": item_id,
        "owner_telegram_user_id": OWNER_A,
        "content_kind": "text",
        "caption": None,
        "plain_text": "private text",
        "url": None,
    }
    telegram = FakeTelegram()
    service, work, database = make_service(item, [], telegram)

    result = await service.retrieve(OWNER_B, item_id=item_id, chat_id=CHAT_ID)

    assert result.success is False
    assert result.error_code == "not_found"
    assert result.user_message == messages.ITEM_NOT_FOUND
    assert telegram.text_calls == []
    assert work.touch_calls == []
    assert database.transaction_owners == [OWNER_B]


@pytest.mark.asyncio
async def test_telegram_resend_failure_returns_safe_message_and_does_not_touch_recent() -> None:
    item_id = uuid4()
    item = {
        "id": item_id,
        "owner_telegram_user_id": OWNER_A,
        "content_kind": "document",
        "caption": "caption",
        "plain_text": None,
        "url": None,
    }
    asset = {"asset_kind": "document", "telegram_file_id": "file-id"}
    telegram = FakeTelegram(fail=True)
    service, work, _ = make_service(item, [asset], telegram)

    result = await service.retrieve(OWNER_A, item_id=item_id, chat_id=CHAT_ID)

    assert result.success is False
    assert result.error_code == "telegram_delivery"
    assert result.user_message == messages.ITEM_RETRIEVE_FAILED
    assert work.touch_calls == []


@pytest.mark.asyncio
async def test_telegram_adapter_resends_by_file_id_and_preserves_caption() -> None:
    class FakeBot:
        def __init__(self) -> None:
            self.calls: list[tuple[str, dict[str, object]]] = []

        async def send_document(self, **kwargs: object) -> None:
            self.calls.append(("document", kwargs))

        async def send_message(self, **kwargs: object) -> None:
            self.calls.append(("message", kwargs))

    bot = FakeBot()
    adapter = TelegramAdapter(bot)  # type: ignore[arg-type]
    await adapter.send_asset(
        CHAT_ID,
        {
            "asset_kind": "document",
            "telegram_file_id": "stored-file-id",
            "file_name": "original.pdf",
        },
        caption="original caption",
    )
    await adapter.send_text(CHAT_ID, "https://example.com")

    assert bot.calls == [
        (
            "document",
            {
                "chat_id": CHAT_ID,
                "document": "stored-file-id",
                "caption": "original caption",
            },
        ),
        ("message", {"chat_id": CHAT_ID, "text": "https://example.com"}),
    ]
