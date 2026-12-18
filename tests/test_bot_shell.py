from telegram_library.bot.router import create_dispatcher
from telegram_library.bot.states import LibraryFlow


def test_dispatcher_registers_message_and_callback_routes() -> None:
    dispatcher = create_dispatcher()

    assert dispatcher.resolve_used_update_types() == ["callback_query", "message"]
    assert "application_service" in dispatcher.workflow_data


def test_dispatcher_can_be_created_for_multiple_webhook_requests() -> None:
    first = create_dispatcher()
    second = create_dispatcher()

    assert first.resolve_used_update_types() == ["callback_query", "message"]
    assert second.resolve_used_update_types() == ["callback_query", "message"]


def test_library_flow_declares_future_multistep_states() -> None:
    assert LibraryFlow.searching.state.endswith(":searching")
    assert LibraryFlow.creating_category.state.endswith(":creating_category")
    assert LibraryFlow.renaming_category.state.endswith(":renaming_category")
    assert LibraryFlow.assigning_category.state.endswith(":assigning_category")
    assert LibraryFlow.adding_note.state.endswith(":adding_note")
    assert LibraryFlow.adding_tag.state.endswith(":adding_tag")
    assert LibraryFlow.renaming_tag.state.endswith(":renaming_tag")
