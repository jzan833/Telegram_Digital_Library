"""Owner-scoped PostgreSQL full-text search projection repository."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import desc, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from telegram_library.application.policies import (
    require_pagination,
    require_search_query,
    require_uuid,
)
from telegram_library.infrastructure.database.repositories.base import Repository
from telegram_library.infrastructure.database.tables import (
    categories,
    item_categories,
    item_notes,
    item_search,
    item_tags,
    library_items,
    tags,
    telegram_assets,
)


def _escape_like_pattern(value: str) -> str:
    """Escape SQL LIKE wildcards so a one-character search stays literal."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class SearchRepository(Repository):
    """Maintain and query the approved metadata-only search projection."""

    async def upsert(
        self,
        owner_telegram_user_id: int,
        *,
        item_id: UUID | str,
        filename: str = "",
        caption: str = "",
        url: str = "",
        plain_text: str = "",
        notes: str = "",
        category_names: str = "",
        tag_names: str = "",
    ) -> dict[str, Any]:
        self._require_transaction()
        owner_id = self._require_owner(owner_telegram_user_id)
        parsed_item_id = require_uuid(item_id, "item ID")
        values = {
            "owner_telegram_user_id": owner_id,
            "item_id": parsed_item_id,
            "filename": filename,
            "caption": caption,
            "url": url,
            "plain_text": plain_text,
            "notes": notes,
            "category_names": category_names,
            "tag_names": tag_names,
        }
        statement = (
            pg_insert(item_search)
            .values(values)
            .on_conflict_do_update(
                index_elements=[item_search.c.owner_telegram_user_id, item_search.c.item_id],
                set_={
                    key: values[key]
                    for key in (
                        "filename",
                        "caption",
                        "url",
                        "plain_text",
                        "notes",
                        "category_names",
                        "tag_names",
                    )
                },
            )
            .returning(
                item_search.c.owner_telegram_user_id,
                item_search.c.item_id,
                item_search.c.filename,
                item_search.c.caption,
                item_search.c.url,
                item_search.c.plain_text,
                item_search.c.notes,
                item_search.c.category_names,
                item_search.c.tag_names,
                item_search.c.updated_at,
            )
        )
        result = await self._execute(statement)
        return dict(result.mappings().one())

    async def search(
        self,
        owner_telegram_user_id: int,
        query: str,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        owner_id = self._require_owner(owner_telegram_user_id)
        query = require_search_query(query)
        limit, offset = require_pagination(limit, offset)
        ts_query = func.plainto_tsquery("simple", query)
        rank = func.ts_rank_cd(item_search.c.search_vector, ts_query).label("rank")
        like_pattern = f"%{_escape_like_pattern(query)}%"
        searchable_columns = (
            item_search.c.filename,
            item_search.c.caption,
            item_search.c.url,
            item_search.c.plain_text,
            item_search.c.notes,
            item_search.c.category_names,
            item_search.c.tag_names,
            library_items.c.content_kind,
        )
        result = await self._execute(
            select(item_search, library_items.c.content_kind, library_items.c.created_at, rank)
            .join(
                library_items,
                (item_search.c.owner_telegram_user_id == library_items.c.owner_telegram_user_id)
                & (item_search.c.item_id == library_items.c.id),
            )
            .where(
                item_search.c.owner_telegram_user_id == owner_id,
                or_(*(column.ilike(like_pattern, escape="\\") for column in searchable_columns)),
            )
            .order_by(desc(rank), desc(library_items.c.created_at), desc(item_search.c.item_id))
            .limit(limit)
            .offset(offset)
        )
        return self._mappings(result)

    async def refresh_for_item(
        self,
        owner_telegram_user_id: int,
        item_id: UUID | str,
    ) -> dict[str, Any] | None:
        """Rebuild one projection row after organization metadata changes."""
        self._require_transaction()
        owner_id = self._require_owner(owner_telegram_user_id)
        parsed_item_id = require_uuid(item_id, "item ID")

        filename = (
            select(func.coalesce(func.string_agg(telegram_assets.c.file_name, " "), ""))
            .where(
                telegram_assets.c.owner_telegram_user_id == owner_id,
                telegram_assets.c.item_id == parsed_item_id,
                telegram_assets.c.file_name.is_not(None),
            )
            .scalar_subquery()
        )
        notes = (
            select(func.coalesce(func.string_agg(item_notes.c.body, " "), ""))
            .where(
                item_notes.c.owner_telegram_user_id == owner_id,
                item_notes.c.item_id == parsed_item_id,
            )
            .scalar_subquery()
        )
        category_names = (
            select(func.coalesce(func.string_agg(categories.c.name, " "), ""))
            .select_from(
                item_categories.join(
                    categories,
                    item_categories.c.category_id == categories.c.id,
                )
            )
            .where(
                item_categories.c.owner_telegram_user_id == owner_id,
                item_categories.c.item_id == parsed_item_id,
                categories.c.owner_telegram_user_id == owner_id,
            )
            .scalar_subquery()
        )
        tag_names = (
            select(func.coalesce(func.string_agg(tags.c.name, " "), ""))
            .select_from(item_tags.join(tags, item_tags.c.tag_id == tags.c.id))
            .where(
                item_tags.c.owner_telegram_user_id == owner_id,
                item_tags.c.item_id == parsed_item_id,
                tags.c.owner_telegram_user_id == owner_id,
            )
            .scalar_subquery()
        )
        result = await self._execute(
            select(
                library_items,
                filename.label("filename"),
                notes.label("notes"),
                category_names.label("category_names"),
                tag_names.label("tag_names"),
            ).where(
                library_items.c.owner_telegram_user_id == owner_id,
                library_items.c.id == parsed_item_id,
            )
        )
        item = result.mappings().first()
        if item is None:
            return None

        return await self.upsert(
            owner_id,
            item_id=parsed_item_id,
            filename=item.get("filename") or "",
            caption=item.get("caption") or "",
            url=item.get("url") or "",
            plain_text=item.get("plain_text") or "",
            notes=item.get("notes") or "",
            category_names=item.get("category_names") or "",
            tag_names=item.get("tag_names") or "",
        )
