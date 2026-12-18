"""Telegram metadata adapter used by the ingestion service."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from aiogram import Bot
from aiogram.types import Audio, Document, Message, PhotoSize, Video, Voice

from telegram_library.domain.entities import (
    IncomingContent,
    TelegramAsset,
    TelegramMessageReference,
)
from telegram_library.domain.enums import AssetKind, ContentKind
from telegram_library.domain.errors import (
    ProtectedContentError,
    TelegramDeliveryError,
    UnsupportedContentError,
)

_URL_PATTERN = re.compile(
    r"(?i)(?<![\w@])(?:https?://|www\.)[^\s<>]+"
    r"|(?<![\w@])(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}"
    r"(?:/[^\s<>]*)?"
)


class TelegramAdapter:
    """Extract Telegram-provided IDs and metadata without downloading file bytes."""

    def __init__(self, bot: Bot | None = None) -> None:
        self.bot = bot

    def extract_content(self, message: Message, *, telegram_update_id: int) -> IncomingContent:
        """Convert one aiogram message into storage-ready domain data."""
        if message.has_protected_content:
            raise ProtectedContentError("Telegram marked this message as protected.")

        reference = TelegramMessageReference(
            chat_id=message.chat.id,
            message_id=message.message_id,
            message_date=message.date,
        )
        caption = message.caption

        if message.document is not None:
            file_name = (message.document.file_name or "").casefold()
            mime_type = (message.document.mime_type or "").casefold()
            content_kind = (
                ContentKind.PDF
                if mime_type == "application/pdf" or file_name.endswith(".pdf")
                else ContentKind.FILE
            )
            return IncomingContent(
                update_id=telegram_update_id,
                content_kind=content_kind,
                caption=caption,
                asset=self._document_asset(message.document),
                message=reference,
            )
        if message.photo:
            return IncomingContent(
                update_id=telegram_update_id,
                content_kind=ContentKind.PHOTO,
                caption=caption,
                asset=self._photo_asset(message.photo),
                message=reference,
            )
        if message.video is not None:
            return IncomingContent(
                update_id=telegram_update_id,
                content_kind=ContentKind.VIDEO,
                caption=caption,
                asset=self._video_asset(message.video),
                message=reference,
            )
        if message.video_note is not None:
            return IncomingContent(
                update_id=telegram_update_id,
                content_kind=ContentKind.VIDEO,
                asset=self._video_asset(message.video_note),
                message=reference,
            )
        if message.audio is not None:
            return IncomingContent(
                update_id=telegram_update_id,
                content_kind=ContentKind.AUDIO,
                caption=caption,
                asset=self._audio_asset(message.audio),
                message=reference,
            )
        if message.voice is not None:
            return IncomingContent(
                update_id=telegram_update_id,
                content_kind=ContentKind.VOICE,
                caption=caption,
                asset=self._voice_asset(message.voice),
                message=reference,
            )

        text = message.text
        if text:
            url = self._extract_url(text)
            return IncomingContent(
                update_id=telegram_update_id,
                content_kind=ContentKind.URL if url and text.strip() == url else ContentKind.TEXT,
                plain_text=text,
                url=url,
                message=reference,
            )

        raise UnsupportedContentError("The Telegram message type is not supported.")

    async def send_asset(
        self,
        chat_id: int,
        asset: Mapping[str, Any],
        *,
        caption: str | None = None,
    ) -> Any:
        """Resend a Telegram-hosted asset by file ID without downloading it."""
        if self.bot is None:
            raise TelegramDeliveryError("Telegram bot transport is not configured.")

        asset_kind = asset.get("asset_kind")
        file_id = asset.get("telegram_file_id")
        if not isinstance(file_id, str) or not file_id:
            raise TelegramDeliveryError("The stored Telegram asset has no file ID.")
        try:
            if asset_kind in {"document", "file"}:
                return await self.bot.send_document(
                    chat_id=chat_id,
                    document=file_id,
                    caption=caption,
                )
            if asset_kind == "photo":
                return await self.bot.send_photo(
                    chat_id=chat_id,
                    photo=file_id,
                    caption=caption,
                )
            if asset_kind == "video":
                return await self.bot.send_video(
                    chat_id=chat_id,
                    video=file_id,
                    caption=caption,
                )
            if asset_kind == "audio":
                return await self.bot.send_audio(
                    chat_id=chat_id,
                    audio=file_id,
                    caption=caption,
                )
            if asset_kind == "voice":
                return await self.bot.send_voice(
                    chat_id=chat_id,
                    voice=file_id,
                    caption=caption,
                )
        except Exception as error:
            raise TelegramDeliveryError("Telegram could not resend this asset.") from error
        raise TelegramDeliveryError("The stored Telegram asset type is unsupported.")

    async def send_text(self, chat_id: int, text: str) -> Any:
        """Send saved plain text or URL content through Telegram."""
        if self.bot is None:
            raise TelegramDeliveryError("Telegram bot transport is not configured.")
        if not text.strip():
            raise TelegramDeliveryError("The saved text is empty.")
        try:
            return await self.bot.send_message(chat_id=chat_id, text=text)
        except Exception as error:
            raise TelegramDeliveryError("Telegram could not resend this text.") from error

    @staticmethod
    def _document_asset(document: Document) -> TelegramAsset:
        return TelegramAsset(
            kind=AssetKind.DOCUMENT,
            file_id=document.file_id,
            file_unique_id=document.file_unique_id,
            file_name=document.file_name,
            mime_type=document.mime_type,
            file_size_bytes=document.file_size,
        )

    @staticmethod
    def _photo_asset(photo_sizes: list[PhotoSize]) -> TelegramAsset:
        if not photo_sizes:
            raise UnsupportedContentError("The photo has no Telegram file size.")
        photo = max(
            photo_sizes,
            key=lambda candidate: (
                candidate.width * candidate.height,
                candidate.file_size or 0,
            ),
        )
        return TelegramAsset(
            kind=AssetKind.PHOTO,
            file_id=photo.file_id,
            file_unique_id=photo.file_unique_id,
            file_size_bytes=photo.file_size,
            width=photo.width,
            height=photo.height,
        )

    @staticmethod
    def _video_asset(video: Video | Any) -> TelegramAsset:
        return TelegramAsset(
            kind=AssetKind.VIDEO,
            file_id=video.file_id,
            file_unique_id=video.file_unique_id,
            file_name=getattr(video, "file_name", None),
            mime_type=getattr(video, "mime_type", None),
            file_size_bytes=getattr(video, "file_size", None),
            width=video.width,
            height=video.height,
            duration_seconds=video.duration,
        )

    @staticmethod
    def _audio_asset(audio: Audio) -> TelegramAsset:
        return TelegramAsset(
            kind=AssetKind.AUDIO,
            file_id=audio.file_id,
            file_unique_id=audio.file_unique_id,
            file_name=audio.file_name,
            mime_type=audio.mime_type,
            file_size_bytes=audio.file_size,
            duration_seconds=audio.duration,
        )

    @staticmethod
    def _voice_asset(voice: Voice) -> TelegramAsset:
        return TelegramAsset(
            kind=AssetKind.VOICE,
            file_id=voice.file_id,
            file_unique_id=voice.file_unique_id,
            mime_type=voice.mime_type,
            file_size_bytes=voice.file_size,
            duration_seconds=voice.duration,
        )

    @staticmethod
    def _extract_url(text: str) -> str | None:
        match = _URL_PATTERN.search(text)
        if match is None:
            return None
        return match.group(0).rstrip(".,!?;:)]}")
