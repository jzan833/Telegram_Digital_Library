"""Inline keyboards for the low-friction tag flow."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from telegram_library.bot.keyboards.navigation import pagination_row
from telegram_library.localization.my import messages


def tag_menu_keyboard(tag_rows: Sequence[dict[str, Any]]) -> InlineKeyboardMarkup:
    """Show tag names as buttons so users do not need to copy tag UUIDs."""
    rows = [
        [
            InlineKeyboardButton(
                text=f"🏷️ {tag['name']}",
                callback_data=f"tag:select:{tag['id']}",
            )
        ]
        for tag in tag_rows
    ]
    rows.append(
        [
            InlineKeyboardButton(
                text=messages.TAG_ADD_BUTTON,
                callback_data="tag:add",
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def tag_actions_keyboard(
    tag_id: str,
    items: Sequence[dict[str, Any]] | None = None,
    *,
    page: int = 1,
    has_next: bool = False,
) -> InlineKeyboardMarkup:
    """Show tagged items first, then rename/delete actions for one tag."""
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(
                text=f"{_item_icon(item)} {_item_label(item)}",
                callback_data=f"item:{item['id']}",
            )
        ]
        for item in items or []
        if item.get("id") is not None
    ]
    navigation = pagination_row(
        f"tag:items:{tag_id}",
        page=page,
        has_next=has_next,
    )
    if navigation:
        rows.append(navigation)
    rows.extend(
        [
            [
                InlineKeyboardButton(
                    text=messages.TAG_RENAME_BUTTON,
                    callback_data=f"tag:rename:{tag_id}",
                ),
                InlineKeyboardButton(
                    text=messages.TAG_DELETE_BUTTON,
                    callback_data=f"tag:delete:{tag_id}",
                ),
            ],
        ]
    )
    rows.append(
        [
            InlineKeyboardButton(
                text=messages.TAG_BACK_BUTTON,
                callback_data="tag:menu",
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _item_label(item: dict[str, Any]) -> str:
    """Prefer the original filename, then the saved text metadata."""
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
    }.get(str(item.get("content_kind", "")), "📄")


def item_tag_button(item_id: str) -> InlineKeyboardMarkup:
    """Attach one short action to a newly saved item."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=messages.TAG_ITEM_BUTTON,
                    callback_data=f"tag:item:{item_id}",
                )
            ]
        ]
    )


def item_tag_picker_keyboard(
    item_id: str,
    tag_rows: Sequence[dict[str, Any]],
) -> InlineKeyboardMarkup:
    """Let the user assign an existing tag without seeing any tag ID."""
    rows = [
        [
            InlineKeyboardButton(
                text=f"🏷️ {tag['name']}",
                callback_data=f"tag:assign:{item_id}:{tag['id']}",
            )
        ]
        for tag in tag_rows
    ]
    rows.append(
        [
            InlineKeyboardButton(
                text=messages.TAG_ADD_BUTTON,
                callback_data=f"tag:add-item:{item_id}",
            )
        ]
    )
    rows.append(
        [
            InlineKeyboardButton(
                text=messages.TAG_BACK_BUTTON,
                callback_data="tag:menu",
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


__all__ = [
    "item_tag_button",
    "item_tag_picker_keyboard",
    "tag_actions_keyboard",
    "tag_menu_keyboard",
]
