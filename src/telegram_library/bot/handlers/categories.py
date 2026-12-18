"""Telegram routes for owner-scoped category organization."""

from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from telegram_library.application.services.shell import BotApplicationService
from telegram_library.bot.states import LibraryFlow
from telegram_library.localization.my import messages

router = Router(name="categories")


@router.message(F.text == messages.MENU_LIBRARY)
@router.message(F.text == messages.MENU_CATEGORIES)
async def categories_menu(
    message: Message,
    application_service: BotApplicationService,
) -> None:
    """Open categories when the approved main-menu button is selected."""
    await application_service.handle_category_command(message, "categories")


@router.message(Command("categories"))
async def categories_command(
    message: Message,
    command: CommandObject,
    application_service: BotApplicationService,
) -> None:
    """Browse root categories or a category branch by UUID."""
    await application_service.handle_category_command(message, "categories", command.args)


@router.message(Command("category_new"))
async def category_new_command(
    message: Message,
    command: CommandObject,
    application_service: BotApplicationService,
) -> None:
    """Create a root or nested category."""
    await application_service.handle_category_command(message, "category_new", command.args)


@router.message(Command("category_rename"))
async def category_rename_command(
    message: Message,
    command: CommandObject,
    application_service: BotApplicationService,
) -> None:
    """Rename one owner-owned category."""
    await application_service.handle_category_command(message, "category_rename", command.args)


@router.message(Command("category_delete"))
async def category_delete_command(
    message: Message,
    command: CommandObject,
    application_service: BotApplicationService,
) -> None:
    """Delete one category and apply the approved Inbox reassignment."""
    await application_service.handle_category_command(message, "category_delete", command.args)


@router.message(Command("category_assign"))
async def category_assign_command(
    message: Message,
    command: CommandObject,
    application_service: BotApplicationService,
) -> None:
    """Assign an owner-owned item to an owner-owned category."""
    await application_service.handle_category_command(message, "category_assign", command.args)


@router.callback_query(F.data.startswith("category:"))
async def category_callback(
    callback: CallbackQuery,
    state: FSMContext,
    application_service: BotApplicationService,
) -> None:
    """Route category callback values through the application boundary."""
    await application_service.handle_category_callback(callback, state)


@router.message(LibraryFlow.creating_category)
async def category_name_input(
    message: Message,
    state: FSMContext,
    application_service: BotApplicationService,
) -> None:
    """Receive one category name after the user presses the add button."""
    await application_service.handle_category_input(message, state)


@router.message(LibraryFlow.renaming_category)
async def category_rename_input(
    message: Message,
    state: FSMContext,
    application_service: BotApplicationService,
) -> None:
    """Receive one replacement name after the user presses rename."""
    await application_service.handle_category_input(message, state)
