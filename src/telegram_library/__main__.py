"""Telegram bot runtime entry point."""

from __future__ import annotations

import asyncio

from aiogram import Bot

from telegram_library.application.services.categories import CategoryService
from telegram_library.application.services.favorites import FavoriteService
from telegram_library.application.services.ingestion import IngestionService
from telegram_library.application.services.items import ItemService
from telegram_library.application.services.library import LibraryBrowseService
from telegram_library.application.services.notes import NoteService
from telegram_library.application.services.onboarding import OnboardingService
from telegram_library.application.services.recent import RecentService
from telegram_library.application.services.retrieval import RetrievalService
from telegram_library.application.services.search import SearchService
from telegram_library.application.services.shell import ShellApplicationService
from telegram_library.application.services.tags import TagService
from telegram_library.bot.router import create_dispatcher
from telegram_library.config import load_settings
from telegram_library.health import start_health_server
from telegram_library.infrastructure.database.connection import Database
from telegram_library.infrastructure.telegram.adapter import TelegramAdapter


async def run() -> None:
    """Start the local polling runtime with environment-backed settings."""
    settings = load_settings()
    health_server = await start_health_server(settings.health_host, settings.port)
    database: Database | None = None
    bot: Bot | None = None
    try:
        database = Database.from_settings(settings)
        bot = Bot(token=settings.telegram_bot_token)
        telegram = TelegramAdapter(bot)
        item_service = ItemService(database)
        dispatcher = create_dispatcher(
            ShellApplicationService(
                IngestionService(database, telegram),
                RetrievalService(database, telegram),
                CategoryService(database),
                FavoriteService(database),
                item_service=item_service,
            ),
            onboarding_service=OnboardingService(database),
            tag_service=TagService(database),
            note_service=NoteService(database),
            recent_service=RecentService(database),
            search_service=SearchService(database),
            category_service=CategoryService(database),
            library_browse_service=LibraryBrowseService(database),
            item_service=item_service,
        )
        await dispatcher.start_polling(bot, handle_as_tasks=True)
    finally:
        health_server.close()
        await health_server.wait_closed()
        if bot is not None:
            await bot.session.close()
        if database is not None:
            await database.dispose()


def main() -> None:
    """Run the Telegram bot runtime."""
    asyncio.run(run())


if __name__ == "__main__":
    main()
