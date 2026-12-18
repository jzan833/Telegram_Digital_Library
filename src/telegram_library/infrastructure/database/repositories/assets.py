"""Owner-scoped Telegram asset repository."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import insert, select

from telegram_library.application.policies import require_uuid
from telegram_library.infrastructure.database.repositories.base import Repository
from telegram_library.infrastructure.database.tables import telegram_assets


class AssetRepository(Repository):
    """Store Telegram file references and metadata without file bytes."""

    async def create(
        self,
        owner_telegram_user_id: int,
        *,
        item_id: UUID | str,
        asset_kind: str,
        telegram_file_id: str,
        telegram_file_unique_id: str | None = None,
        file_name: str | None = None,
        mime_type: str | None = None,
        file_size_bytes: int | None = None,
        width: int | None = None,
        height: int | None = None,
        duration_seconds: int | None = None,
    ) -> dict[str, Any]:
        self._require_transaction()
        owner_id = self._require_owner(owner_telegram_user_id)
        parsed_item_id = require_uuid(item_id, "item ID")
        if not asset_kind.strip() or not telegram_file_id.strip():
            raise ValueError("asset kind and Telegram file ID must not be empty")
        result = await self._execute(
            insert(telegram_assets)
            .values(
                owner_telegram_user_id=owner_id,
                item_id=parsed_item_id,
                asset_kind=asset_kind,
                telegram_file_id=telegram_file_id,
                telegram_file_unique_id=telegram_file_unique_id,
                file_name=file_name,
                mime_type=mime_type,
                file_size_bytes=file_size_bytes,
                width=width,
                height=height,
                duration_seconds=duration_seconds,
            )
            .returning(*telegram_assets.c)
        )
        return dict(result.mappings().one())

    async def list_for_item(
        self,
        owner_telegram_user_id: int,
        item_id: UUID | str,
    ) -> list[dict[str, Any]]:
        owner_id = self._require_owner(owner_telegram_user_id)
        parsed_item_id = require_uuid(item_id, "item ID")
        result = await self._execute(
            select(telegram_assets)
            .where(
                telegram_assets.c.owner_telegram_user_id == owner_id,
                telegram_assets.c.item_id == parsed_item_id,
            )
            .order_by(telegram_assets.c.created_at, telegram_assets.c.id)
        )
        return self._mappings(result)
