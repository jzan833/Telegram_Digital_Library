"""Vercel Python Function that receives Telegram webhook updates."""

from __future__ import annotations

import asyncio
import json
import logging
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from threading import Lock
from typing import Any

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_SRC_ROOT = _PROJECT_ROOT / "src"
if str(_SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(_SRC_ROOT))

from aiogram.exceptions import TelegramBadRequest, TelegramNetworkError  # noqa: E402
from aiogram.types import Update  # noqa: E402

from telegram_library.application.policies import DatabaseApplicationError  # noqa: E402
from telegram_library.application.services.onboarding import OnboardingService  # noqa: E402
from telegram_library.bot.keyboards.main_menu import main_menu_keyboard  # noqa: E402
from telegram_library.config import Settings, load_settings  # noqa: E402
from telegram_library.localization.my import messages  # noqa: E402
from telegram_library.runtime import BotRuntime, create_bot_runtime  # noqa: E402

_MAX_UPDATE_BYTES = 4 * 1024 * 1024
_LOGGER = logging.getLogger(__name__)


def _safe_error_detail(error: Exception, settings: Settings | None = None) -> str:
    """Return bounded, redacted detail for known safe application failures."""
    if not isinstance(error, (RuntimeError, TelegramBadRequest, TelegramNetworkError)):
        return ""
    detail = str(error).strip()[:240]
    if settings is not None:
        for secret in (
            settings.telegram_bot_token,
            settings.database_url,
            settings.telegram_webhook_secret,
        ):
            if secret:
                detail = detail.replace(secret, "[REDACTED]")
    return detail


def _process_with_network_retry(settings: Settings, payload: dict[str, Any]) -> None:
    """Retry one transient Telegram API connection failure before returning 500."""
    try:
        _WEBHOOK_RUNTIME.process(settings, payload)
    except TelegramNetworkError as error:
        _LOGGER.warning(
            "Telegram API network call failed; retrying once; error_type=%s; error_detail=%s",
            type(error).__name__,
            _safe_error_detail(error, settings),
        )
        _WEBHOOK_RUNTIME.process(settings, payload)


def _start_update_details(payload: dict[str, Any]) -> dict[str, Any] | None:
    """Extract the safe fields needed for the immediate `/start` response."""
    message = payload.get("message")
    if not isinstance(message, dict):
        return None
    text = message.get("text")
    sender = message.get("from")
    chat = message.get("chat")
    if not isinstance(text, str) or not isinstance(sender, dict) or not isinstance(chat, dict):
        return None
    command = text.strip().split(maxsplit=1)[0].split("@", 1)[0].casefold()
    user_id = sender.get("id")
    chat_id = chat.get("id")
    if command != "/start" or not isinstance(user_id, int) or not isinstance(chat_id, int):
        return None
    return {
        "chat_id": chat_id,
        "user_id": user_id,
        "username": sender.get("username") if isinstance(sender.get("username"), str) else None,
        "first_name": sender.get("first_name")
        if isinstance(sender.get("first_name"), str)
        else None,
        "last_name": sender.get("last_name") if isinstance(sender.get("last_name"), str) else None,
    }


async def _process_start_update(runtime: BotRuntime, payload: dict[str, Any]) -> bool:
    """Send the main menu before the first-user database setup completes."""
    details = _start_update_details(payload)
    if details is None:
        return False

    await runtime.bot.send_message(
        chat_id=details["chat_id"],
        text=messages.START_GUIDANCE,
        reply_markup=main_menu_keyboard(),
    )
    try:
        await OnboardingService(runtime.database).start(
            details["user_id"],
            username=details["username"],
            first_name=details["first_name"],
            last_name=details["last_name"],
        )
    except DatabaseApplicationError as error:
        _LOGGER.warning(
            "Deferred /start onboarding failed; error_type=%s",
            type(error).__name__,
        )
    return True


class _WebhookRuntimeState:
    """Reuse one event loop, bot session, dispatcher, and DB pool per warm worker."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._runner: asyncio.Runner | None = None
        self._runtime: BotRuntime | None = None

    def process(self, settings: Settings, payload: dict[str, Any]) -> None:
        """Run one update serially because one asyncio loop cannot overlap runs."""
        with self._lock:
            if self._runner is None:
                self._runner = asyncio.Runner()
            self._runner.run(self._process(settings, payload))

    async def _process(self, settings: Settings, payload: dict[str, Any]) -> None:
        if self._runtime is None:
            self._runtime = create_bot_runtime(settings)
        if await _process_start_update(self._runtime, payload):
            return
        await self._runtime.dispatcher.feed_update(
            self._runtime.bot,
            Update.model_validate(payload),
        )
        await self._runtime.wait_for_background_work()


_WEBHOOK_RUNTIME = _WebhookRuntimeState()


def webhook_secret_matches(expected: str | None, received: str | None) -> bool:
    """Require Telegram's configured webhook secret header."""
    return bool(expected) and received == expected


def parse_update_body(body: bytes) -> dict[str, Any]:
    """Decode one bounded Telegram Update payload without accepting arrays."""
    if len(body) > _MAX_UPDATE_BYTES:
        raise ValueError("request body is too large")
    value = json.loads(body.decode("utf-8"))
    if not isinstance(value, dict):
        raise ValueError("request body must be a JSON object")
    return value


class handler(BaseHTTPRequestHandler):  # noqa: N801
    """Vercel's file-based Python Function entry point."""

    def do_POST(self) -> None:  # noqa: N802
        try:
            settings = load_settings()
        except Exception as error:
            _LOGGER.error(
                "Telegram webhook configuration failed; error_type=%s",
                type(error).__name__,
            )
            self._respond(500, b"configuration error\n")
            return

        received_secret = self.headers.get("X-Telegram-Bot-Api-Secret-Token")
        if not webhook_secret_matches(settings.telegram_webhook_secret, received_secret):
            self._respond(403, b"forbidden\n")
            return

        try:
            body_length = int(self.headers.get("Content-Length", "0"))
            if body_length < 0 or body_length > _MAX_UPDATE_BYTES:
                raise ValueError("invalid content length")
            payload = parse_update_body(self.rfile.read(body_length))
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
            self._respond(400, b"invalid update\n")
            return

        try:
            _process_with_network_retry(settings, payload)
        except TelegramBadRequest as error:
            _LOGGER.warning(
                "Telegram rejected an update; error_type=%s; error_detail=%s",
                type(error).__name__,
                _safe_error_detail(error, settings),
            )
            if "callback_query" in payload:
                # Stale/unchanged inline-button edits must not make Telegram
                # retry the same callback indefinitely.
                self._respond(200, b"ok\n")
                return
            self._respond(500, b"update processing failed\n")
            return
        except Exception as error:
            # Telegram retries non-2xx responses; do not expose credentials or
            # database/Telegram internals in a public serverless response.
            _LOGGER.error(
                "Telegram webhook update processing failed; error_type=%s; error_detail=%s",
                type(error).__name__,
                _safe_error_detail(error, settings),
            )
            self._respond(500, b"update processing failed\n")
            return
        self._respond(200, b"ok\n")

    def do_GET(self) -> None:  # noqa: N802
        self._respond(405, b"method not allowed\n")

    def log_message(self, _format: str, *_args: object) -> None:
        """Avoid writing request metadata to the serverless function log."""

    def _respond(self, status: int, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


__all__ = ["handler", "parse_update_body", "webhook_secret_matches"]
