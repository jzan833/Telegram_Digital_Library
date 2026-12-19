"""Application service for owner-scoped item details and Telegram resends."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any
from uuid import UUID

from telegram_library.application.policies import (
    DatabaseApplicationError,
    require_owner_telegram_user_id,
)
from telegram_library.domain.errors import TelegramDeliveryError
from telegram_library.infrastructure.telegram.adapter import TelegramAdapter
from telegram_library.localization.my import messages

if TYPE_CHECKING:
    from telegram_library.infrastructure.database.connection import Database


@dataclass(frozen=True, slots=True)
class ItemDetails:
    """Owner-scoped item data needed for display and resend."""

    item: dict[str, Any]
    assets: list[dict[str, Any]]
    message_references: list[dict[str, Any]]


@dataclass(frozen=True, slots=True)
class RetrievalResult:
    """Safe result returned to Telegram handlers after retrieval."""

    success: bool
    details: ItemDetails | None = None
    error_code: str | None = None
    user_message: str = messages.ITEM_RETRIEVE_FAILED


class RetrievalService:
    """Load only the caller's records and resend them through Telegram."""

    def __init__(self, database: Database, telegram: TelegramAdapter) -> None:
        self.database = database
        self.telegram = telegram

    async def get_details(
        self,
        owner_telegram_user_id: int,
        item_id: UUID | str,
    ) -> ItemDetails | None:
        """Load an item, its Telegram assets, and message references by owner."""
        owner_id = require_owner_telegram_user_id(owner_telegram_user_id)
        async with self.database.transaction(owner_id) as work:
            item = await work.items.get_by_id(owner_id, item_id)
            if item is None:
                return None
            assets = await work.assets.list_for_item(owner_id, item["id"])
            references = await work.messages.list_for_item(owner_id, item["id"])
        return ItemDetails(item=item, assets=assets, message_references=references)

    async def retrieve(
        self,
        owner_telegram_user_id: int,
        *,
        item_id: UUID | str,
        chat_id: int,
    ) -> RetrievalResult:
        """Resend an item and update its recent-access timestamp on success."""
        try:
            owner_id = require_owner_telegram_user_id(owner_telegram_user_id)
            details = await self.get_details(owner_id, item_id)
            if details is None:
                return self._failure("not_found", messages.ITEM_NOT_FOUND)

            await self._send_details(details, chat_id)
            async with self.database.transaction(owner_id) as work:
                await work.items.touch_last_accessed(owner_id, details.item["id"])
            return RetrievalResult(
                success=True,
                details=details,
                user_message=messages.ITEM_RETRIEVED,
            )
        except TelegramDeliveryError:
            return self._failure("telegram_delivery", messages.ITEM_RETRIEVE_FAILED)
        except DatabaseApplicationError:
            return self._failure("database", messages.ITEM_RETRIEVE_FAILED)
        except (TypeError, ValueError):
            return self._failure("invalid_item", messages.ITEM_NOT_FOUND)

    async def _send_details(self, details: ItemDetails, chat_id: int) -> None:
        item = details.item
        caption = item.get("caption")
        if details.assets:
            collection_caption = (
                self._collection_caption(details.assets)
                if item.get("content_kind") == "collection"
                else caption
            )
            for index, asset in enumerate(details.assets):
                await self.telegram.send_asset(
                    chat_id,
                    asset,
                    caption=(
                        (collection_caption if index == 0 else None)
                        if item.get("content_kind") == "collection"
                        else caption
                    ),
                )
            if item.get("content_kind") != "collection":
                return

        content = item.get("plain_text")
        if item.get("content_kind") == "url":
            content = content or item.get("url")
        if content:
            await self.telegram.send_text(chat_id, content)
            return
        if item.get("content_kind") == "collection" and details.assets:
            return
        raise TelegramDeliveryError("The item has no resendable Telegram content.")

    @staticmethod
    def _collection_caption(assets: list[dict[str, Any]]) -> str:
        """Build a useful fallback label for collections saved before summaries."""
        labels = {
            "document": "📕 PDF/File",
            "file": "📎 File",
            "photo": "🖼️ Photo",
            "video": "🎬 Video",
            "audio": "🎧 Audio",
            "voice": "🎙️ Voice",
        }
        counts: dict[str, int] = {}
        for asset in assets:
            kind = str(asset.get("asset_kind", "file"))
            counts[kind] = counts.get(kind, 0) + 1
        summary = " · ".join(
            f"{labels.get(kind, kind)} × {count}" for kind, count in counts.items()
        )
        return f"📦 Collection — {summary}" if summary else "📦 Collection"

    @staticmethod
    def _failure(error_code: str, user_message: str) -> RetrievalResult:
        return RetrievalResult(success=False, error_code=error_code, user_message=user_message)
