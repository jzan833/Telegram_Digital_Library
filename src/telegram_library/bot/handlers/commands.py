"""Command handlers that are not part of onboarding."""

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from telegram_library.bot.keyboards.main_menu import main_menu_keyboard
from telegram_library.localization.my import messages

router = Router(name="commands")


@router.message(Command("cancel"))
async def cancel_command(message: Message, state: FSMContext) -> None:
    """Clear any active multi-step interaction."""
    await state.clear()
    await message.answer(messages.CANCELLED, reply_markup=main_menu_keyboard())


@router.callback_query(F.data == "flow:cancel")
async def cancel_flow_callback(callback: CallbackQuery, state: FSMContext) -> None:
    """Cancel a guided flow from its inline back button."""
    await callback.answer(messages.HOME_RETURNED)
    await state.clear()
    if callback.message is not None:
        await callback.message.answer(
            messages.HOME_RETURNED,
            reply_markup=main_menu_keyboard(),
        )
