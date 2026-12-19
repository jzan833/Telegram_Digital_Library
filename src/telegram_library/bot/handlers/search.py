"""Telegram routes for simple owner-scoped metadata search."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    InaccessibleMessage,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from telegram_library.application.policies import DatabaseApplicationError
from telegram_library.application.services.categories import CategoryService
from telegram_library.application.services.search import SEARCH_PAGE_SIZE, SearchPage, SearchService
from telegram_library.bot.keyboards.categories import category_display_name
from telegram_library.bot.keyboards.navigation import flow_cancel_keyboard, pagination_row
from telegram_library.bot.states import LibraryFlow
from telegram_library.localization.my import messages

router = Router(name="search")


@router.message(F.text == messages.MENU_SEARCH)
async def search_menu_button(message: Message, state: FSMContext) -> None:
    """Start search from the main menu without requiring an ID or syntax."""
    await state.set_state(LibraryFlow.searching)
    await message.answer(messages.SEARCH_PROMPT, reply_markup=flow_cancel_keyboard())


@router.message(Command("search"))
async def search_command(
    message: Message,
    command: CommandObject,
    state: FSMContext,
    search_service: SearchService | None,
    category_service: CategoryService | None,
) -> None:
    """Start search or immediately search optional command text."""
    query = (command.args or "").strip()
    await state.set_state(LibraryFlow.searching)
    if not query:
        await message.answer(messages.SEARCH_PROMPT, reply_markup=flow_cancel_keyboard())
        return
    await _send_search_page(message, state, search_service, category_service, query, page=1)


@router.message(LibraryFlow.searching, F.text)
async def search_input(
    message: Message,
    state: FSMContext,
    search_service: SearchService | None,
    category_service: CategoryService | None,
) -> None:
    """Search the text sent after the simple search prompt."""
    await _send_search_page(
        message,
        state,
        search_service,
        category_service,
        message.text or "",
        page=1,
    )


@router.callback_query(F.data.startswith("search:page:"))
async def search_page_callback(
    callback: CallbackQuery,
    state: FSMContext,
    search_service: SearchService | None,
    category_service: CategoryService | None,
) -> None:
    """Render a search page using the query held in the user's FSM state."""
    await callback.answer(messages.UI_LOADING)
    callback_message = callback.message
    page = _parse_page((callback.data or "").rsplit(":", 1)[-1])
    query = (await state.get_data()).get("search_query")
    if page is None or callback_message is None or not isinstance(query, str):
        if callback_message is not None:
            await callback_message.answer(messages.SEARCH_INVALID_PAGE)
        return
    await _send_search_page(
        callback_message,
        state,
        search_service,
        category_service,
        query,
        page=page,
        owner_id=callback.from_user.id,
        loading_message=(callback_message if isinstance(callback_message, Message) else None),
    )


async def _send_search_page(
    message: Message | InaccessibleMessage,
    state: FSMContext,
    search_service: SearchService | None,
    category_service: CategoryService | None,
    query: str,
    *,
    page: int,
    owner_id: int | None = None,
    loading_message: Message | None = None,
) -> None:
    """Fetch and render search results while keeping rules in the service."""
    if search_service is None:
        if loading_message is not None:
            await loading_message.edit_text(messages.SERVICE_NOT_READY)
        else:
            await message.answer(messages.SERVICE_NOT_READY)
        return

    if owner_id is None:
        if not isinstance(message, Message):
            if loading_message is not None:
                await loading_message.edit_text(messages.SERVICE_NOT_READY)
            else:
                await message.answer(messages.SERVICE_NOT_READY)
            return
        message_user = message.from_user
        if message_user is None:
            if loading_message is not None:
                await loading_message.edit_text(messages.SERVICE_NOT_READY)
            else:
                await message.answer(messages.SERVICE_NOT_READY)
            return
        owner_id = message_user.id
    result = await search_service.search(
        owner_id,
        query,
        page=page,
        page_size=SEARCH_PAGE_SIZE,
    )
    if not result.success:
        text = _search_error_message(result.error_code)
        if loading_message is not None:
            await loading_message.edit_text(text)
        else:
            await message.answer(text)
        return

    await state.update_data(search_query=result.query)
    folders = []
    if category_service is not None:
        try:
            folders = await category_service.search(owner_id, result.query)
        except (DatabaseApplicationError, TypeError, ValueError):
            folders = []
    if not result.items:
        text = _search_text(result, folders, page)
        markup = _search_keyboard(result, folders)
        if loading_message is not None:
            await loading_message.edit_text(text, reply_markup=markup)
        else:
            await message.answer(text, reply_markup=markup)
        return

    lines = [_search_text(result, folders, page)]
    lines.extend(f"• {_result_label(item)}" for item in result.items)
    text = "\n".join(lines)
    markup = _search_keyboard(result, folders)
    if loading_message is not None:
        await loading_message.edit_text(text, reply_markup=markup)
    else:
        await message.answer(text, reply_markup=markup)


