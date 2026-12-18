"""Immutable domain data extracted from Telegram messages."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from telegram_library.domain.enums import AssetKind, ContentKind


@dataclass(frozen=True, slots=True)
class TelegramAsset:
    """Metadata needed to resend a Telegram-hosted asset later."""

    kind: AssetKind
    file_id: str
    file_unique_id: str | None = None
    file_name: str | None = None
    mime_type: str | None = None
    file_size_bytes: int | None = None
    width: int | None = None
    height: int | None = None
    duration_seconds: int | None = None


@dataclass(frozen=True, slots=True)
class TelegramMessageReference:
    """A pointer to the original Telegram message, never message bytes."""

    chat_id: int
    message_id: int
    message_date: datetime | None = None


@dataclass(frozen=True, slots=True)
class IncomingContent:
    """Validated content and metadata extracted from one Telegram update."""

    update_id: int
    content_kind: ContentKind
    caption: str | None = None
    plain_text: str | None = None
    url: str | None = None
    asset: TelegramAsset | None = None
    message: TelegramMessageReference | None = None
