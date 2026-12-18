"""Owner-scoped repositories used by application services."""

from telegram_library.infrastructure.database.repositories.assets import AssetRepository
from telegram_library.infrastructure.database.repositories.categories import CategoryRepository
from telegram_library.infrastructure.database.repositories.favorites import FavoriteRepository
from telegram_library.infrastructure.database.repositories.ingestion import IngestionRepository
from telegram_library.infrastructure.database.repositories.items import LibraryItemRepository
from telegram_library.infrastructure.database.repositories.messages import (
    MessageReferenceRepository,
)
from telegram_library.infrastructure.database.repositories.notes import NoteRepository
from telegram_library.infrastructure.database.repositories.organization import (
    OrganizationRepository,
)
from telegram_library.infrastructure.database.repositories.search import SearchRepository
from telegram_library.infrastructure.database.repositories.tags import TagRepository
from telegram_library.infrastructure.database.repositories.users import UserRepository

__all__ = [
    "AssetRepository",
    "CategoryRepository",
    "FavoriteRepository",
    "IngestionRepository",
    "LibraryItemRepository",
    "MessageReferenceRepository",
    "NoteRepository",
    "OrganizationRepository",
    "SearchRepository",
    "TagRepository",
    "UserRepository",
]
