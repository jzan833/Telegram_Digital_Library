"""Application service for owner-scoped category trees."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any
from uuid import UUID

from telegram_library.application.policies import (
    ProtectedCategoryError,
    RecordNotFoundError,
    require_owner_telegram_user_id,
    require_pagination,
    require_uuid,
)
from telegram_library.application.services.search_projection import SearchProjectionService
from telegram_library.infrastructure.database.repositories.categories import (
    normalize_category_name,
)

if TYPE_CHECKING:
    from telegram_library.infrastructure.database.connection import Database


@dataclass(frozen=True, slots=True)
class CategoryView:
    """The owner-scoped category branch shown by the Telegram handler."""

    parent: dict[str, Any] | None
    children: list[dict[str, Any]]
    items: list[dict[str, Any]] = field(default_factory=list)
    breadcrumb: list[dict[str, Any]] = field(default_factory=list)
    page: int = 1
    has_next: bool = False


class CategoryService:
    """Create and organize nested categories inside one owner's transaction."""

    def __init__(self, database: Database) -> None:
        self._database = database

    async def browse(
        self,
        owner_telegram_user_id: int,
        parent_category_id: UUID | str | None = None,
        *,
        page: int = 1,
        page_size: int = 10,
    ) -> CategoryView:
        """Return one owner-scoped branch, creating Inbox on first category visit."""
        owner_id = require_owner_telegram_user_id(owner_telegram_user_id)
        if isinstance(page, bool) or not isinstance(page, int) or page < 1:
            raise ValueError("page must be positive")
        require_pagination(page_size, 0)
        parsed_parent_id = (
            require_uuid(parent_category_id, "parent category ID")
            if parent_category_id is not None
            else None
        )
        async with self._database.transaction(owner_id) as work:
            if parsed_parent_id is None:
                await work.categories.get_or_create_inbox(owner_id)
                parent = None
            else:
                parent = await work.categories.get_by_id(owner_id, parsed_parent_id)
                if parent is None:
                    raise RecordNotFoundError("The requested category was not found.")
            breadcrumb: list[dict[str, Any]] = []
            cursor = parent
            while cursor is not None:
                breadcrumb.append(cursor)
                ancestor_id = cursor.get("parent_category_id")
                cursor = (
                    await work.categories.get_by_id(owner_id, ancestor_id)
                    if ancestor_id is not None
                    else None
                )
            children = await work.categories.list_children(
                owner_id,
                parent_category_id=parsed_parent_id,
            )
            items: list[dict[str, Any]] = []
            has_next = False
            if parsed_parent_id is not None:
                loaded_items = await work.organization.list_items_for_category(
                    owner_id,
                    parsed_parent_id,
                    limit=page_size + 1,
                    offset=(page - 1) * page_size,
                )
                items = loaded_items[:page_size]
                has_next = len(loaded_items) > page_size
        return CategoryView(
            parent=parent,
            children=children,
            items=items,
            breadcrumb=list(reversed(breadcrumb)),
            page=page,
            has_next=has_next,
        )

    async def search(self, owner_telegram_user_id: int, query: str) -> list[dict[str, Any]]:
        """Find owner folders by display name for folder-first search results."""
        owner_id = require_owner_telegram_user_id(owner_telegram_user_id)
        normalized = " ".join(query.split()).casefold()
        if not normalized:
            return []
        async with self._database.transaction(owner_id) as work:
            return await work.categories.search_by_name(owner_id, normalized)

    async def create(
        self,
        owner_telegram_user_id: int,
        *,
        name: str,
        parent_category_id: UUID | str | None = None,
    ) -> dict[str, Any]:
        """Create a root category or a child under the same owner."""
        owner_id = require_owner_telegram_user_id(owner_telegram_user_id)
        normalize_category_name(name)
        parsed_parent_id = (
            require_uuid(parent_category_id, "parent category ID")
            if parent_category_id is not None
            else None
        )
        async with self._database.transaction(owner_id) as work:
            if parsed_parent_id is None:
                await work.categories.get_or_create_inbox(owner_id)
            else:
                parent = await work.categories.get_by_id(owner_id, parsed_parent_id)
                if parent is None:
                    raise RecordNotFoundError("The requested parent category was not found.")
                if parent["is_system"]:
                    raise ProtectedCategoryError("The system Inbox cannot contain subfolders.")
            return await work.categories.create(
                owner_id,
                name=name.strip(),
                parent_category_id=parsed_parent_id,
            )

    async def rename(
        self,
        owner_telegram_user_id: int,
        category_id: UUID | str,
        *,
        name: str,
    ) -> dict[str, Any]:
        """Rename a mutable category while retaining owner and parent."""
        owner_id = require_owner_telegram_user_id(owner_telegram_user_id)
        normalize_category_name(name)
        async with self._database.transaction(owner_id) as work:
            category = await work.categories.get_by_id(owner_id, category_id)
            if category is None:
                raise RecordNotFoundError("The requested category was not found.")
            if category["is_system"]:
                raise ProtectedCategoryError("The system category cannot be changed.")
            item_ids = await work.organization.list_item_ids_for_category(owner_id, category_id)
            renamed = await work.categories.rename(owner_id, category_id, name=name)
            await SearchProjectionService.refresh_items(work, owner_id, item_ids)
            return renamed

    async def delete(
        self,
        owner_telegram_user_id: int,
        category_id: UUID | str,
    ) -> dict[str, Any]:
        """Delete a category and move its children/items into the owner's Inbox."""
        owner_id = require_owner_telegram_user_id(owner_telegram_user_id)
        parsed_category_id = require_uuid(category_id, "category ID")
        async with self._database.transaction(owner_id) as work:
            category = await work.categories.get_by_id(owner_id, parsed_category_id)
            if category is None:
                raise RecordNotFoundError("The requested category was not found.")
            if category["is_system"]:
                raise ProtectedCategoryError("The system category cannot be changed.")
            inbox = await work.categories.get_or_create_inbox(owner_id)
            item_ids = await work.organization.list_item_ids_for_category(
                owner_id,
                parsed_category_id,
            )
            await work.categories.reparent_children(
                owner_id,
                parsed_category_id,
                parent_category_id=inbox["id"],
            )
            await work.organization.reassign_category(
                owner_id,
                from_category_id=parsed_category_id,
                to_category_id=inbox["id"],
            )
            await SearchProjectionService.refresh_items(work, owner_id, item_ids)
            return await work.categories.delete(owner_id, parsed_category_id)

    async def assign_item(
        self,
        owner_telegram_user_id: int,
        *,
        item_id: UUID | str,
        category_id: UUID | str,
    ) -> bool:
        """Assign one owner-owned item to one owner-owned category."""
        owner_id = require_owner_telegram_user_id(owner_telegram_user_id)
        parsed_item_id = require_uuid(item_id, "item ID")
        parsed_category_id = require_uuid(category_id, "category ID")
        async with self._database.transaction(owner_id) as work:
            if await work.items.get_by_id(owner_id, parsed_item_id) is None:
                raise RecordNotFoundError("The requested item was not found.")
            if await work.categories.get_by_id(owner_id, parsed_category_id) is None:
                raise RecordNotFoundError("The requested category was not found.")
            changed = await work.organization.assign_category(
                owner_id,
                item_id=parsed_item_id,
                category_id=parsed_category_id,
            )
            await SearchProjectionService.refresh_item(work, owner_id, parsed_item_id)
            return changed

    async def move_item(
        self,
        owner_telegram_user_id: int,
        *,
        item_id: UUID | str,
        category_id: UUID | str,
    ) -> bool:
        """Move an item so it belongs to the selected folder only."""
        owner_id = require_owner_telegram_user_id(owner_telegram_user_id)
        parsed_item_id = require_uuid(item_id, "item ID")
        parsed_category_id = require_uuid(category_id, "category ID")
        async with self._database.transaction(owner_id) as work:
            if await work.items.get_by_id(owner_id, parsed_item_id) is None:
                raise RecordNotFoundError("The requested item was not found.")
            if await work.categories.get_by_id(owner_id, parsed_category_id) is None:
                raise RecordNotFoundError("The requested category was not found.")
            moved = await work.organization.move_item_to_category(
                owner_id,
                item_id=parsed_item_id,
                category_id=parsed_category_id,
            )
            await SearchProjectionService.refresh_item(work, owner_id, parsed_item_id)
            return moved


__all__ = ["CategoryService", "CategoryView"]
