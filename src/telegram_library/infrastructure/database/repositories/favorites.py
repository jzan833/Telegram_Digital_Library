"""Owner-scoped favorites repository."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import delete, desc, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from telegram_library.application.policies import (
    require_pagination,
    require_uuid,
)
from telegram_library.infrastructure.database.repositories.base import Repository
from telegram_library.infrastructure.database.tables import favorites, library_items


class FavoriteRepository(Repository):
    """Add, remove, and list favorites without crossing owner boundaries."""

    async def add(self, owner_telegram_user_id: int, *, item_id: UUID | str) -> bool:
        self._require_transaction()
        owner_id = self._require_owner(owner_telegram_user_id)
        result = await self._execute(
            pg_insert(favorites)
            .values(owner_telegram_user_id=owner_id, item_id=require_uuid(item_id, "item ID"))
            .on_conflict_do_nothing()
        )
        return result.rowcount == 1

    async def remove(self, owner_telegram_user_id: int, *, item_id: UUID | str) -> bool:
        self._require_transaction()
        owner_id = self._require_owner(owner_telegram_user_id)
        result = await self._execute(
            delete(favorites).where(
                favorites.c.owner_telegram_user_id == owner_id,
                favorites.c.item_id == require_uuid(item_id, "item ID"),
            )
        )
        return result.rowcount == 1

    async def list(
        self,
        owner_telegram_user_id: int,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        owner_id = self._require_owner(owner_telegram_user_id)
        limit, offset = require_pagination(limit, offset)
        result = await self._execute(
            select(favorites, library_items)
            .join(
                library_items,
                (favorites.c.owner_telegram_user_id == library_items.c.owner_telegram_user_id)
                & (favorites.c.item_id == library_items.c.id),
            )
            .where(favorites.c.owner_telegram_user_id == owner_id)
            .order_by(desc(favorites.c.created_at), desc(favorites.c.item_id))
            .limit(limit)
            .offset(offset)
        )
        return self._mappings(result)
