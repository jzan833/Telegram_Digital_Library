"""Telegram routes for automatic content-type folders."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.types import CallbackQuery, InaccessibleMessage, Message

from telegram_library.application.services.items import ItemService
from telegram_library.application.services.library import (
    CONTENT_TYPE_VIEWS,
    LibraryBrowseService,
    canonical_content_kind,
)
from telegram_library.bot.keyboards.navigation import flow_cancel_keyboard
from telegram_library.bot.keyboards.types import (
    type_items_delete_confirmation,
    type_menu_keyboard,
    type_page_keyboard,
)
from telegram_library.localization.my import messages

router = Router(name="types")


@router.message(F.text == messages.MENU_TYPES)
async def type_menu_button(
    message: Message,
    library_browse_service: LibraryBrowseService | None,
) -> None:
    """Open automatic content-type folders from the main menu."""
    if library_browse_service is None:
        await message.answer(messages.SERVICE_NOT_READY)
        return
    await message.answer(_type_menu_text(), reply_markup=type_menu_keyboard())


@router.callback_query(F.data == "type:menu")
async def type_menu_callback(
    callback: CallbackQuery,
    library_browse_service: LibraryBrowseService | None,
) -> None:
    """Return from a type folder to the type menu."""
    await callback.answer()
    if library_browse_service is None or callback.message is None:
        if callback.message is not None:
            await callback.message.answer(messages.TYPE_FAILED)
        return
    await _send_type_menu(callback.message)


@router.callback_query(F.data.startswith("type:open:"))
async def type_open_callback(
    callback: CallbackQuery,
    library_browse_service: LibraryBrowseService | None,
) -> None:
    """Open the first page of one automatic type folder."""
    kind = (callback.data or "").removeprefix("type:open:")
    await callback.answer()
    loading_message = (
        await callback.message.answer(messages.UI_LOADING) if callback.message is not None else None
    )
    await _send_type_page(
        callback.message,
        library_browse_service,
        callback.from_user.id,
        kind,
        page=1,
        loading_message=loading_message,
    )


@router.callback_query(F.data.startswith("type:delete:"))
async def type_delete_callback(
    callback: CallbackQuery,
    library_browse_service: LibraryBrowseService | None,
    item_service: ItemService | None,
) -> None:
    """Confirm and delete every item in one automatic type view."""
    message = callback.message
    parts = (callback.data or "").split(":")
    if message is None or item_service is None:
        await callback.answer(messages.ITEMS_DELETE_FAILED, show_alert=False)
        return
    if len(parts) == 3:
        content_kind = canonical_content_kind(parts[2])
        if content_kind not in dict(CONTENT_TYPE_VIEWS):
            await callback.answer(messages.TYPE_INVALID, show_alert=False)
            return
        await callback.answer()
        await _show_type_delete_confirmation(message, content_kind)
        return
    if len(parts) != 4:
        await callback.answer(messages.STALE_ACTION, show_alert=True)
        return
    action, content_kind = parts[2], canonical_content_kind(parts[3])
    if action == "cancel":
        await callback.answer()
        await _send_type_page(
            message,
            library_browse_service,
            callback.from_user.id,
            content_kind,
            page=1,
        )
        return
    if action != "confirm":
        await callback.answer(messages.STALE_ACTION, show_alert=True)
        return
    await callback.answer()
    result = await item_service.delete_content_kind(callback.from_user.id, content_kind)
    await message.answer(result.user_message, reply_markup=flow_cancel_keyboard())


@router.callback_query(F.data.startswith("type:page:"))
async def type_page_callback(
    callback: CallbackQuery,
    library_browse_service: LibraryBrowseService | None,
) -> None:
    """Render one owner-scoped page from a type-folder callback."""
    parts = (callback.data or "").split(":")
    if len(parts) != 4:
        await callback.answer(messages.STALE_ACTION, show_alert=True)
        return
    try:
        page = int(parts[3])
    except ValueError:
        await callback.answer(messages.STALE_ACTION, show_alert=True)
        return
    await callback.answer()
    loading_message = (
        await callback.message.answer(messages.UI_LOADING) if callback.message is not None else None
    )
    await _send_type_page(
        callback.message,
        library_browse_service,
        callback.from_user.id,
        parts[2],
        page=page,
        loading_message=loading_message,
    )


async def _send_type_menu(message: Message | InaccessibleMessage) -> None:
    await message.answer(_type_menu_text(), reply_markup=type_menu_keyboard())


def _type_menu_text() -> str:
    return "\n".join(part for part in (messages.TYPE_MENU_TITLE, messages.TYPE_MENU_HINT) if part)


async def _send_type_page(
    message: Message | InaccessibleMessage | None,
    service: LibraryBrowseService | None,
    owner_telegram_user_id: int,
    content_kind: str,
    *,
    page: int,
    loading_message: Message | None = None,
) -> None:
    if message is None or service is None:
        if message is not None:
            if loading_message is not None:
                await loading_message.edit_text(messages.SERVICE_NOT_READY)
            else:
                await message.answer(messages.SERVICE_NOT_READY)
        return
    result = await service.list_page(owner_telegram_user_id, content_kind, page=page)
    if not result.success:
        text = (
            messages.TYPE_INVALID if result.error_code == "invalid_type" else messages.TYPE_FAILED
        )
        if loading_message is not None:
            await loading_message.edit_text(text)
        else:
            await message.answer(text)
        return
    text = f"{result.title}\n{messages.TYPE_PAGE.format(page=result.page)}"
    if not result.items:
        text += f"\n\n{messages.TYPE_EMPTY}"
    markup = type_page_keyboard(result)
    if loading_message is not None:
        await loading_message.edit_text(text, reply_markup=markup)
    else:
        await message.answer(text, reply_markup=markup)


async def _show_type_delete_confirmation(
    message: Message | InaccessibleMessage,
    content_kind: str,
) -> None:
    text = messages.ITEMS_DELETE_CONFIRM
    markup = type_items_delete_confirmation(content_kind)
    if isinstance(message, Message):
        await message.edit_text(text, reply_markup=markup)
    else:
        await message.answer(text, reply_markup=markup)


__all__ = ["router"]
