"""Repository for Telegram identities."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from telegram_library.infrastructure.database.repositories.base import Repository
from telegram_library.infrastructure.database.tables import users


class UserRepository(Repository):
    """Create or load the identity associated with the current Telegram user."""

    async def get(self, telegram_user_id: int) -> dict[str, Any] | None:
        user_id = self._require_owner(telegram_user_id)
        result = await self._execute(select(users).where(users.c.telegram_user_id == user_id))
        return self._mapping(result.mappings().first())

    async def upsert(
        self,
        telegram_user_id: int,
        *,
        username: str | None = None,
        first_name: str | None = None,
        last_name: str | None = None,
    ) -> dict[str, Any]:
        """Create the user once or update only Telegram profile metadata."""
        self._require_transaction()
        user_id = self._require_owner(telegram_user_id)
        statement = (
            pg_insert(users)
            .values(
                telegram_user_id=user_id,
                username=username,
                first_name=first_name,
                last_name=last_name,
            )
            .on_conflict_do_update(
                index_elements=[users.c.telegram_user_id],
                set_={
                    "username": username,
                    "first_name": first_name,
                    "last_name": last_name,
                    "updated_at": func.now(),
                },
            )
            .returning(*users.c)
        )
        result = await self._execute(statement)
        return dict(result.mappings().one())
