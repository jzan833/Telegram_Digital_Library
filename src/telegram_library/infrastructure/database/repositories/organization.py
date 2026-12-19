"""Owner-scoped item/category and item/tag relationship repository."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import delete, desc, func, literal, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from telegram_library.application.policies import require_uuid
from telegram_library.infrastructure.database.repositories.base import Repository
from telegram_library.infrastructure.database.tables import (
    item_categories,
    item_tags,
    library_items,
    telegram_assets,
)


class OrganizationRepository(Repository):
    """Change organization links without allowing cross-owner references."""

    async def list_item_ids_for_category(
        self,
        owner_telegram_user_id: int,
        category_id: UUID | str,
    ) -> list[UUID]:
        """List items directly assigned to one owner-scoped category."""
        owner_id = self._require_owner(owner_telegram_user_id)
        result = await self._execute(
            select(item_categories.c.item_id).where(
                item_categories.c.owner_telegram_user_id == owner_id,
                item_categories.c.category_id == require_uuid(category_id, "category ID"),
            )
        )
        return [row[0] for row in result.all()]

    async def list_items_for_category(
        self,
        owner_telegram_user_id: int,
        category_id: UUID | str,
        *,
        limit: int = 10,
        offset: int = 0,
    ) -> list[dict[str, object]]:
        """Return readable item metadata for one owner's category folder."""
        owner_id = self._require_owner(owner_telegram_user_id)
        parsed_category_id = require_uuid(category_id, "category ID")
        filename = (
            select(func.coalesce(func.string_agg(telegram_assets.c.file_name, " "), ""))
            .where(
                telegram_assets.c.owner_telegram_user_id == owner_id,
                telegram_assets.c.item_id == library_items.c.id,
                telegram_assets.c.file_name.is_not(None),
            )
            .scalar_subquery()
        )
        result = await self._execute(
            select(library_items, filename.label("filename"))
            .select_from(
                library_items.join(
                    item_categories,
                    (
                        item_categories.c.owner_telegram_user_id
                        == library_items.c.owner_telegram_user_id
                    )
                    & (item_categories.c.item_id == library_items.c.id),
                )
            )
            .where(
                library_items.c.owner_telegram_user_id == owner_id,
                item_categories.c.owner_telegram_user_id == owner_id,
                item_categories.c.category_id == parsed_category_id,
            )
            .order_by(desc(library_items.c.created_at), desc(library_items.c.id))
            .limit(limit)
            .offset(offset)
        )
        return self._mappings(result)

    async def assign_category(
        self,
        owner_telegram_user_id: int,
        *,
        item_id: UUID | str,
        category_id: UUID | str,
    ) -> bool:
        self._require_transaction()
        owner_id = self._require_owner(owner_telegram_user_id)
        parsed_item_id = require_uuid(item_id, "item ID")
        parsed_category_id = require_uuid(category_id, "category ID")
        result = await self._execute(
            pg_insert(item_categories)
            .values(
                owner_telegram_user_id=owner_id,
                item_id=parsed_item_id,
                category_id=parsed_category_id,
            )
            .on_conflict_do_nothing()
        )
        return result.rowcount == 1

    async def move_item_to_category(
        self,
        owner_telegram_user_id: int,
        *,
        item_id: UUID | str,
        category_id: UUID | str,
    ) -> bool:
        """Replace an item's folder links with one selected owner folder."""
        self._require_transaction()
        owner_id = self._require_owner(owner_telegram_user_id)
        parsed_item_id = require_uuid(item_id, "item ID")
        parsed_category_id = require_uuid(category_id, "category ID")
        await self._execute(
            delete(item_categories).where(
                item_categories.c.owner_telegram_user_id == owner_id,
                item_categories.c.item_id == parsed_item_id,
            )
        )
        result = await self._execute(
            pg_insert(item_categories)
            .values(
                owner_telegram_user_id=owner_id,
                item_id=parsed_item_id,
                category_id=parsed_category_id,
            )
            .on_conflict_do_nothing()
        )
        return result.rowcount == 1

    async def remove_category(
        self,
        owner_telegram_user_id: int,
        *,
        item_id: UUID | str,
        category_id: UUID | str,
    ) -> bool:
        self._require_transaction()
        owner_id = self._require_owner(owner_telegram_user_id)
        result = await self._execute(
            delete(item_categories).where(
                item_categories.c.owner_telegram_user_id == owner_id,
                item_categories.c.item_id == require_uuid(item_id, "item ID"),
                item_categories.c.category_id == require_uuid(category_id, "category ID"),
            )
        )
        return result.rowcount == 1

    async def reassign_category(
        self,
        owner_telegram_user_id: int,
        *,
        from_category_id: UUID | str,
        to_category_id: UUID | str,
    ) -> int:
        """Move item links to another owner-scoped category without duplicates."""
        self._require_transaction()
        owner_id = self._require_owner(owner_telegram_user_id)
        parsed_from_id = require_uuid(from_category_id, "source category ID")
        parsed_to_id = require_uuid(to_category_id, "destination category ID")
        if parsed_from_id == parsed_to_id:
            return 0

        copy_links = (
            pg_insert(item_categories)
            .from_select(
                [
                    item_categories.c.owner_telegram_user_id,
                    item_categories.c.item_id,
                    item_categories.c.category_id,
                ],
                select(
                    literal(owner_id),
                    item_categories.c.item_id,
                    literal(parsed_to_id),
                ).where(
                    item_categories.c.owner_telegram_user_id == owner_id,
                    item_categories.c.category_id == parsed_from_id,
                ),
            )
            .on_conflict_do_nothing(
                index_elements=[
                    item_categories.c.owner_telegram_user_id,
                    item_categories.c.item_id,
                    item_categories.c.category_id,
                ]
            )
        )
        await self._execute(copy_links)
        result = await self._execute(
            delete(item_categories).where(
                item_categories.c.owner_telegram_user_id == owner_id,
                item_categories.c.category_id == parsed_from_id,
            )
        )
        return result.rowcount

    async def assign_tag(
        self,
        owner_telegram_user_id: int,
        *,
        item_id: UUID | str,
        tag_id: UUID | str,
    ) -> bool:
        self._require_transaction()
        owner_id = self._require_owner(owner_telegram_user_id)
        result = await self._execute(
            pg_insert(item_tags)
            .values(
                owner_telegram_user_id=owner_id,
                item_id=require_uuid(item_id, "item ID"),
                tag_id=require_uuid(tag_id, "tag ID"),
            )
            .on_conflict_do_nothing()
        )
        return result.rowcount == 1

    async def remove_tag(
        self,
        owner_telegram_user_id: int,
        *,
        item_id: UUID | str,
        tag_id: UUID | str,
    ) -> bool:
        self._require_transaction()
        owner_id = self._require_owner(owner_telegram_user_id)
        result = await self._execute(
            delete(item_tags).where(
                item_tags.c.owner_telegram_user_id == owner_id,
                item_tags.c.item_id == require_uuid(item_id, "item ID"),
                item_tags.c.tag_id == require_uuid(tag_id, "tag ID"),
            )
        )
        return result.rowcount == 1
