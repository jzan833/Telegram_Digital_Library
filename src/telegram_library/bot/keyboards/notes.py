"""Inline keyboards for the low-friction item-note flow."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from telegram_library.localization.my import messages


def item_note_keyboard(item_id: str) -> InlineKeyboardMarkup:
    """Show note actions immediately after an item is saved or retrieved."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=messages.NOTE_ADD_BUTTON,
                    callback_data=f"note:add:{item_id}",
                ),
                InlineKeyboardButton(
                    text=messages.NOTE_LIST_BUTTON,
                    callback_data=f"note:list:{item_id}",
                ),
            ]
        ]
    )


def note_list_keyboard(
    item_id: str,
    note_rows: Sequence[dict[str, Any]],
) -> InlineKeyboardMarkup:
    """Show edit/delete actions without exposing item or note IDs as text."""
    rows: list[list[InlineKeyboardButton]] = []
    for index, note in enumerate(note_rows, start=1):
        note_id = str(note["id"])
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{messages.NOTE_EDIT_BUTTON} {index}",
                    callback_data=f"note:edit:{note_id}",
                ),
                InlineKeyboardButton(
                    text=f"{messages.NOTE_DELETE_BUTTON} {index}",
                    callback_data=f"note:delete:{note_id}",
                ),
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(
                text=messages.NOTE_ADD_BUTTON,
                callback_data=f"note:add:{item_id}",
            )
        ]
    )
    rows.append(
        [
            InlineKeyboardButton(
                text=messages.NOTE_BACK_BUTTON,
                callback_data=f"note:back:{item_id}",
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


__all__ = ["item_note_keyboard", "note_list_keyboard"]
