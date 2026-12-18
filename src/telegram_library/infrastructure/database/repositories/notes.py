"""Owner-scoped item notes repository."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import asc, delete, insert, select, update

from telegram_library.application.policies import (
    RecordNotFoundError,
    require_pagination,
    require_uuid,
)
from telegram_library.infrastructure.database.repositories.base import Repository
from telegram_library.infrastructure.database.tables import item_notes


class NoteRepository(Repository):
    """Manage multiple notes belonging to one owner's item."""

    async def get_by_id(
        self,
        owner_telegram_user_id: int,
        note_id: UUID | str,
    ) -> dict[str, Any] | None:
        """Load one note only when it belongs to the authenticated owner."""
        owner_id = self._require_owner(owner_telegram_user_id)
        result = await self._execute(
            select(item_notes).where(
                item_notes.c.owner_telegram_user_id == owner_id,
                item_notes.c.id == require_uuid(note_id, "note ID"),
            )
        )
        return self._mapping(result.mappings().first())

    async def list_for_item(
        self,
        owner_telegram_user_id: int,
        item_id: UUID | str,
        *,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        owner_id = self._require_owner(owner_telegram_user_id)
        limit, offset = require_pagination(limit, offset)
        result = await self._execute(
            select(item_notes)
            .where(
                item_notes.c.owner_telegram_user_id == owner_id,
                item_notes.c.item_id == require_uuid(item_id, "item ID"),
            )
            .order_by(asc(item_notes.c.created_at), asc(item_notes.c.id))
            .limit(limit)
            .offset(offset)
        )
        return self._mappings(result)

    async def create(
        self,
        owner_telegram_user_id: int,
        *,
        item_id: UUID | str,
        body: str,
    ) -> dict[str, Any]:
        self._require_transaction()
        owner_id = self._require_owner(owner_telegram_user_id)
        if not body.strip():
            raise ValueError("note body must not be empty")
        result = await self._execute(
            insert(item_notes)
            .values(
                owner_telegram_user_id=owner_id,
                item_id=require_uuid(item_id, "item ID"),
                body=body.strip(),
            )
            .returning(*item_notes.c)
        )
        return dict(result.mappings().one())

    async def update_body(
        self,
        owner_telegram_user_id: int,
        note_id: UUID | str,
        *,
        body: str,
    ) -> dict[str, Any]:
        self._require_transaction()
        owner_id = self._require_owner(owner_telegram_user_id)
        if not body.strip():
            raise ValueError("note body must not be empty")
        now = datetime.now(UTC)
        result = await self._execute(
            update(item_notes)
            .where(
                item_notes.c.owner_telegram_user_id == owner_id,
                item_notes.c.id == require_uuid(note_id, "note ID"),
            )
            .values(body=body.strip(), updated_at=now)
            .returning(*item_notes.c)
        )
        row = result.mappings().first()
        if row is None:
            raise RecordNotFoundError("The requested note was not found.")
        return dict(row)

    async def delete(self, owner_telegram_user_id: int, note_id: UUID | str) -> bool:
        self._require_transaction()
        owner_id = self._require_owner(owner_telegram_user_id)
        result = await self._execute(
            delete(item_notes).where(
                item_notes.c.owner_telegram_user_id == owner_id,
                item_notes.c.id == require_uuid(note_id, "note ID"),
            )
        )
        return result.rowcount == 1
