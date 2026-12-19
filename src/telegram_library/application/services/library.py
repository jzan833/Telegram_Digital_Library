"""Owner-scoped automatic content-type folders."""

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


CONTENT_TYPE_VIEWS: tuple[tuple[str, str], ...] = (
    ("pdf", "📕 PDF"),
    ("file", "📎 ဖိုင်များ"),
    ("photo", "🖼️ ဓာတ်ပုံများ"),
    ("video", "🎬 ဗီဒီယိုများ"),
    ("audio", "🎧 အသံဖိုင်များ"),
    ("voice", "🎙️ Voice များ"),
    ("url", "🔗 Link များ"),
    ("text", "💬 စာသား/Message များ"),
    ("collection", "📦 အစုလိုက် Items"),
)


def canonical_content_kind(content_kind: str) -> str:
    """Map the old document folder name to the new PDF folder."""
    return "pdf" if content_kind == "document" else content_kind


@dataclass(frozen=True, slots=True)
class LibraryPage:
    """One page of an owner-scoped automatic content-type folder."""

    success: bool
    content_kind: str = ""
    title: str = ""
    items: list[dict[str, Any]] = field(default_factory=list)
    page: int = 1
    has_next: bool = False
    error_code: str | None = None


class LibraryBrowseService:
    """Browse type folders without exposing repository or database details."""

    def __init__(self, database: Database) -> None:
        self.database = database

    async def list_page(
        self,
        owner_telegram_user_id: int,
        content_kind: str,
        *,
        page: int = 1,
        page_size: int = 10,
    ) -> LibraryPage:
        try:
            owner_id = require_owner_telegram_user_id(owner_telegram_user_id)
            require_pagination(page_size, 0)
            if isinstance(page, bool) or not isinstance(page, int) or page < 1:
                raise ValueError("page must be positive")
            content_kind = canonical_content_kind(content_kind)
            title = dict(CONTENT_TYPE_VIEWS).get(content_kind)
            if title is None:
                return LibraryPage(success=False, error_code="invalid_type")
            async with self.database.transaction(owner_id) as work:
                rows = await work.items.list_by_content_kind(
                    owner_id,
                    content_kind,
                    limit=page_size + 1,
                    offset=(page - 1) * page_size,
                )
            return LibraryPage(
                success=True,
                content_kind=content_kind,
                title=title,
                items=rows[:page_size],
                page=page,
                has_next=len(rows) > page_size,
            )
        except DatabaseApplicationError:
            return LibraryPage(success=False, error_code="database")
        except ValueError:
            return LibraryPage(success=False, error_code="invalid_page")


__all__ = [
    "CONTENT_TYPE_VIEWS",
    "LibraryBrowseService",
    "LibraryPage",
    "canonical_content_kind",
]
