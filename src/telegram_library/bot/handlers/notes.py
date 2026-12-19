"""Telegram command and text-input handlers for item notes."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InaccessibleMessage, Message

from telegram_library.application.services.notes import NoteOperationResult, NoteService
from telegram_library.bot.keyboards.categories import item_actions_keyboard
from telegram_library.bot.keyboards.navigation import flow_cancel_keyboard
from telegram_library.bot.keyboards.notes import item_note_keyboard, note_list_keyboard
from telegram_library.bot.states import LibraryFlow
from telegram_library.localization.my import messages

router = Router(name="notes")


@router.callback_query(F.data.startswith("note:"))
async def note_callback(
    callback: CallbackQuery,
    state: FSMContext,
    note_service: NoteService | None,
) -> None:
    """Handle simple note buttons while keeping UUIDs internal to callbacks."""
    await callback.answer(messages.UI_LOADING)
    user = callback.from_user
    callback_message = callback.message
    if note_service is None or user is None or callback_message is None:
        return

    parts = (callback.data or "").split(":")
    action = parts[1] if len(parts) > 1 else ""
    try:
        if action == "add" and len(parts) == 3:
            result = await note_service.list(user.id, parts[2])
            if not result.success:
                await callback_message.answer(_render_result(result))
                return
            await _start_note_input(
                callback,
                state,
                item_id=parts[2],
                action="add",
            )
            return

        if action == "list" and len(parts) == 3:
            result = await note_service.list(user.id, parts[2])
            if result.success:
                await _send_notes(callback_message, note_service, user.id, parts[2])
            else:
                await callback_message.answer(_render_result(result))
            return

        if action == "back" and len(parts) == 3:
            result = await note_service.list(user.id, parts[2])
            if not result.success:
                await callback_message.answer(_render_result(result))
                return
            await callback_message.answer(
                messages.ITEM_ACTIONS,
                reply_markup=item_actions_keyboard(parts[2]),
            )
            return

        if action in {"edit", "delete"} and len(parts) == 3:
            note_result = await note_service.get(user.id, parts[2])
            if not note_result.success or note_result.note is None:
                await callback_message.answer(_render_result(note_result))
                return
            item_id = str(note_result.note["item_id"])
            if action == "edit":
                await _start_note_input(
                    callback,
                    state,
                    item_id=item_id,
                    action="edit",
                    note_id=parts[2],
                )
                return
            result = await note_service.delete(
                user.id,
                item_id=item_id,
                note_id=parts[2],
            )
            if result.success:
                await _send_notes(callback_message, note_service, user.id, item_id)
            else:
                await callback_message.answer(_render_result(result))
            return
    except (TypeError, ValueError):
        await callback_message.answer(messages.NOTE_INVALID_ID)
        return

    await callback_message.answer(messages.STALE_ACTION)


async def _start_note_input(
    callback: CallbackQuery,
    state: FSMContext,
    *,
    item_id: str,
    action: str,
    note_id: str | None = None,
) -> None:
    """Store the opaque callback target and ask for one note message."""
    await state.clear()
    await state.set_state(LibraryFlow.adding_note)
    await state.update_data(note_action=action, note_item_id=item_id, note_id=note_id)
    if callback.message is not None:
        await callback.message.answer(
            messages.NOTE_ADD_PROMPT if action == "add" else messages.NOTE_EDIT_PROMPT,
            reply_markup=flow_cancel_keyboard(),
        )


@router.message(Command("notes"))
async def notes_list_command(
    message: Message,
    command: CommandObject,
    note_service: NoteService | None,
) -> None:
    """List all notes attached to one owner-scoped item."""
    user = message.from_user
    item_id = (command.args or "").strip()
    if note_service is None or user is None:
        await message.answer(messages.SERVICE_NOT_READY)
        return
    if not item_id:
        await message.answer(messages.NOTE_USAGE)
        return
    await _send_notes(message, note_service, user.id, item_id)


@router.message(Command("note_add"))
async def note_add_command(
    message: Message,
    command: CommandObject,
    state: FSMContext,
    note_service: NoteService | None,
) -> None:
    """Start a one-message flow for adding a note."""
    user = message.from_user
    item_id = (command.args or "").strip()
    if note_service is None or user is None:
        await message.answer(messages.SERVICE_NOT_READY)
        return
    if not item_id or len(item_id.split()) != 1:
        await message.answer(messages.NOTE_USAGE)
        return

    result = await note_service.list(user.id, item_id)
    if not result.success:
        await message.answer(_render_result(result))
        return
    await state.clear()
    await state.set_state(LibraryFlow.adding_note)
    await state.update_data(note_action="add", note_item_id=item_id)
    await message.answer(messages.NOTE_ADD_PROMPT, reply_markup=flow_cancel_keyboard())


@router.message(Command("note_edit"))
async def note_edit_command(
    message: Message,
    command: CommandObject,
    state: FSMContext,
    note_service: NoteService | None,
) -> None:
    """Start a one-message flow for editing an item note."""
    user = message.from_user
    values = (command.args or "").split()
    if note_service is None or user is None:
        await message.answer(messages.SERVICE_NOT_READY)
        return
    if len(values) != 2:
        await message.answer(messages.NOTE_USAGE)
        return

    result = await note_service.list(user.id, values[0])
    if not result.success:
        await message.answer(_render_result(result))
        return
    await state.clear()
    await state.set_state(LibraryFlow.adding_note)
    await state.update_data(note_action="edit", note_item_id=values[0], note_id=values[1])
    await message.answer(messages.NOTE_EDIT_PROMPT, reply_markup=flow_cancel_keyboard())


@router.message(Command("note_delete"))
async def note_delete_command(
    message: Message,
    command: CommandObject,
    note_service: NoteService | None,
) -> None:
    """Delete one note after owner and item checks."""
    user = message.from_user
    values = (command.args or "").split()
    if note_service is None or user is None:
        await message.answer(messages.SERVICE_NOT_READY)
        return
    if len(values) != 2:
        await message.answer(messages.NOTE_USAGE)
        return
    result = await note_service.delete(
        user.id,
        item_id=values[0],
        note_id=values[1],
    )
    await message.answer(_render_result(result))


@router.message(LibraryFlow.adding_note)
async def receive_note_body(
    message: Message,
    state: FSMContext,
    note_service: NoteService | None,
) -> None:
    """Complete add/edit after receiving one plain-text note body."""
    user = message.from_user
    body = (message.text or "").strip()
    data = await state.get_data()
    item_id = data.get("note_item_id")
    action = data.get("note_action")
    if note_service is None or user is None:
        await message.answer(messages.SERVICE_NOT_READY)
        return
    if not body:
        await message.answer(messages.NOTE_BODY_REQUIRED)
        return
    if not isinstance(item_id, str) or action not in {"add", "edit"}:
        await state.clear()
        await message.answer(messages.NOTE_FAILED)
        return

    if action == "add":
        result = await note_service.create(user.id, item_id=item_id, body=body)
    else:
        note_id = data.get("note_id")
        result = await note_service.update(
            user.id,
            item_id=item_id,
            note_id=str(note_id or ""),
            body=body,
        )
    await state.clear()
    await message.answer(_render_result(result))
    if result.success:
        await _send_notes(message, note_service, user.id, item_id)


async def _send_notes(
    message: Message | InaccessibleMessage,
    note_service: NoteService,
    owner_id: int,
    item_id: str,
) -> None:
    """Render a note list without exposing notes from another owner."""
    result = await note_service.list(owner_id, item_id)
    if not result.success:
        await message.answer(_render_result(result))
        return
    if not result.notes:
        await message.answer(messages.NOTE_EMPTY, reply_markup=item_note_keyboard(item_id))
        return
    lines = [messages.NOTE_LIST_HEADER]
    lines.extend(f"• {index}. {note['body']}" for index, note in enumerate(result.notes, start=1))
    await message.answer(
        "\n".join(lines),
        reply_markup=note_list_keyboard(item_id, result.notes),
    )


def _render_result(result: NoteOperationResult) -> str:
    """Translate safe service result codes into Burmese user messages."""
    if result.success:
        if result.note is not None:
            return messages.NOTE_SAVED
        return messages.NOTE_DELETED
    return {
        "item_not_found": messages.NOTE_ITEM_NOT_FOUND,
        "note_not_found": messages.NOTE_NOT_FOUND,
        "invalid_body_or_id": messages.NOTE_INVALID_BODY,
        "invalid_pagination_or_id": messages.NOTE_INVALID_ID,
        "invalid_id": messages.NOTE_INVALID_ID,
    }.get(result.error_code or "", messages.NOTE_FAILED)


__all__ = ["router"]
