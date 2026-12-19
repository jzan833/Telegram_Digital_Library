"""Simple inline keyboards for the category browser."""

from __future__ import annotations

from typing import Any

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from telegram_library.application.services.categories import CategoryView
from telegram_library.bot.keyboards.navigation import pagination_row
from telegram_library.localization.my import messages


def _category_id(category: dict[str, Any]) -> str:
    """Return only the opaque row identifier in callback data."""
    return str(category["id"])


def category_display_name(category: dict[str, Any]) -> str:
    """Use a clear Burmese label for the system Inbox in user-facing UI."""
    if category.get("is_system"):
        return messages.CATEGORY_INBOX_LABEL
    return str(category["name"])


def _folder_label(category: dict[str, Any]) -> str:
    """Show the system Inbox label and keep user folders visually consistent."""
    if category.get("is_system"):
        return category_display_name(category)
    return f"📂 {category_display_name(category)}"


def _back_callback(category: dict[str, Any] | None) -> str:
    if category is None or category.get("parent_category_id") is None:
        return "category:root"
    return f"category:detail:{category['parent_category_id']}"


def category_keyboard(view: CategoryView) -> InlineKeyboardMarkup:
    """Build a browse page where a category name opens its detail page."""
    rows: list[list[InlineKeyboardButton]] = []
    if view.parent is None:
        rows.append(
            [
                InlineKeyboardButton(
                    text=messages.TYPE_ROOT_BUTTON,
                    callback_data="type:menu",
                )
            ]
        )
    rows.extend(
        [
            InlineKeyboardButton(
                text=_folder_label(category),
                callback_data=f"category:detail:{_category_id(category)}",
            )
        ]
        for category in view.children
    )
    rows.extend(
        [
            InlineKeyboardButton(
                text=f"{_item_icon(item)} {_item_label(item)}",
                callback_data=f"item:{item['id']}",
            )
        ]
        for item in view.items
        if item.get("id") is not None
    )
    if view.parent is not None:
        navigation = pagination_row(
            f"category:detail:{_category_id(view.parent)}",
            page=view.page,
            has_next=view.has_next,
        )
        if navigation:
            rows.append(navigation)
    parent_id = "root" if view.parent is None else _category_id(view.parent)
    rows.append(
        [
            InlineKeyboardButton(
                text=messages.CATEGORY_CREATE_BUTTON,
                callback_data=f"category:create:{parent_id}",
            )
        ]
    )
    if view.parent is not None:
        if view.items:
            rows.append(
                [
                    InlineKeyboardButton(
                        text=messages.CATEGORY_DELETE_ITEMS_BUTTON,
                        callback_data=f"category:delete_items:{_category_id(view.parent)}",
                    )
                ]
            )
        rows.append(
            [
                InlineKeyboardButton(
                    text=messages.CATEGORY_BACK,
                    callback_data=_back_callback(view.parent),
                )
            ]
        )
    if view.parent is not None:
        rows.append(
            [
                InlineKeyboardButton(
                    text=messages.ITEM_HOME_BUTTON,
                    callback_data="flow:cancel",
                )
            ]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def category_detail_keyboard(
    category: dict[str, Any],
    items: list[dict[str, Any]] | None = None,
    *,
    children: list[dict[str, Any]] | None = None,
    page: int = 1,
    has_next: bool = False,
) -> InlineKeyboardMarkup:
    """Build folder actions and readable item buttons without exposing UUIDs."""
    category_id = _category_id(category)
    rows: list[list[InlineKeyboardButton]] = []
    if category.get("is_system"):
        rows.insert(
            0,
            [
                InlineKeyboardButton(
                    text=messages.TYPE_ROOT_BUTTON,
                    callback_data="type:menu",
                )
            ],
        )
    else:
        rows.append(
            [
                InlineKeyboardButton(
                    text=messages.CATEGORY_CREATE_BUTTON,
                    callback_data=f"category:create:{category_id}",
                )
            ]
        )
    rows.extend(
        [
            InlineKeyboardButton(
                text=_folder_label(child),
                callback_data=f"category:detail:{_category_id(child)}",
            )
        ]
        for child in children or []
    )
    if items:
        rows.append(
            [
                InlineKeyboardButton(
                    text=messages.CATEGORY_DELETE_ITEMS_BUTTON,
                    callback_data=f"category:delete_items:{category_id}",
                )
            ]
        )
    for item in items or []:
        item_id = item.get("id")
        if item_id is None:
            continue
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{_item_icon(item)} {_item_label(item)}",
                    callback_data=f"item:{item_id}",
                )
            ]
        )
    navigation = pagination_row(
        f"category:detail:{category_id}",
        page=page,
        has_next=has_next,
    )
    if navigation:
        rows.append(navigation)
    if not category["is_system"]:
        rows.append(
            [
                InlineKeyboardButton(
                    text=messages.CATEGORY_RENAME_BUTTON,
                    callback_data=f"category:rename:{category_id}",
                ),
                InlineKeyboardButton(
                    text=messages.CATEGORY_DELETE_BUTTON,
                    callback_data=f"category:delete:{category_id}",
                ),
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(
                text=messages.CATEGORY_BACK,
                callback_data=_back_callback(category),
            )
        ]
    )
    rows.append(
        [
            InlineKeyboardButton(
                text=messages.ITEM_HOME_BUTTON,
                callback_data="flow:cancel",
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _item_label(item: dict[str, Any]) -> str:
    """Use one compact width so long and short names stay in one-column rows."""
    for key in ("filename", "file_name", "caption", "plain_text", "url"):
        value = item.get(key)
        if value:
            text = " ".join(str(value).split())
            return text if len(text) <= 36 else text[:35].rstrip() + "…"
    return str(item.get("content_kind", "item"))


def _item_icon(item: dict[str, Any]) -> str:
    return {
        "pdf": "📕",
        "document": "📕",
        "file": "📎",
        "photo": "🖼️",
        "video": "🎬",
        "audio": "🎧",
        "voice": "🎙️",
        "url": "🔗",
        "text": "💬",
        "collection": "📦",
    }.get(str(item.get("content_kind", "")), "📄")


def item_actions_keyboard(item_id: str) -> InlineKeyboardMarkup:
    """Build the essential action menu shown after an item is resent."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=messages.ITEM_CATEGORY_BUTTON,
                    callback_data=f"item:category:{item_id}",
                ),
            ],
            [
                InlineKeyboardButton(
                    text=messages.CATEGORY_CREATE_FOR_ITEM_BUTTON,
                    callback_data=f"item:folder-new:{item_id}",
                ),
            ],
            [
                InlineKeyboardButton(
                    text=messages.TAG_ITEM_BUTTON,
                    callback_data=f"tag:add-item:{item_id}",
                ),
            ],
            [
                InlineKeyboardButton(
                    text=messages.ITEM_DELETE_BUTTON,
                    callback_data=f"item:delete:{item_id}",
                )
            ],
            [
                InlineKeyboardButton(
                    text=messages.ITEM_HOME_BUTTON,
                    callback_data="flow:cancel",
                )
            ],
        ]
    )


def item_delete_confirmation(item_id: str) -> InlineKeyboardMarkup:
    """Build a confirmation keyboard before permanently deleting an item."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=messages.ITEM_DELETE_CONFIRM_BUTTON,
                    callback_data=f"item:delete:confirm:{item_id}",
                ),
                InlineKeyboardButton(
                    text=messages.ITEM_DELETE_CANCEL_BUTTON,
                    callback_data=f"item:delete:cancel:{item_id}",
                ),
            ]
        ]
    )


