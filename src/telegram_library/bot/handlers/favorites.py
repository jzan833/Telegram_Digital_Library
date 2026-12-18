"""Telegram handlers for adding, removing, and listing favorites."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, Message

from telegram_library.application.services.favorites import FavoriteOperationResult
from telegram_library.application.services.shell import BotApplicationService
from telegram_library.bot.keyboards.favorites import favorite_item_label
from telegram_library.localization.my import messages

router = Router(name="favorites")


@router.message(Command("favorite"))
async def favorite_command(
    message: Message,
    command: CommandObject,
    application_service: BotApplicationService,
) -> None:
    """Favorite an owner-owned item by UUID."""
    await application_service.handle_favorite_command(message, "favorite", command.args)


@router.message(Command("unfavorite"))
async def unfavorite_command(
    message: Message,
    command: CommandObject,
    application_service: BotApplicationService,
) -> None:
    """Remove an owner-owned item from favorites by UUID."""
    await application_service.handle_favorite_command(message, "unfavorite", command.args)


@router.message(Command("favorites"))
async def favorites_command(
    message: Message,
    command: CommandObject,
    application_service: BotApplicationService,
) -> None:
    """List the requesting user's favorite items with optional page number."""
    await application_service.handle_favorite_command(message, "favorites", command.args)


@router.message(F.text == messages.MENU_FAVORITES)
async def favorites_menu(
    message: Message,
    application_service: BotApplicationService,
) -> None:
    """Open the favorites page from the main menu."""
    await application_service.handle_favorite_command(message, "favorites", None)


@router.callback_query(F.data.startswith("favorite:") | F.data.startswith("favorites:"))
async def favorite_callback(
    callback: CallbackQuery,
    application_service: BotApplicationService,
) -> None:
    """Route favorite actions and page navigation through the service boundary."""
    await application_service.handle_favorite_callback(callback)


def render_favorites(result: FavoriteOperationResult) -> str:
    """Render favorite results without exposing database errors or private fields."""
    if not result.success:
        error_code = result.error_code
        if error_code is None:
            return messages.FAVORITE_FAILED
        return {
            "item_not_found": messages.FAVORITE_ITEM_NOT_FOUND,
            "invalid_id": messages.FAVORITE_INVALID_ID,
            "invalid_page": messages.FAVORITE_INVALID_PAGE,
            "invalid_pagination": messages.FAVORITE_FAILED,
        }.get(error_code, messages.FAVORITE_FAILED)

    if not result.favorites:
        return messages.FAVORITE_EMPTY
    lines = [messages.FAVORITE_LIST_HEADER.format(page=result.page)]
    for row in result.favorites:
        lines.append(f"• {favorite_item_label(row)}")
    return "\n".join(lines)
