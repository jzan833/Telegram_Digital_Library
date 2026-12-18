"""Dispatcher construction and handler registration."""

from aiogram import Dispatcher
from aiogram.fsm.storage.base import BaseStorage

from telegram_library.application.services.categories import CategoryService
from telegram_library.application.services.items import ItemService
from telegram_library.application.services.library import LibraryBrowseService
from telegram_library.application.services.notes import NoteService
from telegram_library.application.services.onboarding import OnboardingService
from telegram_library.application.services.recent import RecentService
from telegram_library.application.services.search import SearchService
from telegram_library.application.services.shell import (
    BotApplicationService,
    ShellApplicationService,
)
from telegram_library.application.services.tags import TagService
from telegram_library.bot.handlers import (
    callbacks,
    categories,
    commands,
    content,
    favorites,
    items,
    notes,
    recent,
    search,
    start,
    tags,
    types,
)
from telegram_library.bot.middleware import TelegramUserContextMiddleware


def create_dispatcher(
    application_service: BotApplicationService | None = None,
    onboarding_service: OnboardingService | None = None,
    tag_service: TagService | None = None,
    note_service: NoteService | None = None,
    recent_service: RecentService | None = None,
    search_service: SearchService | None = None,
    category_service: CategoryService | None = None,
    library_browse_service: LibraryBrowseService | None = None,
    item_service: ItemService | None = None,
    storage: BaseStorage | None = None,
) -> Dispatcher:
    """Create a dispatcher with application services and shared middleware."""
    dispatcher = Dispatcher(storage=storage)
    dispatcher["application_service"] = application_service or ShellApplicationService()
    dispatcher["onboarding_service"] = onboarding_service
    dispatcher["tag_service"] = tag_service
    dispatcher["note_service"] = note_service
    dispatcher["recent_service"] = recent_service
    dispatcher["search_service"] = search_service
    dispatcher["category_service"] = category_service
    dispatcher["library_browse_service"] = library_browse_service
    dispatcher["item_service"] = item_service
    dispatcher.update.middleware(TelegramUserContextMiddleware())
    dispatcher.include_router(start.router)
    dispatcher.include_router(commands.router)
    dispatcher.include_router(items.router)
    dispatcher.include_router(categories.router)
    dispatcher.include_router(tags.router)
    dispatcher.include_router(favorites.router)
    dispatcher.include_router(notes.router)
    dispatcher.include_router(recent.router)
    dispatcher.include_router(search.router)
    dispatcher.include_router(types.router)
    dispatcher.include_router(callbacks.router)
    dispatcher.include_router(content.router)
    return dispatcher
