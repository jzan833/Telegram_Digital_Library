"""PostgreSQL-backed aiogram FSM storage for stateless webhook runtimes."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from aiogram.exceptions import DataNotDictLikeError
from aiogram.fsm.state import State
from aiogram.fsm.storage.base import BaseStorage, StateType, StorageKey
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from telegram_library.application.policies import require_owner_telegram_user_id
from telegram_library.infrastructure.database.connection import Database
from telegram_library.infrastructure.database.tables import fsm_states

_KEY_COLUMNS = (
    "owner_telegram_user_id",
    "bot_id",
    "chat_id",
    "user_id",
    "thread_id",
    "business_connection_id",
    "destiny",
    "is_guest",
)


class PostgresFSMStorage(BaseStorage):
    """Persist conversation state so Vercel cold starts do not lose user flows."""

    def __init__(self, database: Database) -> None:
        self.database = database

    async def set_state(self, key: StorageKey, state: StateType = None) -> None:
        values = _key_values(key)
        values["state"] = state.state if isinstance(state, State) else state
        statement = insert(fsm_states).values(**values)
        statement = statement.on_conflict_do_update(
            index_elements=list(_KEY_COLUMNS),
            set_={"state": values["state"], "updated_at": func.now()},
        )
        async with self.database.transaction(key.user_id) as work:
            await work.session.execute(statement)

    async def get_state(self, key: StorageKey) -> str | None:
        values = _key_values(key)
        async with self.database.transaction(key.user_id) as work:
            result = await work.session.execute(
                select(fsm_states.c.state).where(
                    *(fsm_states.c[column] == values[column] for column in _KEY_COLUMNS)
                )
            )
        return result.scalar_one_or_none()

    async def set_data(self, key: StorageKey, data: Mapping[str, Any]) -> None:
        if not isinstance(data, dict):
            raise DataNotDictLikeError(
                f"Data must be a dict or dict-like object, got {type(data).__name__}"
            )
        values = _key_values(key)
        values["data"] = data.copy()
        statement = insert(fsm_states).values(**values)
        statement = statement.on_conflict_do_update(
            index_elements=list(_KEY_COLUMNS),
            set_={"data": values["data"], "updated_at": func.now()},
        )
        async with self.database.transaction(key.user_id) as work:
            await work.session.execute(statement)

    async def get_data(self, key: StorageKey) -> dict[str, Any]:
        values = _key_values(key)
        async with self.database.transaction(key.user_id) as work:
            result = await work.session.execute(
                select(fsm_states.c.data).where(
                    *(fsm_states.c[column] == values[column] for column in _KEY_COLUMNS)
                )
            )
        data = result.scalar_one_or_none()
        return dict(data) if isinstance(data, dict) else {}

    async def close(self) -> None:
        """Keep the database lifecycle owned by the application runtime."""


def _key_values(key: StorageKey) -> dict[str, Any]:
    """Convert aiogram's nullable key fields into a PostgreSQL-safe key."""
    owner_id = require_owner_telegram_user_id(key.user_id)
    return {
        "owner_telegram_user_id": owner_id,
        "bot_id": key.bot_id,
        "chat_id": key.chat_id,
        "user_id": key.user_id,
        "thread_id": key.thread_id or 0,
        "business_connection_id": key.business_connection_id or "",
        "destiny": key.destiny,
        "is_guest": key.is_guest,
    }


__all__ = ["PostgresFSMStorage"]
