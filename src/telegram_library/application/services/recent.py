"""Application service for the owner-scoped recent-item view."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from telegram_library.application.policies import (
    DatabaseApplicationError,
    require_owner_telegram_user_id,
    require_pagination,
)

if TYPE_CHECKING:
    from telegram_library.infrastructure.database.connection import Database


RECENT_PAGE_SIZE = 10


@dataclass(frozen=True, slots=True)
class RecentPage:
    """Safe, paginated recent items returned to Telegram presentation code."""

    success: bool
    items: list[dict[str, Any]] = field(default_factory=list)
    has_next: bool = False
    error_code: str | None = None


class RecentService:
    """Read recently retrieved items without changing their access timestamps."""

    def __init__(self, database: Database) -> None:
        self.database = database

    async def list(
        self,
        owner_telegram_user_id: int,
        *,
        limit: int = RECENT_PAGE_SIZE,
        offset: int = 0,
    ) -> RecentPage:
        """Return one owner-scoped page ordered by successful retrieval time."""
        try:
            owner_id = require_owner_telegram_user_id(owner_telegram_user_id)
            limit, offset = require_pagination(limit, offset)
            async with self.database.transaction(owner_id) as work:
                # One extra row lets the handler render a next-page button without
                # exposing a count query or changing recent ordering.
                fetch_limit = limit + 1 if limit < 100 else limit
                rows = await work.items.list_recent(
                    owner_id,
                    limit=fetch_limit,
                    offset=offset,
                )
            return RecentPage(
                success=True,
                items=rows[:limit],
                has_next=len(rows) > limit,
            )
        except DatabaseApplicationError:
            return RecentPage(success=False, error_code="database")
        except ValueError:
            return RecentPage(success=False, error_code="invalid_pagination")


__all__ = ["RECENT_PAGE_SIZE", "RecentPage", "RecentService"]
