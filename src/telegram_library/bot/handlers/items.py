"""Telegram routes for item retrieval and detail callbacks."""

from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from telegram_library.application.services.shell import BotApplicationService
from telegram_library.localization.my import messages

router = Router(name="items")


@router.callback_query(
    F.data.startswith("item:") | F.data.startswith("retrieve:") | F.data.startswith("itemcat:")
)
async def item_callback(
    callback: CallbackQuery,
    state: FSMContext,
    application_service: BotApplicationService,
) -> None:
    """Route owner-validated item callback data to the application service."""
    await application_service.handle_item_callback(callback, state)


@router.message(Command("item"))
async def item_command(
    message: Message,
    command: CommandObject,
    application_service: BotApplicationService,
) -> None:
    """Retrieve an item by UUID for local testing and future item buttons."""
    if not command.args:
        await message.answer(messages.ITEM_ID_REQUIRED)
        return
    await application_service.handle_item_command(message, command.args.strip())
