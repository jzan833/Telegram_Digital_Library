from __future__ import annotations

from typing import Any
from unittest.mock import ANY, AsyncMock

import pytest

from telegram_library.application.services.onboarding import OnboardingService
from telegram_library.bot.handlers.start import help_menu_button, save_menu_button
from telegram_library.bot.keyboards.main_menu import main_menu_keyboard
from telegram_library.localization.my import messages


class FakeUserRepository:
    def __init__(self) -> None:
        self.records: dict[int, dict[str, Any]] = {}
        self.upsert_calls = 0

    async def upsert(
        self,
        telegram_user_id: int,
        *,
        username: str | None = None,
        first_name: str | None = None,
        last_name: str | None = None,
    ) -> dict[str, Any]:
        self.upsert_calls += 1
        record = self.records.setdefault(
            telegram_user_id,
            {"telegram_user_id": telegram_user_id, "library_created": True},
        )
        record.update(username=username, first_name=first_name, last_name=last_name)
        return dict(record)


class FakeUnitOfWork:
    def __init__(self, users: FakeUserRepository) -> None:
        self.users = users


class FakeTransaction:
    def __init__(self, unit_of_work: FakeUnitOfWork) -> None:
        self.unit_of_work = unit_of_work

    async def __aenter__(self) -> FakeUnitOfWork:
        return self.unit_of_work

    async def __aexit__(self, exc_type: object, exc: object, traceback: object) -> None:
        return None


class FakeDatabase:
    def __init__(self, users: FakeUserRepository) -> None:
        self.users = users
        self.transaction_owner_ids: list[int] = []

    def transaction(self, owner_telegram_user_id: int) -> FakeTransaction:
        self.transaction_owner_ids.append(owner_telegram_user_id)
        return FakeTransaction(FakeUnitOfWork(self.users))


@pytest.mark.asyncio
async def test_start_is_idempotent_for_the_same_telegram_user() -> None:
    users = FakeUserRepository()
    database = FakeDatabase(users)
    service = OnboardingService(database)

    await service.start(101, username="first", first_name="A")
    await service.start(101, username="updated", first_name="A")

    assert database.transaction_owner_ids == [101, 101]
    assert users.upsert_calls == 2
    assert list(users.records) == [101]
    assert users.records[101]["username"] == "updated"


@pytest.mark.asyncio
async def test_each_telegram_user_gets_a_separate_identity() -> None:
    users = FakeUserRepository()
    service = OnboardingService(FakeDatabase(users))

    await service.start(101, first_name="User A")
    await service.start(202, first_name="User B")

    assert set(users.records) == {101, 202}
    assert users.records[101]["first_name"] == "User A"
    assert users.records[202]["first_name"] == "User B"


@pytest.mark.asyncio
async def test_invalid_owner_id_is_rejected_before_database_access() -> None:
    users = FakeUserRepository()
    database = FakeDatabase(users)
    service = OnboardingService(database)

    with pytest.raises(ValueError, match="positive"):
        await service.start(0)

    assert database.transaction_owner_ids == []


def test_burmese_guidance_and_menu_cover_approved_mvp_entry_points() -> None:
    menu_texts = [button.text for row in main_menu_keyboard().keyboard for button in row]

    assert messages.START_GUIDANCE
    assert messages.HELP_GUIDANCE
    assert messages.SAVE_GUIDANCE
    assert messages.MENU_SAVE in menu_texts
    assert messages.MENU_SEARCH in menu_texts
    assert messages.MENU_LIBRARY in menu_texts
    assert messages.MENU_RECENT in menu_texts
    assert messages.MENU_TYPES in menu_texts
    assert messages.MENU_TAGS in menu_texts
    assert messages.MENU_HELP in menu_texts
    assert messages.MENU_FAVORITES not in menu_texts
    assert len(menu_texts) == 7
    assert "/cancel" in messages.HELP_GUIDANCE


def test_primary_menu_is_color_cued_and_two_column() -> None:
    menu = main_menu_keyboard()

    assert [[button.text for button in row] for row in menu.keyboard] == [
        [messages.MENU_SAVE],
        [messages.MENU_LIBRARY, messages.MENU_SEARCH],
        [messages.MENU_RECENT, messages.MENU_TYPES],
        [messages.MENU_TAGS, messages.MENU_HELP],
    ]
    assert menu.is_persistent is True


def test_primary_menu_has_distinct_visual_cues() -> None:
    menu_texts = [button.text for row in main_menu_keyboard().keyboard for button in row]

    assert menu_texts[0].startswith("🟢")
    assert menu_texts[1].startswith("🔵")
    assert menu_texts[2].startswith("🔷")
    assert menu_texts[3].startswith("🟠")
    assert menu_texts[4].startswith("🟣")
    assert menu_texts[5].startswith("🟡")
    assert menu_texts[6].startswith("⚪")


@pytest.mark.asyncio
async def test_help_menu_button_returns_the_short_guide_and_primary_menu() -> None:
    message = AsyncMock()

    await help_menu_button(message)

    message.answer.assert_awaited_once_with(
        messages.HELP_GUIDANCE,
        reply_markup=ANY,
    )


@pytest.mark.asyncio
async def test_save_menu_button_explains_how_to_send_content() -> None:
    message = AsyncMock()

    await save_menu_button(message)

    message.answer.assert_awaited_once_with(
        messages.SAVE_GUIDANCE,
        reply_markup=ANY,
    )
