"""Inline keyboards for automatic content-type folders."""

from __future__ import annotations

from typing import Any

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from telegram_library.application.services.library import CONTENT_TYPE_VIEWS, LibraryPage
from telegram_library.bot.keyboards.navigation import pagination_row
from telegram_library.localization.my import messages


def type_menu_keyboard() -> InlineKeyboardMarkup:
    """Show readable automatic type folders with stable callback identifiers."""
    rows = [
        [InlineKeyboardButton(text=label, callback_data=f"type:open:{kind}")]
        for kind, label in CONTENT_TYPE_VIEWS
    ]
    rows.append(
        [
            InlineKeyboardButton(
                text=messages.BACK_TO_MENU_BUTTON,
                callback_data="category:root",
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def type_items_delete_confirmation(content_kind: str) -> InlineKeyboardMarkup:
    """Build a confirmation keyboard for deleting one automatic type view."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=messages.ITEMS_DELETE_CONFIRM_BUTTON,
                    callback_data=f"type:delete:confirm:{content_kind}",
                ),
                InlineKeyboardButton(
                    text=messages.ITEMS_DELETE_CANCEL_BUTTON,
                    callback_data=f"type:delete:cancel:{content_kind}",
                ),
            ]
        ]
    )


def type_page_keyboard(page: LibraryPage) -> InlineKeyboardMarkup:
    """Show type-folder items and the shared pagination/home controls."""
    rows: list[list[InlineKeyboardButton]] = []
    for item in page.items:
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
        f"type:page:{page.content_kind}",
        page=page.page,
        has_next=page.has_next,
    )
    if navigation:
        rows.append(navigation)
    if page.items:
        rows.append(
            [
                InlineKeyboardButton(
                    text=messages.ITEMS_DELETE_ALL_BUTTON,
                    callback_data=f"type:delete:{page.content_kind}",
                )
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(
                text=messages.TYPE_BACK_BUTTON,
                callback_data="type:menu",
            ),
            InlineKeyboardButton(
                text=messages.ITEM_HOME_BUTTON,
                callback_data="flow:cancel",
            ),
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


__all__ = [
    "type_items_delete_confirmation",
    "type_menu_keyboard",
    "type_page_keyboard",
]
