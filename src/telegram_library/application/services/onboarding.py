"""Application service for creating and reopening private user libraries."""

from __future__ import annotations

from typing import Any, Protocol

from telegram_library.application.policies import require_owner_telegram_user_id


class OnboardingUserRepository(Protocol):
    """Minimum user repository contract required by onboarding."""

    async def upsert(
        self,
        telegram_user_id: int,
        *,
        username: str | None = None,
        first_name: str | None = None,
        last_name: str | None = None,
    ) -> dict[str, Any]:
        """Create the identity or update its latest Telegram profile metadata."""


class OnboardingUnitOfWork(Protocol):
    """Owner-bound unit of work used by the onboarding service."""

    users: OnboardingUserRepository


class OnboardingDatabase(Protocol):
    """Database boundary needed by onboarding, kept small for unit testing."""

    def transaction(
        self,
        owner_telegram_user_id: int,
    ) -> Any:
        """Open an owner-bound transaction."""


class OnboardingService:
    """Initialize one private library for the authenticated Telegram user."""

    def __init__(self, database: OnboardingDatabase) -> None:
        self._database = database

    async def start(
        self,
        telegram_user_id: int,
        *,
        username: str | None = None,
        first_name: str | None = None,
        last_name: str | None = None,
    ) -> dict[str, Any]:
        """Create or reopen the caller's identity within an owner-bound transaction."""
        owner_id = require_owner_telegram_user_id(telegram_user_id)
        async with self._database.transaction(owner_id) as unit_of_work:
            return await unit_of_work.users.upsert(
                owner_id,
                username=username,
                first_name=first_name,
                last_name=last_name,
            )


__all__ = ["OnboardingService"]
