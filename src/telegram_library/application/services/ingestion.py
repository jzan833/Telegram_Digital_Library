"""Application service for saving supported Telegram content."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING
from uuid import UUID

from aiogram.types import Message

from telegram_library.application.policies import (
    DatabaseApplicationError,
    OwnershipViolationError,
    require_owner_telegram_user_id,
)
from telegram_library.domain.entities import IncomingContent
from telegram_library.domain.errors import (
    ContentIngestionError,
    MissingOwnerError,
    ProtectedContentError,
    UnsupportedContentError,
)
from telegram_library.infrastructure.database.repositories.ingestion import (
    AssetPayload,
    MessagePayload,
)
from telegram_library.infrastructure.telegram.adapter import TelegramAdapter
from telegram_library.localization.my import messages

if TYPE_CHECKING:
    from telegram_library.infrastructure.database.connection import Database


@dataclass(frozen=True, slots=True)
class IngestionResult:
    """Safe result returned to the Telegram handler after an ingestion attempt."""

    success: bool
    item_id: UUID | None = None
    duplicate: bool = False
    content_kind: str | None = None
    error_code: str | None = None
    user_message: str = messages.CONTENT_SAVE_FAILED


class IngestionService:
    """Validate Telegram content and save one owner-scoped item transactionally."""

    def __init__(self, database: Database, telegram: TelegramAdapter | None = None) -> None:
        self.database = database
        self.telegram = telegram or TelegramAdapter()

    async def ingest(
        self,
        message: Message,
        *,
        telegram_update_id: int | None = None,
        owner_telegram_user_id: int | None = None,
    ) -> IngestionResult:
        """Save one message without downloading or copying any Telegram file bytes."""
        owner_id: int | None = None
        update_id: int | None = None
        profile: dict[str, str | None] | None = None
        try:
            owner_id = self._resolve_owner(message, owner_telegram_user_id)
            update_id = self._resolve_update_id(message, telegram_update_id)
            profile = self._profile(message)
            content = self.telegram.extract_content(message, telegram_update_id=update_id)

            async with self.database.transaction(owner_id) as work:
                await work.users.upsert(owner_id, **profile)
                inbox = await work.categories.get_or_create_inbox(owner_id)
                saved = await work.ingestion.save_item(
                    owner_id,
                    telegram_update_id=content.update_id,
                    content_kind=content.content_kind.value,
                    caption=content.caption,
                    plain_text=content.plain_text,
                    url=content.url,
                    asset=self._asset_payload(content),
                    message=self._message_payload(content),
                    category_id=inbox["id"],
                    category_names=inbox["name"],
                )

            item_id = saved.get("item_id")
            if item_id is None and saved.get("item") is not None:
                item_id = saved["item"].get("id")
            return IngestionResult(
                success=True,
                item_id=item_id,
                duplicate=bool(saved.get("duplicate")),
                content_kind=content.content_kind.value,
                user_message=(
                    messages.CONTENT_ALREADY_SAVED
                    if saved.get("duplicate")
                    else messages.CONTENT_SAVED
                ),
            )
        except ProtectedContentError:
            await self._record_failure(owner_id, update_id, profile, "protected")
            return self._failure("protected", messages.CONTENT_PROTECTED)
        except UnsupportedContentError:
            await self._record_failure(owner_id, update_id, profile, "unsupported")
            return self._failure("unsupported", messages.CONTENT_UNSUPPORTED)
        except MissingOwnerError:
            return self._failure("missing_owner", messages.CONTENT_SAVE_FAILED)
        except OwnershipViolationError:
            return self._failure("owner_mismatch", messages.CONTENT_SAVE_FAILED)
        except DatabaseApplicationError:
            await self._record_failure(owner_id, update_id, profile, "database")
            return self._failure("database", messages.CONTENT_SAVE_FAILED)
        except ContentIngestionError:
            await self._record_failure(owner_id, update_id, profile, "invalid_content")
            return self._failure("invalid_content", messages.CONTENT_SAVE_FAILED)
        except ValueError:
            await self._record_failure(owner_id, update_id, profile, "invalid_content")
            return self._failure("invalid_content", messages.CONTENT_SAVE_FAILED)

    async def ingest_message(
        self,
        message: Message,
        **kwargs: int | None,
    ) -> IngestionResult:
        """Compatibility-oriented name for callers that use message terminology."""
        return await self.ingest(message, **kwargs)

    @staticmethod
    def _failure(error_code: str, user_message: str) -> IngestionResult:
        return IngestionResult(success=False, error_code=error_code, user_message=user_message)

    async def _record_failure(
        self,
        owner_id: int | None,
        update_id: int | None,
        profile: dict[str, str | None] | None,
        error_code: str,
    ) -> None:
        """Best-effort record a safe failure without masking the user response."""
        if owner_id is None or update_id is None:
            return
        try:
            async with self.database.transaction(owner_id) as work:
                await work.users.upsert(owner_id, **(profile or {}))
                await work.ingestion.record_failure(
                    owner_id,
                    telegram_update_id=update_id,
                    error_code=error_code,
                )
        except (DatabaseApplicationError, ValueError, RuntimeError):
            # The original safe failure result is more useful than exposing a
            # secondary database-recording problem to Telegram.
            return

    @staticmethod
    def _resolve_owner(message: Message, explicit_owner: int | None) -> int:
        message_user = message.from_user
        message_owner = message_user.id if message_user is not None else None
        if explicit_owner is not None:
            owner_id = require_owner_telegram_user_id(explicit_owner)
            if message_owner is not None and message_owner != owner_id:
                raise OwnershipViolationError("The requested owner does not match the message.")
            return owner_id
        if message_owner is None:
            raise MissingOwnerError("The Telegram message has no owner user.")
        return require_owner_telegram_user_id(message_owner)

    @staticmethod
    def _resolve_update_id(message: Message, explicit_update_id: int | None) -> int:
        if explicit_update_id is not None:
            if isinstance(explicit_update_id, bool) or not isinstance(explicit_update_id, int):
                raise ContentIngestionError("Telegram update ID must be an integer.")
            return explicit_update_id
        # Direct service calls have no Update wrapper. Message ID is a safe test/dev fallback;
        # the live aiogram handler always passes Update.update_id.
        if message.message_id <= 0:
            raise ContentIngestionError("Telegram message ID must be positive.")
        return message.message_id

    @staticmethod
    def _profile(message: Message) -> dict[str, str | None]:
        user = message.from_user
        return {
            "username": user.username if user else None,
            "first_name": user.first_name if user else None,
            "last_name": user.last_name if user else None,
        }

    @staticmethod
    def _asset_payload(content: IncomingContent) -> AssetPayload | None:
        if content.asset is None:
            return None
        asset = content.asset
        return AssetPayload(
            asset_kind=asset.kind.value,
            telegram_file_id=asset.file_id,
            telegram_file_unique_id=asset.file_unique_id,
            file_name=asset.file_name,
            mime_type=asset.mime_type,
            file_size_bytes=asset.file_size_bytes,
            width=asset.width,
            height=asset.height,
            duration_seconds=asset.duration_seconds,
        )

    @staticmethod
    def _message_payload(content: IncomingContent) -> MessagePayload | None:
        if content.message is None:
            return None
        reference = content.message
        return MessagePayload(
            telegram_chat_id=reference.chat_id,
            telegram_message_id=reference.message_id,
            message_date=reference.message_date,
        )
