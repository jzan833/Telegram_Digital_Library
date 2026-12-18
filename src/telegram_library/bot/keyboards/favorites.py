"""Inline keyboards for favorite pages and item favorite actions."""

from __future__ import annotations

from typing import Any

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from telegram_library.bot.keyboards.navigation import pagination_row
from telegram_library.localization.my import messages


def favorite_item_label(row: dict[str, Any]) -> str:
    """Return readable metadata for a favorite without showing its UUID."""
    for key in ("filename", "caption", "url", "plain_text"):
        value = row.get(key)
        if value:
            label = " ".join(str(value).split())
            return label if len(label) <= 48 else label[:47].rstrip() + "…"
    return str(row.get("content_kind", "item"))


def favorite_page_keyboard(
    favorite_rows: list[dict[str, Any]],
    *,
    page: int,
    has_next: bool,
) -> InlineKeyboardMarkup:
    """Build owner-validated item and pagination callback values."""
    rows: list[list[InlineKeyboardButton]] = []
    for row in favorite_rows:
        item_id = row.get("item_id") or row.get("id")
        if item_id is None:
            continue
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"📄 {favorite_item_label(row)}",
                    callback_data=f"item:{item_id}",
                ),
                InlineKeyboardButton(
                    text=messages.FAVORITE_REMOVE_BUTTON,
                    callback_data=f"favorite:remove:{item_id}",
                ),
            ]
        )

    navigation = pagination_row(
        "favorites:page",
        page=page,
        has_next=has_next,
    )
    if navigation:
        rows.append(navigation)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def favorite_action_keyboard(item_id: str, *, is_favorite: bool) -> InlineKeyboardMarkup:
    """Build a single owner-validated favorite toggle button."""
    action = "remove" if is_favorite else "add"
    label = messages.FAVORITE_REMOVE_BUTTON if is_favorite else messages.FAVORITE_ADD_BUTTON
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=label,
                    callback_data=f"favorite:{action}:{item_id}",
                )
            ]
        ]
    )
