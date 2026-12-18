"""Dispatcher construction and handler registration."""

from copy import deepcopy

from aiogram import Dispatcher, Router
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


def _clone_handler_router(router: Router) -> Router:
    """Create an unattached router for each dispatcher instance.

    Handler modules expose one router so decorators can register callbacks at
    import time. A Vercel warm function builds a dispatcher for every webhook
    request, so attaching those module-level routers repeatedly raises
    ``Router is already attached``. Cloning keeps handler registration reusable
    while giving every dispatcher its own router tree.
    """
    cloned = deepcopy(router)
    cloned._parent_router = None  # aiogram has no public detach operation.
    return cloned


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
    dispatcher.include_router(_clone_handler_router(start.router))
    dispatcher.include_router(_clone_handler_router(commands.router))
    dispatcher.include_router(_clone_handler_router(items.router))
    dispatcher.include_router(_clone_handler_router(categories.router))
    dispatcher.include_router(_clone_handler_router(tags.router))
    dispatcher.include_router(_clone_handler_router(favorites.router))
    dispatcher.include_router(_clone_handler_router(notes.router))
    dispatcher.include_router(_clone_handler_router(recent.router))
    dispatcher.include_router(_clone_handler_router(search.router))
    dispatcher.include_router(_clone_handler_router(types.router))
    dispatcher.include_router(_clone_handler_router(callbacks.router))
    dispatcher.include_router(_clone_handler_router(content.router))
    return dispatcher
