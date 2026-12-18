"""Application service for owner-scoped favorites and pagination."""

from __future__ import annotations

import builtins
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any
from uuid import UUID

from telegram_library.application.policies import (
    DatabaseApplicationError,
    require_owner_telegram_user_id,
    require_pagination,
)

if TYPE_CHECKING:
    from telegram_library.infrastructure.database.connection import Database


@dataclass(frozen=True, slots=True)
class FavoriteOperationResult:
    """Safe result returned by favorite mutations and list operations."""

    success: bool
    changed: bool = False
    favorite: dict[str, Any] | None = None
    favorites: builtins.list[dict[str, Any]] = field(default_factory=list)
    error_code: str | None = None
    page: int = 1
    page_size: int = 10
    has_next: bool = False


class FavoriteService:
    """Favorite or unfavorite only items owned by the authenticated user."""

    def __init__(self, database: Database) -> None:
        self.database = database

    async def favorite(
        self,
        owner_telegram_user_id: int,
        *,
        item_id: UUID | str,
    ) -> FavoriteOperationResult:
        """Add one favorite without creating duplicate rows."""
        try:
            owner_id = require_owner_telegram_user_id(owner_telegram_user_id)
            async with self.database.transaction(owner_id) as work:
                item = await work.items.get_by_id(owner_id, item_id)
                if item is None:
                    return self._failure("item_not_found")
                changed = await work.favorites.add(owner_id, item_id=item_id)
            return FavoriteOperationResult(success=True, changed=changed, favorite=item)
        except DatabaseApplicationError:
            return self._failure("database")
        except ValueError:
            return self._failure("invalid_id")

    async def unfavorite(
        self,
        owner_telegram_user_id: int,
        *,
        item_id: UUID | str,
    ) -> FavoriteOperationResult:
        """Remove one owner-scoped favorite if it exists."""
        try:
            owner_id = require_owner_telegram_user_id(owner_telegram_user_id)
            async with self.database.transaction(owner_id) as work:
                item = await work.items.get_by_id(owner_id, item_id)
                if item is None:
                    return self._failure("item_not_found")
                changed = await work.favorites.remove(owner_id, item_id=item_id)
            return FavoriteOperationResult(success=True, changed=changed, favorite=item)
        except DatabaseApplicationError:
            return self._failure("database")
        except ValueError:
            return self._failure("invalid_id")

    async def list(
        self,
        owner_telegram_user_id: int,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> FavoriteOperationResult:
        """Return a bounded, owner-scoped favorite page."""
        try:
            owner_id = require_owner_telegram_user_id(owner_telegram_user_id)
            limit, offset = require_pagination(limit, offset)
            async with self.database.transaction(owner_id) as work:
                favorite_rows = await work.favorites.list(
                    owner_id,
                    limit=limit,
                    offset=offset,
                )
            return FavoriteOperationResult(
                success=True,
                favorites=favorite_rows,
                page=(offset // limit) + 1,
                page_size=limit,
            )
        except DatabaseApplicationError:
            return self._failure("database")
        except ValueError:
            return self._failure("invalid_pagination")

    async def list_page(
        self,
        owner_telegram_user_id: int,
        *,
        page: int = 1,
        page_size: int = 10,
    ) -> FavoriteOperationResult:
        """Return one UI page and indicate whether a next page exists."""
        if isinstance(page, bool) or not isinstance(page, int) or page < 1:
            return self._failure("invalid_page")
        if isinstance(page_size, bool) or not isinstance(page_size, int):
            return self._failure("invalid_pagination")
        if page_size < 1 or page_size >= 100:
            return self._failure("invalid_pagination")

        result = await self.list(
            owner_telegram_user_id,
            limit=page_size + 1,
            offset=(page - 1) * page_size,
        )
        if not result.success:
            return result
        rows = result.favorites
        return FavoriteOperationResult(
            success=True,
            favorites=rows[:page_size],
            page=page,
            page_size=page_size,
            has_next=len(rows) > page_size,
        )

    @staticmethod
    def _failure(error_code: str) -> FavoriteOperationResult:
        return FavoriteOperationResult(success=False, error_code=error_code)


__all__ = ["FavoriteOperationResult", "FavoriteService"]
