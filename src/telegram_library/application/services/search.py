"""Application service for owner-scoped metadata search."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from telegram_library.application.policies import (
    DatabaseApplicationError,
    require_owner_telegram_user_id,
    require_pagination,
    require_search_query,
)

if TYPE_CHECKING:
    from telegram_library.infrastructure.database.connection import Database


SEARCH_PAGE_SIZE = 10


@dataclass(frozen=True, slots=True)
class SearchPage:
    """Safe, paginated search results returned to Telegram presentation code."""

    success: bool
    query: str = ""
    items: list[dict[str, Any]] = field(default_factory=list)
    page: int = 1
    has_next: bool = False
    error_code: str | None = None


class SearchService:
    """Search only the caller's approved metadata projection."""

    def __init__(self, database: Database) -> None:
        self.database = database

    async def search(
        self,
        owner_telegram_user_id: int,
        query: str,
        *,
        page: int = 1,
        page_size: int = SEARCH_PAGE_SIZE,
    ) -> SearchPage:
        """Return one owner-scoped page without searching file contents."""
        try:
            owner_id = require_owner_telegram_user_id(owner_telegram_user_id)
            normalized_query = require_search_query(query)
            require_pagination(page_size, 0)
            if isinstance(page, bool) or not isinstance(page, int) or page < 1:
                raise ValueError("page must be positive")

            offset = (page - 1) * page_size
            async with self.database.transaction(owner_id) as work:
                rows = await work.search.search(
                    owner_id,
                    normalized_query,
                    limit=page_size + 1 if page_size < 100 else page_size,
                    offset=offset,
                )
            return SearchPage(
                success=True,
                query=normalized_query,
                items=rows[:page_size],
                page=page,
                has_next=len(rows) > page_size,
            )
        except DatabaseApplicationError:
            return SearchPage(success=False, error_code="database")
        except ValueError as error:
            error_code = "invalid_page" if "page" in str(error) else "invalid_query"
            return SearchPage(success=False, error_code=error_code)


__all__ = ["SEARCH_PAGE_SIZE", "SearchPage", "SearchService"]
