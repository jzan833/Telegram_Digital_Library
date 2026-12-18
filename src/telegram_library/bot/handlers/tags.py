"""Telegram command handlers for tags."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InaccessibleMessage, Message

from telegram_library.application.policies import require_uuid
from telegram_library.application.services.tags import TagOperationResult, TagService
from telegram_library.bot.keyboards.navigation import flow_cancel_keyboard
from telegram_library.bot.keyboards.tags import (
    item_tag_picker_keyboard,
    tag_actions_keyboard,
    tag_menu_keyboard,
)
from telegram_library.bot.states import LibraryFlow
from telegram_library.localization.my import messages

router = Router(name="tags")


@router.message(Command("tag", "tags"))
async def tag_command(
    message: Message,
    command: CommandObject,
    tag_service: TagService | None,
) -> None:
    """Parse tag commands and delegate business rules to the application service."""
    user = message.from_user
    if tag_service is None or user is None:
        await message.answer(messages.SERVICE_NOT_READY)
        return

    args = (command.args or "").strip()
    if not args:
        await _send_tag_menu(message, tag_service, user.id)
        return

    action, separator, value = args.partition(" ")
    action = action.casefold() if action else "help"
    value = value.strip() if separator else ""

    if action in {"list", "menu"} and not value:
        await _send_tag_menu(message, tag_service, user.id)
        return
    elif action == "add" and value:
        result = await tag_service.create(user.id, name=value)
    elif action == "rename":
        try:
            tag_id, name = _parse_id_and_name(value)
        except ValueError:
            await message.answer(messages.TAG_USAGE)
            return
        result = await tag_service.rename(user.id, tag_id, name=name)
    elif action == "remove" and len(value.split()) == 1:
        result = await tag_service.remove(user.id, value)
    elif action in {"assign", "unassign"} and len(value.split()) == 2:
        item_id, tag_id = value.split()
        result = (
            await tag_service.assign(user.id, item_id=item_id, tag_id=tag_id)
            if action == "assign"
            else await tag_service.unassign(user.id, item_id=item_id, tag_id=tag_id)
        )
    elif action == "item" and len(value.split()) == 1:
        result = await tag_service.list_for_item(user.id, value)
    else:
        await message.answer(messages.TAG_USAGE)
        return

    await message.answer(_render_result(result, action))


@router.message(F.text == messages.MENU_TAGS)
async def tags_menu_button(message: Message, tag_service: TagService | None) -> None:
    """Open the tag menu from the Burmese main menu."""
    user = message.from_user
    if tag_service is None or user is None:
        await message.answer(messages.SERVICE_NOT_READY)
        return
    loading_message = await message.answer(messages.UI_LOADING)
    await _send_tag_menu(message, tag_service, user.id, loading_message=loading_message)


@router.callback_query(F.data.startswith("tag:"))
async def tag_callback(
    callback: CallbackQuery,
    state: FSMContext,
    tag_service: TagService | None,
) -> None:
    """Handle tag buttons without exposing tag IDs in the user flow."""
    await callback.answer()
    user = callback.from_user
    callback_message = callback.message
    if (
        tag_service is None
        or user is None
        or callback_message is None
        or not isinstance(callback_message, Message)
    ):
        return

    parts = (callback.data or "").split(":")
    action = parts[1] if len(parts) > 1 else ""
    if action == "menu":
        await _send_tag_menu(callback_message, tag_service, user.id)
        return
    if action == "add":
        await state.clear()
        await state.set_state(LibraryFlow.adding_tag)
        await callback_message.answer(
            messages.TAG_NAME_PROMPT,
            reply_markup=flow_cancel_keyboard(),
        )
        return
    if action == "add-item" and len(parts) == 3:
        item_id = _safe_uuid(parts[2])
        if item_id is None:
            await callback_message.answer(messages.TAG_ITEM_NOT_FOUND)
            return
        # The saved-item button should open the input prompt immediately. The
        # item is owner-validated again when the tag is assigned after input.
        await state.clear()
        await state.update_data(tag_item_id=item_id)
        await state.set_state(LibraryFlow.adding_tag)
        await callback_message.answer(
            messages.TAG_NAME_PROMPT,
            reply_markup=flow_cancel_keyboard(),
        )
        return
    if action == "item" and len(parts) == 3:
        await _send_item_tag_picker(callback_message, tag_service, user.id, parts[2])
        return
    if action == "select" and len(parts) == 3:
        tag_id = _safe_uuid(parts[2])
        if tag_id is None:
            await callback_message.answer(messages.TAG_NOT_FOUND)
            return
        loading_message = await callback_message.answer(messages.UI_LOADING)
        await _send_tag_detail(
            callback_message,
            tag_service,
            user.id,
            tag_id,
            page=1,
            loading_message=loading_message,
        )
        return
    if action == "items" and len(parts) == 4:
        tag_id = _safe_uuid(parts[2])
        try:
            page = int(parts[3])
        except ValueError:
            page = 0
        if tag_id is None or page < 1:
            await callback_message.answer(messages.TAG_NOT_FOUND)
            return
        loading_message = await callback_message.answer(messages.UI_LOADING)
        await _send_tag_detail(
            callback_message,
            tag_service,
            user.id,
            tag_id,
            page=page,
            loading_message=loading_message,
        )
        return
    if action == "rename" and len(parts) == 3:
        tag_id = _safe_uuid(parts[2])
        if tag_id is None:
            await callback_message.answer(messages.TAG_NOT_FOUND)
            return
        await state.clear()
        await state.update_data(tag_id=tag_id)
        await state.set_state(LibraryFlow.renaming_tag)
        await callback_message.answer(
            messages.TAG_RENAME_PROMPT,
            reply_markup=flow_cancel_keyboard(),
        )
        return
    if action == "delete" and len(parts) == 3:
        result = await tag_service.remove(user.id, parts[2])
        await callback_message.answer(_render_result(result, "remove"))
        if result.success:
            await _send_tag_menu(callback_message, tag_service, user.id)
        return
    if action == "assign" and len(parts) == 4:
        result = await tag_service.assign(
            user.id,
            item_id=parts[2],
            tag_id=parts[3],
        )
        if result.success:
            await callback_message.answer(_render_result(result, "assign"))
            await _send_tag_detail(callback_message, tag_service, user.id, parts[3], page=1)
        else:
            await callback_message.answer(messages.TAG_FAILED)
        return

    await callback_message.answer(messages.STALE_ACTION)


@router.message(LibraryFlow.adding_tag)
async def receive_tag_name(
    message: Message,
    state: FSMContext,
    tag_service: TagService | None,
) -> None:
    """Create a tag from one plain-text reply and optionally assign it immediately."""
    user = message.from_user
    if tag_service is None or user is None or not message.text:
        await message.answer(messages.TAG_INVALID_NAME)
        return

    result = await tag_service.create(user.id, name=message.text)
    data = await state.get_data()
    item_id = data.get("tag_item_id")
    await state.clear()
    if result.success and item_id and result.tag is not None:
        assigned = await tag_service.assign(
            user.id,
            item_id=str(item_id),
            tag_id=str(result.tag["id"]),
        )
        response = messages.TAG_CREATED_SIMPLE
        if assigned.success:
            response += "\n" + messages.TAG_ASSIGNED.format(name=result.tag["name"])
        await message.answer(response.format(name=result.tag["name"]))
    else:
        await message.answer(_render_result(result, "add"))
    await _send_tag_menu(message, tag_service, user.id)


@router.message(LibraryFlow.renaming_tag)
async def receive_tag_rename(
    message: Message,
    state: FSMContext,
    tag_service: TagService | None,
) -> None:
    """Rename a selected tag from one plain-text reply."""
    user = message.from_user
    data = await state.get_data()
    tag_id = data.get("tag_id")
    if tag_service is None or user is None or not message.text or not tag_id:
        await message.answer(messages.TAG_INVALID_NAME)
        return
    result = await tag_service.rename(user.id, str(tag_id), name=message.text)
    await state.clear()
    await message.answer(_render_result(result, "rename"))
    await _send_tag_menu(message, tag_service, user.id)


async def _send_tag_menu(
    message: Message | InaccessibleMessage,
    tag_service: TagService,
    owner_id: int,
    *,
    loading_message: Message | None = None,
) -> None:
    """Render the tag menu with names and buttons, never raw UUID instructions."""
    result = await tag_service.list(owner_id)
    if not result.success:
        if loading_message is not None:
            await loading_message.edit_text(messages.TAG_MENU_FAILED)
        else:
            await message.answer(messages.TAG_MENU_FAILED)
        return
    title = messages.TAG_MENU_TITLE
    if not result.tags:
        title += f"\n\n{messages.TAG_EMPTY}"
    markup = tag_menu_keyboard(result.tags)
    if loading_message is not None:
        await loading_message.edit_text(title, reply_markup=markup)
    else:
        await message.answer(title, reply_markup=markup)


async def _send_item_tag_picker(
    message: Message | InaccessibleMessage,
    tag_service: TagService,
    owner_id: int,
    item_id: str,
) -> None:
    """Show existing tags for assigning to one owner-validated item."""
    item_result = await tag_service.list_for_item(owner_id, item_id)
    if not item_result.success:
        await message.answer(messages.TAG_ITEM_NOT_FOUND)
        return
    result = await tag_service.list(owner_id)
    if not result.success:
        await message.answer(messages.TAG_MENU_FAILED)
        return
    await message.answer(
        messages.TAG_PICK_FOR_ITEM,
        reply_markup=item_tag_picker_keyboard(item_id, result.tags),
    )


async def _send_tag_detail(
    message: Message | InaccessibleMessage,
    tag_service: TagService,
    owner_id: int,
    tag_id: str,
    *,
    page: int,
    loading_message: Message | None = None,
) -> None:
    """Show the items under a tag so tags work as a real browsing tool."""
    result = await tag_service.list_items(owner_id, tag_id, page=page)
    if not result.success or result.tag is None:
        if loading_message is not None:
            await loading_message.edit_text(messages.TAG_NOT_FOUND)
        else:
            await message.answer(messages.TAG_NOT_FOUND)
        return
    text = (
        f"🏷️ {result.tag['name']}\n"
        f"{messages.TAG_ITEMS_HEADER}\n"
        f"{messages.TAG_PAGE.format(page=result.page)}"
    )
    if not result.items:
        text += f"\n\n{messages.TAG_ITEMS_EMPTY}"
    markup = tag_actions_keyboard(
        tag_id,
        result.items,
        page=result.page,
        has_next=result.has_next,
    )
    if loading_message is not None:
        await loading_message.edit_text(text, reply_markup=markup)
    else:
        await message.answer(text, reply_markup=markup)


def _safe_uuid(value: str) -> str | None:
    """Validate callback UUIDs before using them in service calls."""
    try:
        return str(require_uuid(value, "tag ID"))
    except ValueError:
        return None


def _parse_id_and_name(value: str) -> tuple[str, str]:
    """Parse a tag ID while preserving spaces in a renamed display name."""
    tag_id, separator, name = value.partition(" ")
    if not separator or not tag_id or not name.strip():
        raise ValueError("tag ID and name are required")
    return tag_id, name.strip()


def _render_result(result: TagOperationResult, action: str) -> str:
    """Render service results without putting Telegram text in the service layer."""
    if not result.success:
        if result.error_code is None:
            return messages.TAG_FAILED
        return {
            "invalid_name": messages.TAG_INVALID_NAME,
            "invalid_name_or_id": messages.TAG_INVALID_NAME,
            "invalid_id": messages.TAG_INVALID_ID,
            "invalid_pagination": messages.TAG_FAILED,
            "duplicate_name": messages.TAG_DUPLICATE,
            "item_not_found": messages.ITEM_NOT_FOUND,
            "not_found": messages.TAG_NOT_FOUND,
        }.get(result.error_code, messages.TAG_FAILED)

    if action in {"list", "item"}:
        if not result.tags:
            return messages.TAG_EMPTY
        return (
            messages.TAG_LIST_HEADER + "\n" + "\n".join(f"• 🏷️ {tag['name']}" for tag in result.tags)
        )

    name = result.tag.get("name") if result.tag else ""
    if action == "add" and result.tag is not None:
        return messages.TAG_CREATED.format(name=name, tag_id=result.tag["id"])
    if action == "rename":
        return messages.TAG_RENAMED.format(name=name)
    if action == "remove":
        return messages.TAG_REMOVED.format(name=name)
    if action == "assign":
        return messages.TAG_ASSIGNED.format(name=name)
    if action == "unassign":
        return messages.TAG_UNASSIGNED.format(name=name)
    return messages.TAG_FAILED