def _search_keyboard(
    result: SearchPage,
    folders: list[dict[str, object]] | None = None,
) -> InlineKeyboardMarkup | None:
    """Build item retrieval and pagination buttons without exposing UUID text."""
    rows = [
        [
            InlineKeyboardButton(
                text=f"📁 {category_display_name(folder)}",
                callback_data=f"category:detail:{folder['id']}",
            )
        ]
        for folder in folders or []
    ] + [
        [
            InlineKeyboardButton(
                text=f"{_result_icon(item)} {_result_label(item)}",
                callback_data=f"item:{item['item_id']}",
            )
        ]
        for item in result.items
        if item.get("item_id") is not None
    ]
    navigation = pagination_row(
        "search:page",
        page=result.page,
        has_next=result.has_next,
    )
    if navigation:
        rows.append(navigation)
    rows.append(
        [
            InlineKeyboardButton(
                text=messages.BACK_TO_MENU_BUTTON,
                callback_data="flow:cancel",
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows) if rows else None


def _search_text(
    result: SearchPage,
    folders: list[dict[str, object]],
    page: int,
) -> str:
    lines = [messages.SEARCH_TITLE, messages.SEARCH_PAGE.format(page=page)]
    if folders:
        lines.extend(
            [
                messages.FOLDER_SEARCH_HEADER,
                messages.SEARCH_FOLDER_HINT,
                *[f"• 📁 {category_display_name(folder)}" for folder in folders],
            ]
        )
    if not result.items:
        lines.append(messages.SEARCH_EMPTY if page == 1 else messages.SEARCH_PAGE_EMPTY)
    return "\n".join(lines)


def _result_label(item: dict[str, object]) -> str:
    """Create a readable result label from approved metadata only."""
    for key in ("filename", "caption", "url", "plain_text", "notes", "category_names", "tag_names"):
        value = item.get(key)
        if value:
            return _truncate(" ".join(str(value).split()), 48)
    return str(item.get("content_kind", "item"))


def _result_icon(item: dict[str, object]) -> str:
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


def _truncate(value: str, max_length: int) -> str:
    """Keep result button labels compact."""
    return value if len(value) <= max_length else value[: max_length - 1].rstrip() + "…"


def _parse_page(value: str | None) -> int | None:
    """Accept only positive page numbers from internal callback data."""
    if value is None or not value.strip():
        return None
    try:
        page = int(value.strip())
    except ValueError:
        return None
    return page if page > 0 else None


def _search_error_message(error_code: str | None) -> str:
    """Map safe service errors to Burmese user-facing text."""
    return {
        "invalid_query": messages.SEARCH_QUERY_INVALID,
        "invalid_page": messages.SEARCH_INVALID_PAGE,
        "database": messages.SEARCH_FAILED,
    }.get(error_code or "", messages.SEARCH_FAILED)


__all__ = ["router"]
