from __future__ import annotations

from uuid import uuid4

import pytest

from telegram_library.bot.keyboards.favorites import favorite_item_label, favorite_page_keyboard
from telegram_library.bot.keyboards.navigation import flow_cancel_keyboard, pagination_row
from telegram_library.localization.my import messages

USER_FACING_ERRORS = (
    messages.FAVORITE_ITEM_NOT_FOUND,
    messages.FAVORITE_INVALID_ID,
    messages.FAVORITE_INVALID_PAGE,
    messages.FAVORITE_FAILED,
    messages.ITEM_NOT_FOUND,
    messages.ITEM_RETRIEVE_FAILED,
    messages.ITEM_ID_REQUIRED,
    messages.TAG_INVALID_NAME,
    messages.TAG_INVALID_ID,
    messages.TAG_FAILED,
    messages.TAG_DUPLICATE,
    messages.TAG_NOT_FOUND,
    messages.TAG_EMPTY,
    messages.TAG_ITEM_NOT_FOUND,
    messages.TAG_MENU_FAILED,
    messages.CATEGORY_NOT_FOUND,
    messages.CATEGORY_PROTECTED,
    messages.CATEGORY_OPERATION_FAILED,
    messages.CATEGORY_NAME_REQUIRED,
    messages.CONTENT_PROTECTED,
    messages.CONTENT_UNSUPPORTED,
    messages.CONTENT_SAVE_FAILED,
    messages.COMMAND_PLACEHOLDER,
    messages.CONTENT_PLACEHOLDER,
    messages.CALLBACK_PLACEHOLDER,
    messages.CANCELLED,
    messages.ONBOARDING_ERROR,
    messages.SERVICE_NOT_READY,
    messages.RECENT_EMPTY,
    messages.RECENT_PAGE_EMPTY,
    messages.RECENT_FAILED,
    messages.RECENT_INVALID_PAGE,
    messages.SEARCH_EMPTY,
    messages.SEARCH_PAGE_EMPTY,
    messages.SEARCH_QUERY_INVALID,
    messages.SEARCH_FAILED,
    messages.SEARCH_INVALID_PAGE,
    messages.NOTE_BODY_REQUIRED,
    messages.NOTE_ITEM_NOT_FOUND,
    messages.NOTE_NOT_FOUND,
    messages.NOTE_INVALID_BODY,
    messages.NOTE_INVALID_ID,
    messages.NOTE_FAILED,
    messages.STALE_ACTION,
)


@pytest.mark.parametrize("message", USER_FACING_ERRORS)
def test_user_facing_errors_are_burmese_and_safe(message: str) -> None:
    """Telegram errors must be understandable without exposing implementation data."""
    assert any("\u1000" <= character <= "\u109f" for character in message)
    lowered = message.casefold()
    for internal_detail in ("traceback", "sqlalchemy", "asyncpg", "database_url", "postgresql://"):
        assert internal_detail not in lowered


def test_all_paginated_lists_share_the_same_navigation_labels() -> None:
    first_page = pagination_row("search:page", page=1, has_next=True)
    middle_page = pagination_row("recent:page", page=2, has_next=True)

    assert messages.RECENT_PREVIOUS == messages.PREVIOUS_PAGE
    assert messages.RECENT_NEXT == messages.NEXT_PAGE
    assert messages.SEARCH_PREVIOUS == messages.PREVIOUS_PAGE
    assert messages.SEARCH_NEXT == messages.NEXT_PAGE
    assert [button.text for button in first_page] == [messages.NEXT_PAGE]
    assert [button.text for button in middle_page] == [
        messages.PREVIOUS_PAGE,
        messages.NEXT_PAGE,
    ]
    assert middle_page[0].callback_data == "recent:page:1"
    assert middle_page[1].callback_data == "recent:page:3"


def test_guided_flow_has_an_inline_back_to_menu_action() -> None:
    markup = flow_cancel_keyboard()

    button = markup.inline_keyboard[0][0]
    assert button.text == messages.BACK_TO_MENU_BUTTON
    assert button.callback_data == "flow:cancel"


def test_favorite_list_labels_and_buttons_do_not_show_raw_uuid() -> None:
    item_id = uuid4()
    row = {"item_id": item_id, "content_kind": "document", "caption": "My reading list"}

    assert str(item_id) not in favorite_item_label(row)
    markup = favorite_page_keyboard([row], page=1, has_next=False)
    visible_text = " ".join(button.text for line in markup.inline_keyboard for button in line)
    assert str(item_id) not in visible_text
    assert "My reading list" in visible_text
