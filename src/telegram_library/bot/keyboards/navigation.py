"""Shared navigation keyboards for Telegram flows and paginated lists."""

from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from telegram_library.localization.my import messages


def flow_cancel_keyboard() -> InlineKeyboardMarkup:
    """Give every one-message flow an inline way back to the main menu."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=messages.BACK_TO_MENU_BUTTON,
                    callback_data="flow:cancel",
                )
            ]
        ]
    )


def pagination_row(
    callback_prefix: str,
    *,
    page: int,
    has_next: bool,
) -> list[InlineKeyboardButton]:
    """Build the same previous/next row for every paginated list."""
    buttons: list[InlineKeyboardButton] = []
    if page > 1:
        buttons.append(
            InlineKeyboardButton(
                text=messages.PREVIOUS_PAGE,
                callback_data=f"{callback_prefix}:{page - 1}",
            )
        )
    if has_next:
        buttons.append(
            InlineKeyboardButton(
                text=messages.NEXT_PAGE,
                callback_data=f"{callback_prefix}:{page + 1}",
            )
        )
    return buttons


__all__ = ["flow_cancel_keyboard", "pagination_row"]
