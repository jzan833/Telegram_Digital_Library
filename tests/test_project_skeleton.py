import pytest

from telegram_library import __version__


@pytest.mark.asyncio
async def test_async_test_environment_is_configured() -> None:
    assert __version__ == "0.1.0"
