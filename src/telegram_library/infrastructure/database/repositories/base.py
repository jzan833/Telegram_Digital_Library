"""Common safe execution helpers for SQLAlchemy repositories."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from sqlalchemy import Executable
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from telegram_library.application.policies import (
    OwnershipViolationError,
    TransactionRequiredError,
    require_owner_telegram_user_id,
    translate_database_error,
)


class Repository:
    """Base repository that converts driver errors before they reach services."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def _require_transaction(self) -> None:
        """Require writes to run inside the explicit database unit of work."""
        if not self.session.in_transaction():
            raise TransactionRequiredError("This database change requires a transaction.")

    def _require_owner(self, owner_telegram_user_id: int) -> int:
        """Validate an owner and match it to the session's bound owner."""
        owner_id = require_owner_telegram_user_id(owner_telegram_user_id)
        bound_owner_id = self.session.info.get("owner_telegram_user_id")
        if bound_owner_id is not None and bound_owner_id != owner_id:
            raise OwnershipViolationError("The requested owner does not match this session.")
        return owner_id

    async def _execute(self, statement: Executable) -> Any:
        try:
            return await self.session.execute(statement)
        except SQLAlchemyError as error:
            raise translate_database_error(error) from error

    @staticmethod
    def _mapping(row: Mapping[str, Any] | None) -> dict[str, Any] | None:
        return dict(row) if row is not None else None

    @staticmethod
    def _mappings(result: Any) -> list[dict[str, Any]]:
        return [dict(row) for row in result.mappings().all()]
