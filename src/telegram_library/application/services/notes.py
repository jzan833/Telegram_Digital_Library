"""Application service for owner-scoped item notes."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any
from uuid import UUID

from telegram_library.application.policies import (
    DatabaseApplicationError,
    DatabaseConflictError,
    RecordNotFoundError,
    require_owner_telegram_user_id,
    require_uuid,
)
from telegram_library.application.services.search_projection import SearchProjectionService

if TYPE_CHECKING:
    from telegram_library.infrastructure.database.connection import Database


@dataclass(frozen=True, slots=True)
class NoteOperationResult:
    """Safe result returned to Telegram-facing note handlers."""

    success: bool
    note: dict[str, Any] | None = None
    notes: list[dict[str, Any]] = field(default_factory=list)
    changed: bool = False
    error_code: str | None = None


class NoteService:
    """Create and change notes only inside an authenticated owner transaction."""

    def __init__(self, database: Database) -> None:
        self.database = database

    async def create(
        self,
        owner_telegram_user_id: int,
        *,
        item_id: UUID | str,
        body: str,
    ) -> NoteOperationResult:
        """Add one note to an item owned by the caller and refresh search."""
        try:
            owner_id = require_owner_telegram_user_id(owner_telegram_user_id)
            async with self.database.transaction(owner_id) as work:
                if await work.items.get_by_id(owner_id, item_id) is None:
                    return self._failure("item_not_found")
                note = await work.notes.create(owner_id, item_id=item_id, body=body)
                await SearchProjectionService.refresh_item(work, owner_id, item_id)
            return NoteOperationResult(success=True, note=note, changed=True)
        except DatabaseApplicationError as error:
            return self._failure(self._database_error_code(error))
        except ValueError:
            return self._failure("invalid_body_or_id")

    async def list(
        self,
        owner_telegram_user_id: int,
        item_id: UUID | str,
        *,
        limit: int = 100,
        offset: int = 0,
    ) -> NoteOperationResult:
        """List notes only for an item owned by the caller."""
        try:
            owner_id = require_owner_telegram_user_id(owner_telegram_user_id)
            async with self.database.transaction(owner_id) as work:
                if await work.items.get_by_id(owner_id, item_id) is None:
                    return self._failure("item_not_found")
                notes = await work.notes.list_for_item(
                    owner_id,
                    item_id,
                    limit=limit,
                    offset=offset,
                )
            return NoteOperationResult(success=True, notes=notes)
        except DatabaseApplicationError as error:
            return self._failure(self._database_error_code(error))
        except ValueError:
            return self._failure("invalid_pagination_or_id")

    async def get(
        self,
        owner_telegram_user_id: int,
        note_id: UUID | str,
    ) -> NoteOperationResult:
        """Load one note for callback actions without exposing another owner's row."""
        try:
            owner_id = require_owner_telegram_user_id(owner_telegram_user_id)
            async with self.database.transaction(owner_id) as work:
                note = await work.notes.get_by_id(owner_id, note_id)
            if note is None:
                return self._failure("note_not_found")
            return NoteOperationResult(success=True, note=note)
        except DatabaseApplicationError as error:
            return self._failure(self._database_error_code(error))
        except ValueError:
            return self._failure("invalid_id")

    async def update(
        self,
        owner_telegram_user_id: int,
        *,
        item_id: UUID | str,
        note_id: UUID | str,
        body: str,
    ) -> NoteOperationResult:
        """Edit a note only when it belongs to the selected owner and item."""
        try:
            owner_id = require_owner_telegram_user_id(owner_telegram_user_id)
            parsed_item_id = require_uuid(item_id, "item ID")
            async with self.database.transaction(owner_id) as work:
                if await work.items.get_by_id(owner_id, parsed_item_id) is None:
                    return self._failure("item_not_found")
                existing = await work.notes.get_by_id(owner_id, note_id)
                if existing is None or existing["item_id"] != parsed_item_id:
                    return self._failure("note_not_found")
                note = await work.notes.update_body(owner_id, note_id, body=body)
                await SearchProjectionService.refresh_item(work, owner_id, parsed_item_id)
            return NoteOperationResult(success=True, note=note, changed=True)
        except DatabaseApplicationError as error:
            return self._failure(self._database_error_code(error))
        except ValueError:
            return self._failure("invalid_body_or_id")

    async def delete(
        self,
        owner_telegram_user_id: int,
        *,
        item_id: UUID | str,
        note_id: UUID | str,
    ) -> NoteOperationResult:
        """Delete a note only when it belongs to the selected owner and item."""
        try:
            owner_id = require_owner_telegram_user_id(owner_telegram_user_id)
            parsed_item_id = require_uuid(item_id, "item ID")
            async with self.database.transaction(owner_id) as work:
                if await work.items.get_by_id(owner_id, parsed_item_id) is None:
                    return self._failure("item_not_found")
                existing = await work.notes.get_by_id(owner_id, note_id)
                if existing is None or existing["item_id"] != parsed_item_id:
                    return self._failure("note_not_found")
                deleted = await work.notes.delete(owner_id, note_id)
                if not deleted:
                    return self._failure("note_not_found")
                await SearchProjectionService.refresh_item(work, owner_id, parsed_item_id)
            return NoteOperationResult(success=True, changed=True)
        except DatabaseApplicationError as error:
            return self._failure(self._database_error_code(error))
        except ValueError:
            return self._failure("invalid_id")

    @staticmethod
    def _failure(error_code: str) -> NoteOperationResult:
        return NoteOperationResult(success=False, error_code=error_code)

    @staticmethod
    def _database_error_code(error: DatabaseApplicationError) -> str:
        if isinstance(error, RecordNotFoundError):
            return "not_found"
        if isinstance(error, DatabaseConflictError):
            return "conflict"
        return "database"


__all__ = ["NoteOperationResult", "NoteService"]
