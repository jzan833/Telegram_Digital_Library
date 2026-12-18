"""Telegram bot runtime entry point."""

from __future__ import annotations

import asyncio

from telegram_library.config import load_settings
from telegram_library.health import start_health_server
from telegram_library.runtime import create_bot_runtime


async def run() -> None:
    """Start the local polling runtime with environment-backed settings."""
    settings = load_settings()
    health_server = await start_health_server(settings.health_host, settings.port)
    runtime = None
    try:
        runtime = create_bot_runtime(settings)
        await runtime.dispatcher.start_polling(runtime.bot, handle_as_tasks=True)
    finally:
        health_server.close()
        await health_server.wait_closed()
        if runtime is not None:
            await runtime.close()


def main() -> None:
    """Run the Telegram bot runtime."""
    asyncio.run(run())


if __name__ == "__main__":
    main()
