"""Owner-scoped nested category repository."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import asc, insert, select, update
from sqlalchemy import delete as sql_delete
from sqlalchemy.dialects.postgresql import insert as pg_insert

from telegram_library.application.policies import (
    ProtectedCategoryError,
    RecordNotFoundError,
    require_uuid,
)
from telegram_library.infrastructure.database.repositories.base import Repository
from telegram_library.infrastructure.database.tables import categories


def normalize_category_name(name: str) -> str:
    """Apply the shared per-owner category uniqueness normalization."""
    normalized = " ".join(name.split()).casefold()
    if not normalized:
        raise ValueError("category name must not be empty")
    return normalized


class CategoryRepository(Repository):
    """Manage owner-scoped category rows and parent relationships."""

    async def get_by_name(
        self,
        owner_telegram_user_id: int,
        *,
        name: str,
        parent_category_id: UUID | str | None = None,
    ) -> dict[str, Any] | None:
        """Load a category by its normalized owner-scoped name and parent."""
        owner_id = self._require_owner(owner_telegram_user_id)
        normalized_name = normalize_category_name(name)
        parsed_parent_id = (
            require_uuid(parent_category_id, "parent category ID")
            if parent_category_id is not None
            else None
        )
        parent_clause = (
            categories.c.parent_category_id == parsed_parent_id
            if parsed_parent_id is not None
            else categories.c.parent_category_id.is_(None)
        )
        result = await self._execute(
            select(categories).where(
                categories.c.owner_telegram_user_id == owner_id,
                categories.c.name_normalized == normalized_name,
                parent_clause,
            )
        )
        return self._mapping(result.mappings().first())

    async def get_or_create_inbox(self, owner_telegram_user_id: int) -> dict[str, Any]:
        """Return the owner-scoped root Inbox, creating it safely when needed."""
        self._require_transaction()
        owner_id = self._require_owner(owner_telegram_user_id)
        existing = await self.get_by_name(owner_id, name="Inbox")
        if existing is not None:
            return existing

        result = await self._execute(
            pg_insert(categories)
            .values(
                owner_telegram_user_id=owner_id,
                parent_category_id=None,
                name="Inbox",
                name_normalized=normalize_category_name("Inbox"),
                is_system=True,
            )
            .on_conflict_do_nothing()
            .returning(*categories.c)
        )
        created = result.mappings().first()
        if created is not None:
            return dict(created)

        # Another transaction may have won the race. The unique index and this
        # follow-up owner-scoped query make both callers converge on one Inbox.
        existing = await self.get_by_name(owner_id, name="Inbox")
        if existing is None:
            raise RuntimeError("The owner Inbox category could not be created.")
        return existing

    async def get_by_id(
        self,
        owner_telegram_user_id: int,
        category_id: UUID | str,
    ) -> dict[str, Any] | None:
        owner_id = self._require_owner(owner_telegram_user_id)
        parsed_category_id = require_uuid(category_id, "category ID")
        result = await self._execute(
            select(categories).where(
                categories.c.owner_telegram_user_id == owner_id,
                categories.c.id == parsed_category_id,
            )
        )
        return self._mapping(result.mappings().first())

    async def list_children(
        self,
        owner_telegram_user_id: int,
        *,
        parent_category_id: UUID | str | None = None,
    ) -> list[dict[str, Any]]:
        owner_id = self._require_owner(owner_telegram_user_id)
        parsed_parent_id = (
            require_uuid(parent_category_id, "parent category ID")
            if parent_category_id is not None
            else None
        )
        parent_clause = (
            categories.c.parent_category_id == parsed_parent_id
            if parsed_parent_id is not None
            else categories.c.parent_category_id.is_(None)
        )
        result = await self._execute(
            select(categories)
            .where(categories.c.owner_telegram_user_id == owner_id, parent_clause)
            .order_by(asc(categories.c.name_normalized), asc(categories.c.id))
        )
        return self._mappings(result)

    async def search_by_name(
        self,
        owner_telegram_user_id: int,
        query: str,
        *,
        limit: int = 10,
    ) -> list[dict[str, Any]]:
        """Find folder names without crossing the authenticated owner boundary."""
        owner_id = self._require_owner(owner_telegram_user_id)
        if not query.strip():
            return []
        result = await self._execute(
            select(categories)
            .where(
                categories.c.owner_telegram_user_id == owner_id,
                categories.c.name_normalized.contains(query.casefold()),
            )
            .order_by(asc(categories.c.name_normalized), asc(categories.c.id))
            .limit(limit)
        )
        return self._mappings(result)

    async def create(
        self,
        owner_telegram_user_id: int,
        *,
        name: str,
        parent_category_id: UUID | str | None = None,
        is_system: bool = False,
    ) -> dict[str, Any]:
        self._require_transaction()
        owner_id = self._require_owner(owner_telegram_user_id)
        normalized_name = normalize_category_name(name)
        parsed_parent_id = (
            require_uuid(parent_category_id, "parent category ID")
            if parent_category_id is not None
            else None
        )
        result = await self._execute(
            insert(categories)
            .values(
                owner_telegram_user_id=owner_id,
                parent_category_id=parsed_parent_id,
                name=name.strip(),
                name_normalized=normalized_name,
                is_system=is_system,
            )
            .returning(*categories.c)
        )
        return dict(result.mappings().one())

    async def rename(
        self,
        owner_telegram_user_id: int,
        category_id: UUID | str,
        *,
        name: str,
    ) -> dict[str, Any]:
        self._require_transaction()
        owner_id = self._require_owner(owner_telegram_user_id)
        parsed_category_id = require_uuid(category_id, "category ID")
        current = await self.get_by_id(owner_id, parsed_category_id)
        if current is None:
            raise RecordNotFoundError("The requested category was not found.")
        if current["is_system"]:
            raise ProtectedCategoryError("The system category cannot be changed.")
        result = await self._execute(
            update(categories)
            .where(
                categories.c.owner_telegram_user_id == owner_id,
                categories.c.id == parsed_category_id,
            )
            .values(name=name.strip(), name_normalized=normalize_category_name(name))
            .returning(*categories.c)
        )
        row = result.mappings().first()
        if row is None:
            raise RecordNotFoundError("The requested category was not found.")
        return dict(row)

    async def reparent_children(
        self,
        owner_telegram_user_id: int,
        category_id: UUID | str,
        *,
        parent_category_id: UUID | str,
    ) -> int:
        """Move direct children to another owner-scoped parent category."""
        self._require_transaction()
        owner_id = self._require_owner(owner_telegram_user_id)
        parsed_category_id = require_uuid(category_id, "category ID")
        parsed_parent_id = require_uuid(parent_category_id, "parent category ID")
        result = await self._execute(
            update(categories)
            .where(
                categories.c.owner_telegram_user_id == owner_id,
                categories.c.parent_category_id == parsed_category_id,
            )
            .values(parent_category_id=parsed_parent_id)
        )
        return result.rowcount

    async def delete(
        self,
        owner_telegram_user_id: int,
        category_id: UUID | str,
    ) -> dict[str, Any]:
        """Delete a mutable category after its children and item links are moved."""
        self._require_transaction()
        owner_id = self._require_owner(owner_telegram_user_id)
        parsed_category_id = require_uuid(category_id, "category ID")
        current = await self.get_by_id(owner_id, parsed_category_id)
        if current is None:
            raise RecordNotFoundError("The requested category was not found.")
        if current["is_system"]:
            raise ProtectedCategoryError("The system category cannot be changed.")
        result = await self._execute(
            sql_delete(categories).where(
                categories.c.owner_telegram_user_id == owner_id,
                categories.c.id == parsed_category_id,
            )
        )
        if result.rowcount != 1:
            raise RecordNotFoundError("The requested category was not found.")
        return current

    async def move(
        self,
        owner_telegram_user_id: int,
        category_id: UUID | str,
        *,
        parent_category_id: UUID | str | None,
    ) -> dict[str, Any]:
        self._require_transaction()
        owner_id = self._require_owner(owner_telegram_user_id)
        parsed_category_id = require_uuid(category_id, "category ID")
        parsed_parent_id = (
            require_uuid(parent_category_id, "parent category ID")
            if parent_category_id is not None
            else None
        )
        result = await self._execute(
            update(categories)
            .where(
                categories.c.owner_telegram_user_id == owner_id,
                categories.c.id == parsed_category_id,
            )
            .values(parent_category_id=parsed_parent_id)
            .returning(*categories.c)
        )
        row = result.mappings().first()
        if row is None:
            raise RecordNotFoundError("The requested category was not found.")
        return dict(row)
