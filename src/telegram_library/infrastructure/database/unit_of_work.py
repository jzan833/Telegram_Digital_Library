"""Repository unit of work used by multi-table save and organization flows."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from telegram_library.application.policies import require_owner_telegram_user_id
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


class DatabaseUnitOfWork:
    """Expose all repositories over one session owned by `Database.transaction()`."""

    def __init__(self, session: AsyncSession, owner_telegram_user_id: int | None = None) -> None:
        self.session = session
        self.owner_telegram_user_id = (
            require_owner_telegram_user_id(owner_telegram_user_id)
            if owner_telegram_user_id is not None
            else None
        )
        self.users = UserRepository(session)
        self.items = LibraryItemRepository(session)
        self.assets = AssetRepository(session)
        self.messages = MessageReferenceRepository(session)
        self.ingestion = IngestionRepository(session)
        self.categories = CategoryRepository(session)
        self.tags = TagRepository(session)
        self.organization = OrganizationRepository(session)
        self.notes = NoteRepository(session)
        self.favorites = FavoriteRepository(session)
        self.search = SearchRepository(session)
