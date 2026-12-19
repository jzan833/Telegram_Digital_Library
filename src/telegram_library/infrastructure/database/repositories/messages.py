"""Owner-scoped Telegram message reference repository."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from telegram_library.application.policies import require_uuid
from telegram_library.infrastructure.database.repositories.base import Repository
from telegram_library.infrastructure.database.tables import telegram_message_refs


class MessageReferenceRepository(Repository):
    """Store Telegram chat/message references associated with an item."""

    async def create(
        self,
        owner_telegram_user_id: int,
        *,
        item_id: UUID | str,
        telegram_chat_id: int,
        telegram_message_id: int,
        message_date: datetime | None = None,
    ) -> dict[str, Any]:
        self._require_transaction()
        owner_id = self._require_owner(owner_telegram_user_id)
        parsed_item_id = require_uuid(item_id, "item ID")
        result = await self._execute(
            pg_insert(telegram_message_refs)
            .values(
                owner_telegram_user_id=owner_id,
                item_id=parsed_item_id,
                telegram_chat_id=telegram_chat_id,
                telegram_message_id=telegram_message_id,
                message_date=message_date,
            )
            .on_conflict_do_nothing(
                index_elements=[
                    telegram_message_refs.c.owner_telegram_user_id,
                    telegram_message_refs.c.telegram_chat_id,
                    telegram_message_refs.c.telegram_message_id,
                ]
            )
            .returning(*telegram_message_refs.c)
        )
        created = result.mappings().first()
        if created is not None:
            return dict(created)
        existing = await self._execute(
            select(telegram_message_refs).where(
                telegram_message_refs.c.owner_telegram_user_id == owner_id,
                telegram_message_refs.c.telegram_chat_id == telegram_chat_id,
                telegram_message_refs.c.telegram_message_id == telegram_message_id,
            )
        )
        row = existing.mappings().first()
        if row is None:
            raise RuntimeError("The Telegram message reference could not be created or found.")
        return dict(row)

    async def list_for_item(
        self,
        owner_telegram_user_id: int,
        item_id: UUID | str,
    ) -> list[dict[str, Any]]:
        owner_id = self._require_owner(owner_telegram_user_id)
        parsed_item_id = require_uuid(item_id, "item ID")
        result = await self._execute(
            select(telegram_message_refs)
            .where(
                telegram_message_refs.c.owner_telegram_user_id == owner_id,
                telegram_message_refs.c.item_id == parsed_item_id,
            )
            .order_by(telegram_message_refs.c.created_at, telegram_message_refs.c.id)
        )
        return self._mappings(result)
