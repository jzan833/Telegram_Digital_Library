"""The approved Burmese main menu for the personal library."""

from aiogram.types import KeyboardButton, ReplyKeyboardMarkup

from telegram_library.localization.my import messages


def main_menu_keyboard() -> ReplyKeyboardMarkup:
    """Build a color-cued, two-column menu that is easy to scan on mobile."""
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=messages.MENU_SAVE),
            ],
            [
                KeyboardButton(text=messages.MENU_LIBRARY),
                KeyboardButton(text=messages.MENU_SEARCH),
            ],
            [
                KeyboardButton(text=messages.MENU_RECENT),
                KeyboardButton(text=messages.MENU_TYPES),
            ],
            [
                KeyboardButton(text=messages.MENU_TAGS),
                KeyboardButton(text=messages.MENU_HELP),
            ],
        ],
        resize_keyboard=True,
        is_persistent=True,
        input_field_placeholder=messages.MENU_PLACEHOLDER,
    )


__all__ = ["main_menu_keyboard"]
