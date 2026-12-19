"""Owner-scoped Telegram asset repository."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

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
            pg_insert(telegram_assets)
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
            # The no-target form remains compatible with databases before
            # migration 0006; that migration adds the collection dedupe guard.
            .on_conflict_do_nothing()
            .returning(*telegram_assets.c)
        )
        created = result.mappings().first()
        if created is not None:
            return dict(created)
        existing = await self._execute(
            select(telegram_assets).where(
                telegram_assets.c.owner_telegram_user_id == owner_id,
                telegram_assets.c.item_id == parsed_item_id,
                telegram_assets.c.telegram_file_id == telegram_file_id,
            )
        )
        row = existing.mappings().first()
        if row is None:
            raise RuntimeError("The Telegram asset could not be created or found.")
        return dict(row)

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
