"""Shared Telegram runtime construction for polling and webhook deployments."""

from __future__ import annotations

from dataclasses import dataclass

from aiogram import Bot, Dispatcher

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
from telegram_library.config import Settings
from telegram_library.infrastructure.database.connection import Database
from telegram_library.infrastructure.database.fsm_storage import PostgresFSMStorage
from telegram_library.infrastructure.telegram.adapter import TelegramAdapter


@dataclass(slots=True)
class BotRuntime:
    """Resources that must live for one polling process or webhook request."""

    database: Database
    bot: Bot
    dispatcher: Dispatcher
    application_service: ShellApplicationService
    storage: PostgresFSMStorage

    async def wait_for_background_work(self) -> None:
        """Finish deferred ingestion before a serverless request is closed."""
        await self.application_service.wait_for_background_work()

    async def close(self) -> None:
        """Release bot, FSM, and database resources."""
        await self.storage.close()
        await self.bot.session.close()
        await self.database.dispose()


def create_bot_runtime(settings: Settings) -> BotRuntime:
    """Build one fully wired owner-scoped Telegram runtime."""
    database = Database.from_settings(settings)
    bot = Bot(token=settings.telegram_bot_token)
    telegram = TelegramAdapter(bot)
    item_service = ItemService(database)
    application_service = ShellApplicationService(
        IngestionService(database, telegram),
        RetrievalService(database, telegram),
        CategoryService(database),
        FavoriteService(database),
        item_service=item_service,
    )
    storage = PostgresFSMStorage(database)
    dispatcher = create_dispatcher(
        application_service,
        onboarding_service=OnboardingService(database),
        tag_service=TagService(database),
        note_service=NoteService(database),
        recent_service=RecentService(database),
        search_service=SearchService(database),
        category_service=CategoryService(database),
        library_browse_service=LibraryBrowseService(database),
        item_service=item_service,
        storage=storage,
    )
    return BotRuntime(database, bot, dispatcher, application_service, storage)


__all__ = ["BotRuntime", "create_bot_runtime"]
