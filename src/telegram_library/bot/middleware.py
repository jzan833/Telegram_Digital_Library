"""Middleware shared by Telegram update handlers."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, User


class TelegramUserContextMiddleware(BaseMiddleware):
    """Expose the authenticated Telegram user ID to downstream handlers/services."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user = data.get("event_from_user")
        if isinstance(user, User):
            data["telegram_user_id"] = user.id
        return await handler(event, data)
