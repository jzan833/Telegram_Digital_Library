"""Message routing for Telegram content ingestion."""

from aiogram import Router
from aiogram.types import Message, Update

from telegram_library.application.services.shell import BotApplicationService

router = Router(name="content")


@router.message()
async def content_message(
    message: Message,
    application_service: BotApplicationService,
    event_update: Update | None = None,
) -> None:
    """Route supported and unsupported messages through the service boundary."""
    if event_update is None:
        await application_service.handle_content(message, media_group_id=message.media_group_id)
    else:
        await application_service.handle_content(
            message,
            telegram_update_id=event_update.update_id,
            media_group_id=message.media_group_id,
        )
