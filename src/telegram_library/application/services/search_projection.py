"""Transactional helpers for keeping the approved search projection current."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any, Protocol
from uuid import UUID


class SearchProjectionRepository(Protocol):
    """Repository operations required by projection-maintaining services."""

    async def refresh_for_item(
        self,
        owner_telegram_user_id: int,
        item_id: UUID | str,
    ) -> Any:
        """Refresh one item's projection inside the current transaction."""


class SearchProjectionUnitOfWork(Protocol):
    """Minimal transaction surface needed by projection helpers."""

    search: Any


class SearchProjectionService:
    """Refresh projection rows without opening a nested transaction."""

    @staticmethod
    async def refresh_item(
        work: SearchProjectionUnitOfWork,
        owner_telegram_user_id: int,
        item_id: UUID | str,
    ) -> None:
        """Refresh one item using the caller's already-open transaction."""
        await work.search.refresh_for_item(owner_telegram_user_id, item_id)

    @classmethod
    async def refresh_items(
        cls,
        work: SearchProjectionUnitOfWork,
        owner_telegram_user_id: int,
        item_ids: Iterable[UUID | str],
    ) -> None:
        """Refresh unique item IDs while preserving the surrounding transaction."""
        seen: set[UUID | str] = set()
        for item_id in item_ids:
            if item_id in seen:
                continue
            seen.add(item_id)
            await cls.refresh_item(work, owner_telegram_user_id, item_id)


__all__ = ["SearchProjectionService"]