def category_items_delete_confirmation(category_id: str) -> InlineKeyboardMarkup:
    """Build a confirmation keyboard for deleting every item in a folder."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=messages.ITEMS_DELETE_CONFIRM_BUTTON,
                    callback_data=f"category:confirm_items:{category_id}",
                ),
                InlineKeyboardButton(
                    text=messages.ITEMS_DELETE_CANCEL_BUTTON,
                    callback_data=f"category:cancel_items:{category_id}",
                ),
            ]
        ]
    )


def item_category_keyboard(view: CategoryView) -> InlineKeyboardMarkup:
    """Build a picker whose callbacks use FSM state for the item ID."""
    rows: list[list[InlineKeyboardButton]] = []
    if view.parent is not None:
        parent_id = _category_id(view.parent)
        rows.append(
            [
                InlineKeyboardButton(
                    text=messages.CATEGORY_PICK_CURRENT,
                    callback_data=f"itemcat:select:{parent_id}",
                )
            ]
        )
    for category in view.children:
        category_id = _category_id(category)
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"✅ {category_display_name(category)}",
                    callback_data=f"itemcat:select:{category_id}",
                ),
                InlineKeyboardButton(
                    text=messages.CATEGORY_OPEN_CHILDREN,
                    callback_data=f"itemcat:open:{category_id}",
                ),
            ]
        )
    if view.parent is not None:
        rows.append(
            [
                InlineKeyboardButton(
                    text=messages.CATEGORY_BACK,
                    callback_data=(
                        "itemcat:root"
                        if view.parent.get("parent_category_id") is None
                        else f"itemcat:open:{view.parent['parent_category_id']}"
                    ),
                )
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(
                text=messages.ITEM_BACK_BUTTON,
                callback_data="itemcat:cancel",
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def category_delete_confirmation(category_id: str) -> InlineKeyboardMarkup:
    """Build a confirmation keyboard for destructive category actions."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=messages.CATEGORY_DELETE_CONFIRM_BUTTON,
                    callback_data=f"category:confirm_delete:{category_id}",
                ),
                InlineKeyboardButton(
                    text=messages.CATEGORY_DELETE_CANCEL_BUTTON,
                    callback_data=f"category:cancel_delete:{category_id}",
                ),
            ]
        ]
    )


__all__ = [
    "category_delete_confirmation",
    "category_display_name",
    "category_detail_keyboard",
    "category_items_delete_confirmation",
    "category_keyboard",
    "item_delete_confirmation",
    "item_actions_keyboard",
    "item_category_keyboard",
]
