"""Application service for owner-scoped tag management."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any
from uuid import UUID

from telegram_library.application.policies import (
    DatabaseApplicationError,
    DatabaseConflictError,
    RecordNotFoundError,
    require_owner_telegram_user_id,
)
from telegram_library.application.services.search_projection import SearchProjectionService
from telegram_library.infrastructure.database.repositories.tags import normalize_tag_name

if TYPE_CHECKING:
    from telegram_library.infrastructure.database.connection import Database


@dataclass(frozen=True, slots=True)
class TagOperationResult:
    """Safe result returned to Telegram-facing tag handlers."""

    success: bool
    tag: dict[str, Any] | None = None
    tags: list[dict[str, Any]] = field(default_factory=list)
    items: list[dict[str, Any]] = field(default_factory=list)
    page: int = 1
    has_next: bool = False
    changed: bool = False
    error_code: str | None = None


class TagService:
    """Create and change tags only inside an authenticated owner transaction."""

    def __init__(self, database: Database) -> None:
        self.database = database

    async def create(
        self,
        owner_telegram_user_id: int,
        *,
        name: str,
    ) -> TagOperationResult:
        """Create one normalized, owner-unique tag."""
        try:
            owner_id = require_owner_telegram_user_id(owner_telegram_user_id)
            normalize_tag_name(name)
            async with self.database.transaction(owner_id) as work:
                tag = await work.tags.create(owner_id, name=name)
            return TagOperationResult(success=True, tag=tag, changed=True)
        except DatabaseApplicationError as error:
            return self._failure(self._database_error_code(error))
        except ValueError:
            return self._failure("invalid_name")

    async def list(
        self,
        owner_telegram_user_id: int,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> TagOperationResult:
        """List only tags belonging to the requesting owner."""
        try:
            owner_id = require_owner_telegram_user_id(owner_telegram_user_id)
            async with self.database.transaction(owner_id) as work:
                tags = await work.tags.list(owner_id, limit=limit, offset=offset)
            return TagOperationResult(success=True, tags=tags)
        except DatabaseApplicationError as error:
            return self._failure(self._database_error_code(error))
        except ValueError:
            return self._failure("invalid_pagination")

    async def rename(
        self,
        owner_telegram_user_id: int,
        tag_id: UUID | str,
        *,
        name: str,
    ) -> TagOperationResult:
        """Rename an owner tag and refresh affected search projections."""
        try:
            owner_id = require_owner_telegram_user_id(owner_telegram_user_id)
            normalize_tag_name(name)
            async with self.database.transaction(owner_id) as work:
                tag = await work.tags.get_by_id(owner_id, tag_id)
                if tag is None:
                    return self._failure("not_found")
                item_ids = await work.tags.list_item_ids(owner_id, tag_id)
                renamed = await work.tags.rename(owner_id, tag_id, name=name)
                for item_id in item_ids:
                    await SearchProjectionService.refresh_item(work, owner_id, item_id)
            return TagOperationResult(success=True, tag=renamed, changed=True)
        except DatabaseApplicationError as error:
            return self._failure(self._database_error_code(error))
        except ValueError:
            return self._failure("invalid_name_or_id")

    async def remove(
        self,
        owner_telegram_user_id: int,
        tag_id: UUID | str,
    ) -> TagOperationResult:
        """Remove an owner tag and refresh projections for formerly tagged items."""
        try:
            owner_id = require_owner_telegram_user_id(owner_telegram_user_id)
            async with self.database.transaction(owner_id) as work:
                tag = await work.tags.get_by_id(owner_id, tag_id)
                if tag is None:
                    return self._failure("not_found")
                item_ids = await work.tags.list_item_ids(owner_id, tag_id)
                deleted = await work.tags.delete(owner_id, tag_id)
                if not deleted:
                    return self._failure("not_found")
                for item_id in item_ids:
                    await SearchProjectionService.refresh_item(work, owner_id, item_id)
            return TagOperationResult(success=True, tag=tag, changed=True)
        except DatabaseApplicationError as error:
            return self._failure(self._database_error_code(error))
        except ValueError:
            return self._failure("invalid_id")

    async def assign(
        self,
        owner_telegram_user_id: int,
        *,
        item_id: UUID | str,
        tag_id: UUID | str,
    ) -> TagOperationResult:
        """Assign a tag only when both the item and tag belong to the owner."""
        try:
            owner_id = require_owner_telegram_user_id(owner_telegram_user_id)
            async with self.database.transaction(owner_id) as work:
                if await work.items.get_by_id(owner_id, item_id) is None:
                    return self._failure("item_not_found")
                tag = await work.tags.get_by_id(owner_id, tag_id)
                if tag is None:
                    return self._failure("not_found")
                changed = await work.organization.assign_tag(
                    owner_id,
                    item_id=item_id,
                    tag_id=tag_id,
                )
                await SearchProjectionService.refresh_item(work, owner_id, item_id)
            return TagOperationResult(success=True, tag=tag, changed=changed)
        except DatabaseApplicationError as error:
            return self._failure(self._database_error_code(error))
        except ValueError:
            return self._failure("invalid_id")

    async def unassign(
        self,
        owner_telegram_user_id: int,
        *,
        item_id: UUID | str,
        tag_id: UUID | str,
    ) -> TagOperationResult:
        """Remove a tag link only from the requesting owner's item."""
        try:
            owner_id = require_owner_telegram_user_id(owner_telegram_user_id)
            async with self.database.transaction(owner_id) as work:
                if await work.items.get_by_id(owner_id, item_id) is None:
                    return self._failure("item_not_found")
                tag = await work.tags.get_by_id(owner_id, tag_id)
                if tag is None:
                    return self._failure("not_found")
                changed = await work.organization.remove_tag(
                    owner_id,
                    item_id=item_id,
                    tag_id=tag_id,
                )
                await SearchProjectionService.refresh_item(work, owner_id, item_id)
            return TagOperationResult(success=True, tag=tag, changed=changed)
        except DatabaseApplicationError as error:
            return self._failure(self._database_error_code(error))
        except ValueError:
            return self._failure("invalid_id")

    async def list_for_item(
        self,
        owner_telegram_user_id: int,
        item_id: UUID | str,
    ) -> TagOperationResult:
        """Display only tags attached to an item owned by the caller."""
        try:
            owner_id = require_owner_telegram_user_id(owner_telegram_user_id)
            async with self.database.transaction(owner_id) as work:
                if await work.items.get_by_id(owner_id, item_id) is None:
                    return self._failure("item_not_found")
                tags = await work.tags.list_for_item(owner_id, item_id)
            return TagOperationResult(success=True, tags=tags)
        except DatabaseApplicationError as error:
            return self._failure(self._database_error_code(error))
        except ValueError:
            return self._failure("invalid_id")

    async def list_items(
        self,
        owner_telegram_user_id: int,
        tag_id: UUID | str,
        *,
        page: int = 1,
        page_size: int = 10,
    ) -> TagOperationResult:
        """List the owner's saved items under one tag for useful tag browsing."""
        try:
            owner_id = require_owner_telegram_user_id(owner_telegram_user_id)
            if isinstance(page, bool) or not isinstance(page, int) or page < 1:
                raise ValueError("page must be positive")
            if isinstance(page_size, bool) or not 1 <= page_size <= 99:
                raise ValueError("page size must be between 1 and 99")
            async with self.database.transaction(owner_id) as work:
                tag = await work.tags.get_by_id(owner_id, tag_id)
                if tag is None:
                    return self._failure("not_found")
                rows = await work.tags.list_items(
                    owner_id,
                    tag_id,
                    limit=page_size + 1,
                    offset=(page - 1) * page_size,
                )
            return TagOperationResult(
                success=True,
                tag=tag,
                items=rows[:page_size],
                page=page,
                has_next=len(rows) > page_size,
            )
        except DatabaseApplicationError as error:
            return self._failure(self._database_error_code(error))
        except ValueError:
            return self._failure("invalid_id")

    @staticmethod
    def _failure(error_code: str) -> TagOperationResult:
        return TagOperationResult(success=False, error_code=error_code)

    @staticmethod
    def _database_error_code(error: DatabaseApplicationError) -> str:
        if isinstance(error, RecordNotFoundError):
            return "not_found"
        if isinstance(error, DatabaseConflictError):
            return "duplicate_name"
        return "database"


__all__ = ["TagOperationResult", "TagService"]
