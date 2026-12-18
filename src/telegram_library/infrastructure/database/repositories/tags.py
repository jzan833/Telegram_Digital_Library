"""Owner-scoped tag repository."""

from __future__ import annotations

import builtins
from typing import Any
from uuid import UUID

from sqlalchemy import asc, delete, desc, insert, select, update

from telegram_library.application.policies import (
    RecordNotFoundError,
    require_pagination,
    require_uuid,
)
from telegram_library.infrastructure.database.repositories.base import Repository
from telegram_library.infrastructure.database.tables import (
    item_tags,
    library_items,
    tags,
    telegram_assets,
)


def normalize_tag_name(name: str) -> str:
    """Normalize tags for uniqueness within one owner library."""
    if not isinstance(name, str):
        raise ValueError("tag name must be text")
    normalized = " ".join(name.split()).casefold()
    if not normalized:
        raise ValueError("tag name must not be empty")
    return normalized


def clean_tag_name(name: str) -> str:
    """Keep a readable display name using the same whitespace rule as normalization."""
    normalize_tag_name(name)
    return " ".join(name.split())


class TagRepository(Repository):
    """Manage owner-scoped tag definitions."""

    async def get_by_id(
        self,
        owner_telegram_user_id: int,
        tag_id: UUID | str,
    ) -> dict[str, Any] | None:
        owner_id = self._require_owner(owner_telegram_user_id)
        parsed_tag_id = require_uuid(tag_id, "tag ID")
        result = await self._execute(
            select(tags).where(
                tags.c.owner_telegram_user_id == owner_id,
                tags.c.id == parsed_tag_id,
            )
        )
        return self._mapping(result.mappings().first())

    async def get_by_name(self, owner_telegram_user_id: int, *, name: str) -> dict[str, Any] | None:
        """Load one owner-scoped tag by its normalized display name."""
        owner_id = self._require_owner(owner_telegram_user_id)
        result = await self._execute(
            select(tags).where(
                tags.c.owner_telegram_user_id == owner_id,
                tags.c.name_normalized == normalize_tag_name(name),
            )
        )
        return self._mapping(result.mappings().first())

    async def list(
        self,
        owner_telegram_user_id: int,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> builtins.list[dict[str, Any]]:
        owner_id = self._require_owner(owner_telegram_user_id)
        limit, offset = require_pagination(limit, offset)
        result = await self._execute(
            select(tags)
            .where(tags.c.owner_telegram_user_id == owner_id)
            .order_by(asc(tags.c.name_normalized), asc(tags.c.id))
            .limit(limit)
            .offset(offset)
        )
        return self._mappings(result)

    async def create(self, owner_telegram_user_id: int, *, name: str) -> dict[str, Any]:
        self._require_transaction()
        owner_id = self._require_owner(owner_telegram_user_id)
        result = await self._execute(
            insert(tags)
            .values(
                owner_telegram_user_id=owner_id,
                name=clean_tag_name(name),
                name_normalized=normalize_tag_name(name),
            )
            .returning(*tags.c)
        )
        return dict(result.mappings().one())

    async def rename(
        self,
        owner_telegram_user_id: int,
        tag_id: UUID | str,
        *,
        name: str,
    ) -> dict[str, Any]:
        self._require_transaction()
        owner_id = self._require_owner(owner_telegram_user_id)
        parsed_tag_id = require_uuid(tag_id, "tag ID")
        result = await self._execute(
            update(tags)
            .where(tags.c.owner_telegram_user_id == owner_id, tags.c.id == parsed_tag_id)
            .values(name=clean_tag_name(name), name_normalized=normalize_tag_name(name))
            .returning(*tags.c)
        )
        row = result.mappings().first()
        if row is None:
            raise RecordNotFoundError("The requested tag was not found.")
        return dict(row)

    async def list_for_item(
        self,
        owner_telegram_user_id: int,
        item_id: UUID | str,
        *,
        limit: int = 100,
        offset: int = 0,
    ) -> builtins.list[dict[str, Any]]:
        """List only the tags assigned to one owner-owned item."""
        owner_id = self._require_owner(owner_telegram_user_id)
        limit, offset = require_pagination(limit, offset)
        result = await self._execute(
            select(tags)
            .join(
                item_tags,
                (item_tags.c.owner_telegram_user_id == tags.c.owner_telegram_user_id)
                & (item_tags.c.tag_id == tags.c.id),
            )
            .where(
                tags.c.owner_telegram_user_id == owner_id,
                item_tags.c.owner_telegram_user_id == owner_id,
                item_tags.c.item_id == require_uuid(item_id, "item ID"),
            )
            .order_by(asc(tags.c.name_normalized), asc(tags.c.id))
            .limit(limit)
            .offset(offset)
        )
        return self._mappings(result)

    async def list_item_ids(
        self,
        owner_telegram_user_id: int,
        tag_id: UUID | str,
    ) -> builtins.list[UUID]:
        """Return owner-scoped item IDs before a tag is removed."""
        owner_id = self._require_owner(owner_telegram_user_id)
        result = await self._execute(
            select(item_tags.c.item_id).where(
                item_tags.c.owner_telegram_user_id == owner_id,
                item_tags.c.tag_id == require_uuid(tag_id, "tag ID"),
            )
        )
        return [row[0] for row in result.all()]

    async def list_items(
        self,
        owner_telegram_user_id: int,
        tag_id: UUID | str,
        *,
        limit: int = 10,
        offset: int = 0,
    ) -> builtins.list[dict[str, Any]]:
        """List readable item metadata assigned to one owner-scoped tag."""
        owner_id = self._require_owner(owner_telegram_user_id)
        limit, offset = require_pagination(limit, offset)
        parsed_tag_id = require_uuid(tag_id, "tag ID")
        result = await self._execute(
            select(library_items, telegram_assets.c.file_name.label("filename"))
            .select_from(
                library_items.join(
                    item_tags,
                    (item_tags.c.owner_telegram_user_id == library_items.c.owner_telegram_user_id)
                    & (item_tags.c.item_id == library_items.c.id),
                ).outerjoin(
                    telegram_assets,
                    (
                        telegram_assets.c.owner_telegram_user_id
                        == library_items.c.owner_telegram_user_id
                    )
                    & (telegram_assets.c.item_id == library_items.c.id),
                )
            )
            .where(
                library_items.c.owner_telegram_user_id == owner_id,
                item_tags.c.owner_telegram_user_id == owner_id,
                item_tags.c.tag_id == parsed_tag_id,
            )
            .order_by(desc(library_items.c.created_at), desc(library_items.c.id))
            .limit(limit)
            .offset(offset)
        )
        return self._mappings(result)

    async def delete(self, owner_telegram_user_id: int, tag_id: UUID | str) -> bool:
        """Delete one owner-owned tag; its links are removed by the FK cascade."""
        self._require_transaction()
        owner_id = self._require_owner(owner_telegram_user_id)
        result = await self._execute(
            delete(tags).where(
                tags.c.owner_telegram_user_id == owner_id,
                tags.c.id == require_uuid(tag_id, "tag ID"),
            )
        )
        return result.rowcount == 1
