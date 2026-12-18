"""Finite-state definitions for multi-step Telegram interactions."""

from aiogram.fsm.state import State, StatesGroup


class LibraryFlow(StatesGroup):
    """Finite-state interactions used by library features."""

    searching = State()
    creating_category = State()
    renaming_category = State()
    assigning_category = State()
    adding_note = State()
    adding_tag = State()
    renaming_tag = State()
