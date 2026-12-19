from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from telegram_library.application.services.library import LibraryPage
from telegram_library.bot.handlers.commands import cancel_flow_callback
from telegram_library.bot.handlers.types import type_open_callback
from telegram_library.localization.my import messages


class FakeLoadingMessage:
    def __init__(self) -> None:
        self.edit_text = AsyncMock()


class FakeCallbackMessage:
    def __init__(self) -> None:
        self.loading = FakeLoadingMessage()

    async def answer(self, _text: str, **_kwargs: object) -> FakeLoadingMessage:
        return self.loading


class FakeLibraryBrowseService:
    def __init__(self) -> None:
        self.calls: list[tuple[int, str, int]] = []

    async def list_page(self, owner: int, kind: str, *, page: int = 1) -> LibraryPage:
        self.calls.append((owner, kind, page))
        return LibraryPage(success=True, content_kind=kind, title="PDF", page=page)


@pytest.mark.asyncio
async def test_type_open_uses_clicking_user_as_owner() -> None:
    service = FakeLibraryBrowseService()
    callback = SimpleNamespace(
        data="type:open:pdf",
        from_user=SimpleNamespace(id=777),
        message=FakeCallbackMessage(),
        answer=AsyncMock(),
    )

    await type_open_callback(callback, service)  # type: ignore[arg-type]

    assert service.calls == [(777, "pdf", 1)]
    assert callback.answer.await_args.args[0] == messages.UI_LOADING
    assert callback.message.loading.edit_text.await_count == 0


@pytest.mark.asyncio
async def test_home_callback_returns_main_menu_message() -> None:
    callback = SimpleNamespace(
        message=AsyncMock(),
        answer=AsyncMock(),
    )
    state = SimpleNamespace(clear=AsyncMock())

    await cancel_flow_callback(callback, state)  # type: ignore[arg-type]

    callback.answer.assert_awaited_once_with(messages.HOME_RETURNED)
    state.clear.assert_awaited_once_with()
    callback.message.answer.assert_awaited_once()
    assert callback.message.answer.await_args.args[0] == messages.HOME_RETURNED
