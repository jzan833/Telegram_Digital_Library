from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest

from telegram_library.application.policies import OwnershipViolationError
from telegram_library.infrastructure.database.repositories.items import LibraryItemRepository


class SessionWithoutDatabase:
    def __init__(self) -> None:
        self.info: dict[str, Any] = {"owner_telegram_user_id": 1001}
        self.statements: list[Any] = []

    def in_transaction(self) -> bool:
        return True

    async def execute(self, statement: Any) -> Any:
        self.statements.append(statement)
        raise AssertionError("owner mismatch should be rejected before SQL execution")


@pytest.mark.asyncio
async def test_callback_or_direct_id_cannot_change_bound_owner() -> None:
    session = SessionWithoutDatabase()

    with pytest.raises(OwnershipViolationError):
        await LibraryItemRepository(session).get_by_id(2002, uuid4())
