"""Callback-query routing for inline keyboard interactions."""

from aiogram import Router
from aiogram.types import CallbackQuery

from telegram_library.application.services.shell import BotApplicationService

router = Router(name="callbacks")


@router.callback_query()
async def callback_query(
    callback: CallbackQuery,
    application_service: BotApplicationService,
) -> None:
    """Route callback data through the application-service boundary."""
    await application_service.handle_callback(callback)
