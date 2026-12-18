"""Vercel Python Function that receives Telegram webhook updates."""

from __future__ import annotations

import asyncio
import json
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_SRC_ROOT = _PROJECT_ROOT / "src"
if str(_SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(_SRC_ROOT))

from aiogram.types import Update  # noqa: E402

from telegram_library.config import Settings, load_settings  # noqa: E402
from telegram_library.runtime import create_bot_runtime  # noqa: E402

_MAX_UPDATE_BYTES = 4 * 1024 * 1024


async def _process_update(settings: Settings, payload: dict[str, Any]) -> None:
    """Process one Telegram update and finish deferred ingestion before return."""
    runtime = create_bot_runtime(settings)
    try:
        await runtime.dispatcher.feed_update(runtime.bot, Update.model_validate(payload))
        await runtime.wait_for_background_work()
    finally:
        await runtime.close()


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
        except Exception:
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
            asyncio.run(_process_update(settings, payload))
        except Exception:
            # Telegram retries non-2xx responses; do not expose credentials or
            # database/Telegram internals in a public serverless response.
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
