"""Telegram routes for the owner-scoped recent-item view."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import (
    CallbackQuery,
    InaccessibleMessage,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from telegram_library.application.services.recent import RECENT_PAGE_SIZE, RecentPage, RecentService
from telegram_library.bot.keyboards.navigation import pagination_row
from telegram_library.localization.my import messages

router = Router(name="recent")


@router.message(F.text == messages.MENU_RECENT)
async def recent_menu_button(
    message: Message,
    recent_service: RecentService | None,
) -> None:
    """Open recent items from the approved Burmese main menu."""
    owner_id = message.from_user.id if message.from_user else None
    loading_message = await message.answer(messages.UI_LOADING)
    await _send_recent_page(
        message,
        recent_service,
        owner_id,
        1,
        loading_message=loading_message,
    )


@router.message(Command("recent"))
async def recent_command(
    message: Message,
    command: CommandObject,
    recent_service: RecentService | None,
) -> None:
    """Open a requested recent-items page, defaulting to the first page."""
    page = _parse_page(command.args)
    if page is None:
        await message.answer(messages.RECENT_INVALID_PAGE)
        return
    owner_id = message.from_user.id if message.from_user else None
    await _send_recent_page(message, recent_service, owner_id, page)


@router.callback_query(F.data.startswith("recent:page:"))
async def recent_page_callback(
    callback: CallbackQuery,
    recent_service: RecentService | None,
) -> None:
    """Render a page selected by an owner-facing recent pagination button."""
    page = _parse_page((callback.data or "").rsplit(":", 1)[-1])
    callback_message = callback.message
    if page is None or callback_message is None:
        await callback.answer(messages.RECENT_INVALID_PAGE, show_alert=False)
        return
    user_id = callback.from_user.id if callback.from_user else None
    await callback.answer()
    loading_message = await callback_message.answer(messages.UI_LOADING)
    await _send_recent_page(
        callback_message,
        recent_service,
        user_id,
        page,
        loading_message=loading_message,
    )


async def _send_recent_page(
    message: Message | InaccessibleMessage,
    recent_service: RecentService | None,
    owner_id: int | None,
    page: int,
    loading_message: Message | None = None,
) -> None:
    """Fetch and render one page while keeping database rules in the service."""
    if recent_service is None or owner_id is None:
        if loading_message is not None:
            await loading_message.edit_text(messages.SERVICE_NOT_READY)
        else:
            await message.answer(messages.SERVICE_NOT_READY)
        return

    result = await recent_service.list(
        owner_id,
        limit=RECENT_PAGE_SIZE,
        offset=(page - 1) * RECENT_PAGE_SIZE,
    )
    if not result.success:
        if loading_message is not None:
            await loading_message.edit_text(messages.RECENT_FAILED)
        else:
            await message.answer(messages.RECENT_FAILED)
        return
    if not result.items:
        text = messages.RECENT_EMPTY if page == 1 else messages.RECENT_PAGE_EMPTY
        markup = _recent_keyboard(result, page)
        if loading_message is not None:
            await loading_message.edit_text(text, reply_markup=markup)
        else:
            await message.answer(text, reply_markup=markup)
        return

    lines = [messages.RECENT_TITLE, messages.RECENT_PAGE.format(page=page)]
    for item in result.items:
        lines.append(f"• {_item_label(item)}")
    text = "\n".join(lines)
    markup = _recent_keyboard(result, page)
    if loading_message is not None:
        await loading_message.edit_text(text, reply_markup=markup)
    else:
        await message.answer(text, reply_markup=markup)


def _recent_keyboard(result: RecentPage, page: int) -> InlineKeyboardMarkup | None:
    """Build retrieval buttons and page navigation for one recent page."""
    rows = [
        [
            InlineKeyboardButton(
                text=f"📄 {_truncate(_item_label(item), 48)}",
                callback_data=f"item:{item['id']}",
            )
        ]
        for item in result.items
        if item.get("id") is not None
    ]
    navigation = pagination_row(
        "recent:page",
        page=page,
        has_next=result.has_next,
    )
    if navigation:
        rows.append(navigation)
    return InlineKeyboardMarkup(inline_keyboard=rows) if rows else None


def _item_label(item: dict[str, object]) -> str:
    """Create a short user-facing label without exposing database internals."""
    value = item.get("caption") or item.get("url") or item.get("plain_text")
    label = " ".join(str(value).split()) if value else str(item.get("content_kind", "item"))
    return _truncate(label, 48)


def _truncate(value: str, max_length: int) -> str:
    """Keep Telegram button text within a compact readable length."""
    return value if len(value) <= max_length else value[: max_length - 1].rstrip() + "…"


def _parse_page(value: str | None) -> int | None:
    """Accept only positive integer page numbers from Telegram input."""
    if value is None or not value.strip():
        return 1
    try:
        page = int(value.strip())
    except ValueError:
        return None
    return page if page > 0 else None


__all__ = ["router"]
