"""Onboarding and help handlers."""

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import Message

from telegram_library.application.policies import DatabaseApplicationError
from telegram_library.application.services.onboarding import OnboardingService
from telegram_library.bot.keyboards.main_menu import main_menu_keyboard
from telegram_library.localization.my import messages

router = Router(name="start")


@router.message(Command("start"))
async def start_command(
    message: Message,
    onboarding_service: OnboardingService | None,
) -> None:
    """Create or reopen only the Telegram identity attached to this message."""
    user = message.from_user
    if onboarding_service is None or user is None:
        await message.answer(messages.SERVICE_NOT_READY)
        return

    try:
        await onboarding_service.start(
            user.id,
            username=user.username,
            first_name=user.first_name,
            last_name=user.last_name,
        )
    except DatabaseApplicationError:
        await message.answer(messages.ONBOARDING_ERROR)
        return

    await message.answer(messages.START_GUIDANCE, reply_markup=main_menu_keyboard())


@router.message(Command("help"))
async def help_command(message: Message) -> None:
    """Explain the approved MVP capabilities in Burmese."""
    await message.answer(messages.HELP_GUIDANCE, reply_markup=main_menu_keyboard())


@router.message(F.text == messages.MENU_SAVE)
async def save_menu_button(message: Message) -> None:
    """Explain the primary save action before the user sends content."""
    await message.answer(messages.SAVE_GUIDANCE, reply_markup=main_menu_keyboard())


@router.message(F.text == messages.MENU_HELP)
async def help_menu_button(message: Message) -> None:
    """Open the short help guide from the primary menu."""
    await message.answer(messages.HELP_GUIDANCE, reply_markup=main_menu_keyboard())
