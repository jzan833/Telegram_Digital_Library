"""Owner-scoped item lifecycle operations."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING
from uuid import UUID

from telegram_library.application.policies import (
    DatabaseApplicationError,
    RecordNotFoundError,
    require_owner_telegram_user_id,
    require_uuid,
)
from telegram_library.application.services.library import CONTENT_TYPE_VIEWS, canonical_content_kind
from telegram_library.localization.my import messages

if TYPE_CHECKING:
    from telegram_library.infrastructure.database.connection import Database


@dataclass(frozen=True, slots=True)
class ItemDeleteResult:
    """Safe result returned after an owner-scoped item deletion attempt."""

    success: bool
    error_code: str | None = None
    user_message: str = messages.ITEM_DELETE_FAILED


class ItemService:
    """Delete library items without exposing database or ownership details."""

    def __init__(self, database: Database) -> None:
        self.database = database

    async def delete(
        self,
        owner_telegram_user_id: int,
        item_id: UUID | str,
    ) -> ItemDeleteResult:
        """Delete one owner-owned item; related metadata cascades in PostgreSQL."""
        try:
            owner_id = require_owner_telegram_user_id(owner_telegram_user_id)
            async with self.database.transaction(owner_id) as work:
                deleted = await work.items.delete(owner_id, item_id)
            if not deleted:
                return ItemDeleteResult(False, "not_found", messages.ITEM_NOT_FOUND)
            return ItemDeleteResult(True, user_message=messages.ITEM_DELETED)
        except DatabaseApplicationError:
            return ItemDeleteResult(False, "database", messages.ITEM_DELETE_FAILED)
        except (TypeError, ValueError):
            return ItemDeleteResult(False, "invalid_item", messages.ITEM_NOT_FOUND)

    async def delete_folder_items(
        self,
        owner_telegram_user_id: int,
        category_id: UUID | str,
    ) -> ItemDeleteResult:
        """Delete every item currently inside one owner folder."""
        try:
            owner_id = require_owner_telegram_user_id(owner_telegram_user_id)
            parsed_category_id = require_uuid(category_id, "category ID")
            async with self.database.transaction(owner_id) as work:
                if await work.categories.get_by_id(owner_id, parsed_category_id) is None:
                    raise RecordNotFoundError("The requested category was not found.")
                count = await work.items.delete_by_category(owner_id, parsed_category_id)
            return ItemDeleteResult(
                True,
                user_message=messages.ITEMS_DELETED.format(count=count),
            )
        except RecordNotFoundError:
            return ItemDeleteResult(False, "not_found", messages.CATEGORY_NOT_FOUND)
        except DatabaseApplicationError:
            return ItemDeleteResult(False, "database", messages.ITEMS_DELETE_FAILED)
        except (TypeError, ValueError):
            return ItemDeleteResult(False, "invalid_category", messages.CATEGORY_NOT_FOUND)

    async def delete_content_kind(
        self,
        owner_telegram_user_id: int,
        content_kind: str,
    ) -> ItemDeleteResult:
        """Delete every item in one automatic content-type view."""
        try:
            owner_id = require_owner_telegram_user_id(owner_telegram_user_id)
            content_kind = canonical_content_kind(content_kind)
            if content_kind not in dict(CONTENT_TYPE_VIEWS):
                return ItemDeleteResult(False, "invalid_type", messages.TYPE_INVALID)
            async with self.database.transaction(owner_id) as work:
                count = await work.items.delete_by_content_kind(owner_id, content_kind)
            return ItemDeleteResult(
                True,
                user_message=messages.ITEMS_DELETED.format(count=count),
            )
        except DatabaseApplicationError:
            return ItemDeleteResult(False, "database", messages.ITEMS_DELETE_FAILED)
        except (TypeError, ValueError):
            return ItemDeleteResult(False, "invalid_type", messages.TYPE_INVALID)


__all__ = ["ItemDeleteResult", "ItemService"]
