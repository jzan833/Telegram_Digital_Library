"""Owner-scoped repository for library items."""

from __future__ import annotations

import builtins
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import and_, desc, func, insert, not_, or_, select, update
from sqlalchemy import delete as sql_delete
from sqlalchemy.dialects.postgresql import insert as pg_insert

from telegram_library.application.policies import (
    RecordNotFoundError,
    require_pagination,
    require_uuid,
)
from telegram_library.infrastructure.database.repositories.base import Repository
from telegram_library.infrastructure.database.tables import (
    item_categories,
    library_items,
    telegram_assets,
)


class LibraryItemRepository(Repository):
    """Read and write items only through an authenticated owner ID."""

    async def get_by_id(
        self,
        owner_telegram_user_id: int,
        item_id: UUID | str,
    ) -> dict[str, Any] | None:
        owner_id = self._require_owner(owner_telegram_user_id)
        parsed_item_id = require_uuid(item_id, "item ID")
        result = await self._execute(
            select(library_items).where(
                library_items.c.owner_telegram_user_id == owner_id,
                library_items.c.id == parsed_item_id,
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
            select(library_items)
            .where(library_items.c.owner_telegram_user_id == owner_id)
            .order_by(desc(library_items.c.created_at), desc(library_items.c.id))
            .limit(limit)
            .offset(offset)
        )
        return self._mappings(result)

    async def list_recent(
        self,
        owner_telegram_user_id: int,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> builtins.list[dict[str, Any]]:
        """List accessed items newest-first for one authenticated owner."""
        owner_id = self._require_owner(owner_telegram_user_id)
        limit, offset = require_pagination(limit, offset)
        result = await self._execute(
            select(library_items)
            .where(
                library_items.c.owner_telegram_user_id == owner_id,
                library_items.c.last_accessed_at.is_not(None),
            )
            .order_by(
                desc(library_items.c.last_accessed_at),
                desc(library_items.c.created_at),
                desc(library_items.c.id),
            )
            .limit(limit)
            .offset(offset)
        )
        return self._mappings(result)

    async def list_by_content_kind(
        self,
        owner_telegram_user_id: int,
        content_kind: str,
        *,
        limit: int = 10,
        offset: int = 0,
    ) -> builtins.list[dict[str, Any]]:
        """Return one owner's items for an automatic content-type folder."""
        owner_id = self._require_owner(owner_telegram_user_id)
        if not content_kind.strip():
            raise ValueError("content kind must not be empty")
        limit, offset = require_pagination(limit, offset)
        filename = (
            select(func.coalesce(func.string_agg(telegram_assets.c.file_name, " "), ""))
            .where(
                telegram_assets.c.owner_telegram_user_id == owner_id,
                telegram_assets.c.item_id == library_items.c.id,
                telegram_assets.c.file_name.is_not(None),
            )
            .scalar_subquery()
        )
        statement = (
            select(library_items, filename.label("filename"))
            .where(
                library_items.c.owner_telegram_user_id == owner_id,
                _content_kind_filter(content_kind),
            )
            .order_by(desc(library_items.c.created_at), desc(library_items.c.id))
            .limit(limit)
            .offset(offset)
        )
        if content_kind in {"pdf", "file"}:
            statement = statement.select_from(
                library_items.outerjoin(
                    telegram_assets,
                    (
                        telegram_assets.c.owner_telegram_user_id
                        == library_items.c.owner_telegram_user_id
                    )
                    & (telegram_assets.c.item_id == library_items.c.id),
                )
            ).distinct(library_items.c.id)
        result = await self._execute(statement)
        return self._mappings(result)

    async def get_by_media_group(
        self,
        owner_telegram_user_id: int,
        *,
        chat_id: int,
        media_group_id: str,
    ) -> dict[str, Any] | None:
        """Find one owner-scoped collection created from a Telegram album."""
        owner_id = self._require_owner(owner_telegram_user_id)
        if chat_id == 0 or not media_group_id.strip():
            raise ValueError("media group identity must not be empty")
        result = await self._execute(
            select(library_items).where(
                library_items.c.owner_telegram_user_id == owner_id,
                library_items.c.telegram_media_group_chat_id == chat_id,
                library_items.c.telegram_media_group_id == media_group_id,
            )
        )
        return self._mapping(result.mappings().first())

    async def get_or_create_media_group(
        self,
        owner_telegram_user_id: int,
        *,
        chat_id: int,
        media_group_id: str,
        caption: str | None = None,
        plain_text: str | None = None,
        url: str | None = None,
    ) -> tuple[dict[str, Any], bool]:
        """Atomically return one collection row for a Telegram media group."""
        self._require_transaction()
        owner_id = self._require_owner(owner_telegram_user_id)
        if chat_id == 0 or not media_group_id.strip():
            raise ValueError("media group identity must not be empty")
        result = await self._execute(
            pg_insert(library_items)
            .values(
                owner_telegram_user_id=owner_id,
                content_kind="collection",
                caption=caption,
                plain_text=plain_text,
                url=url,
                telegram_media_group_id=media_group_id,
                telegram_media_group_chat_id=chat_id,
            )
            .on_conflict_do_nothing()
            .returning(*library_items.c)
        )
        created = result.mappings().first()
        if created is not None:
            return dict(created), True

        existing = await self.get_by_media_group(
            owner_id,
            chat_id=chat_id,
            media_group_id=media_group_id,
        )
        if existing is None:
            raise RuntimeError("The media collection could not be created or found.")
        return existing, False

    async def create(
        self,
        owner_telegram_user_id: int,
        *,
        content_kind: str,
        caption: str | None = None,
        plain_text: str | None = None,
        url: str | None = None,
        telegram_media_group_id: str | None = None,
        telegram_media_group_chat_id: int | None = None,
    ) -> dict[str, Any]:
        self._require_transaction()
        owner_id = self._require_owner(owner_telegram_user_id)
        if not content_kind.strip():
            raise ValueError("content kind must not be empty")
        result = await self._execute(
            insert(library_items)
            .values(
                owner_telegram_user_id=owner_id,
                content_kind=content_kind,
                caption=caption,
                plain_text=plain_text,
                url=url,
                telegram_media_group_id=telegram_media_group_id,
                telegram_media_group_chat_id=telegram_media_group_chat_id,
            )
            .returning(*library_items.c)
        )
        return dict(result.mappings().one())

    async def append_collection_metadata(
        self,
        owner_telegram_user_id: int,
        item_id: UUID | str,
        *,
        caption: str | None = None,
        plain_text: str | None = None,
        url: str | None = None,
    ) -> dict[str, Any]:
        """Append newly received group metadata without storing file bytes."""
        self._require_transaction()
        owner_id = self._require_owner(owner_telegram_user_id)
        parsed_item_id = require_uuid(item_id, "item ID")
        current = await self.get_by_id(owner_id, parsed_item_id)
        if current is None:
            raise RecordNotFoundError("The requested item was not found.")

        def join_values(existing: object, new_value: str | None) -> str | None:
            values = [str(value).strip() for value in str(existing).split("\n") if value.strip()]
            if new_value and new_value.strip() and new_value.strip() not in values:
                values.append(new_value.strip())
            return "\n".join(values) or None

        result = await self._execute(
            update(library_items)
            .where(
                library_items.c.owner_telegram_user_id == owner_id,
                library_items.c.id == parsed_item_id,
            )
            .values(
                # Collection captions are refreshed from the complete asset
                # list after each append, so do not grow duplicate labels.
                caption=caption.strip() if caption and caption.strip() else current.get("caption"),
                plain_text=join_values(current.get("plain_text"), plain_text),
                url=join_values(current.get("url"), url),
                updated_at=datetime.now(UTC),
            )
            .returning(*library_items.c)
        )
        return dict(result.mappings().one())

    async def touch_last_accessed(
        self,
        owner_telegram_user_id: int,
        item_id: UUID | str,
        *,
        accessed_at: datetime | None = None,
    ) -> dict[str, Any]:
        self._require_transaction()
        owner_id = self._require_owner(owner_telegram_user_id)
        parsed_item_id = require_uuid(item_id, "item ID")
        accessed_at = accessed_at or datetime.now(UTC)
        result = await self._execute(
            update(library_items)
            .where(
                library_items.c.owner_telegram_user_id == owner_id,
                library_items.c.id == parsed_item_id,
            )
            .values(last_accessed_at=accessed_at, updated_at=accessed_at)
            .returning(*library_items.c)
        )
        row = result.mappings().first()
        if row is None:
            raise RecordNotFoundError("The requested item was not found.")
        return dict(row)

    async def delete(
        self,
        owner_telegram_user_id: int,
        item_id: UUID | str,
    ) -> bool:
        """Delete one owner-owned item and its cascading metadata."""
        self._require_transaction()
        owner_id = self._require_owner(owner_telegram_user_id)
        result = await self._execute(
            sql_delete(library_items).where(
                library_items.c.owner_telegram_user_id == owner_id,
                library_items.c.id == require_uuid(item_id, "item ID"),
            )
        )
        return result.rowcount == 1

    async def delete_by_category(
        self,
        owner_telegram_user_id: int,
        category_id: UUID | str,
    ) -> int:
        """Delete all owner items linked to one owner-scoped folder."""
        self._require_transaction()
        owner_id = self._require_owner(owner_telegram_user_id)
        parsed_category_id = require_uuid(category_id, "category ID")
        item_ids = select(item_categories.c.item_id).where(
            item_categories.c.owner_telegram_user_id == owner_id,
            item_categories.c.category_id == parsed_category_id,
        )
        result = await self._execute(
            sql_delete(library_items).where(
                library_items.c.owner_telegram_user_id == owner_id,
                library_items.c.id.in_(item_ids),
            )
        )
        return int(result.rowcount or 0)

    async def delete_by_content_kind(
        self,
        owner_telegram_user_id: int,
        content_kind: str,
    ) -> int:
        """Delete all owner items in one automatic content-type view."""
        self._require_transaction()
        owner_id = self._require_owner(owner_telegram_user_id)
        if not content_kind.strip():
            raise ValueError("content kind must not be empty")
        content_filter = _content_kind_delete_filter(content_kind, owner_id)
        result = await self._execute(
            sql_delete(library_items).where(
                library_items.c.owner_telegram_user_id == owner_id,
                content_filter,
            )
        )
        return int(result.rowcount or 0)


def _content_kind_filter(content_kind: str):
    """Keep legacy Telegram documents separated using stored file metadata."""
    if content_kind not in {"pdf", "file"}:
        return library_items.c.content_kind == content_kind

    legacy_pdf = or_(
        func.lower(func.coalesce(telegram_assets.c.mime_type, "")) == "application/pdf",
        func.lower(func.coalesce(telegram_assets.c.file_name, "")).like("%.pdf"),
    )
    legacy_document = and_(library_items.c.content_kind == "document", legacy_pdf)
    if content_kind == "pdf":
        return or_(library_items.c.content_kind == "pdf", legacy_document)
    return or_(
        library_items.c.content_kind == "file",
        and_(library_items.c.content_kind == "document", not_(legacy_pdf)),
    )


def _content_kind_delete_filter(content_kind: str, owner_id: int):
    """Build a DELETE-safe filter for current and legacy type folders."""
    if content_kind not in {"pdf", "file"}:
        return library_items.c.content_kind == content_kind

    legacy_pdf = or_(
        func.lower(func.coalesce(telegram_assets.c.mime_type, "")) == "application/pdf",
        func.lower(func.coalesce(telegram_assets.c.file_name, "")).like("%.pdf"),
    )
    legacy_asset_ids = select(telegram_assets.c.item_id).where(
        telegram_assets.c.owner_telegram_user_id == owner_id,
        legacy_pdf if content_kind == "pdf" else not_(legacy_pdf),
    )
    legacy_document = and_(
        library_items.c.content_kind == "document",
        library_items.c.id.in_(legacy_asset_ids),
    )
    return (
        or_(library_items.c.content_kind == content_kind, legacy_document)
        if content_kind == "pdf"
        else or_(library_items.c.content_kind == "file", legacy_document)
    )
