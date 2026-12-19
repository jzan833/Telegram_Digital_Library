"""Owner-scoped ingestion event repository."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from telegram_library.application.policies import require_uuid
from telegram_library.infrastructure.database.repositories.base import Repository
from telegram_library.infrastructure.database.tables import ingestion_events


@dataclass(frozen=True, slots=True)
class AssetPayload:
    """Telegram asset metadata accepted by the transactional save operation."""

    asset_kind: str
    telegram_file_id: str
    telegram_file_unique_id: str | None = None
    file_name: str | None = None
    mime_type: str | None = None
    file_size_bytes: int | None = None
    width: int | None = None
    height: int | None = None
    duration_seconds: int | None = None


@dataclass(frozen=True, slots=True)
class MessagePayload:
    """Telegram message reference accepted by the transactional save operation."""

    telegram_chat_id: int
    telegram_message_id: int
    message_date: datetime | None = None


class IngestionRepository(Repository):
    """Track Telegram update processing and retry identity."""

    _COLLECTION_KIND_LABELS = {
        "document": "📕 PDF/File",
        "file": "📎 File",
        "photo": "🖼️ Photo",
        "video": "🎬 Video",
        "audio": "🎧 Audio",
        "voice": "🎙️ Voice",
    }

    @classmethod
    def _collection_caption(cls, assets: list[dict[str, Any]]) -> str:
        """Describe the complete collection once, including counts by type."""
        counts: dict[str, int] = {}
        for asset in assets:
            kind = str(asset.get("asset_kind", "file"))
            counts[kind] = counts.get(kind, 0) + 1
        if not counts:
            return "📦 Collection"
        summary = " · ".join(
            f"{cls._COLLECTION_KIND_LABELS.get(kind, kind)} × {count}"
            for kind, count in counts.items()
        )
        return f"📦 Collection — {summary}"

    async def get_by_update_id(
        self,
        owner_telegram_user_id: int,
        telegram_update_id: int,
        *,
        for_update: bool = False,
    ) -> dict[str, Any] | None:
        owner_id = self._require_owner(owner_telegram_user_id)
        statement = select(ingestion_events).where(
            ingestion_events.c.owner_telegram_user_id == owner_id,
            ingestion_events.c.telegram_update_id == telegram_update_id,
        )
        if for_update:
            statement = statement.with_for_update()
        result = await self._execute(statement)
        return self._mapping(result.mappings().first())

    async def claim(
        self,
        owner_telegram_user_id: int,
        *,
        telegram_update_id: int,
    ) -> dict[str, Any]:
        """Atomically claim an update or return the completed retry result."""
        self._require_transaction()
        owner_id = self._require_owner(owner_telegram_user_id)
        inserted = await self._execute(
            pg_insert(ingestion_events)
            .values(
                owner_telegram_user_id=owner_id,
                telegram_update_id=telegram_update_id,
                status="processing",
            )
            .on_conflict_do_nothing(
                index_elements=[
                    ingestion_events.c.owner_telegram_user_id,
                    ingestion_events.c.telegram_update_id,
                ]
            )
            .returning(*ingestion_events.c)
        )
        created = inserted.mappings().first()
        if created is not None:
            return {"duplicate": False, "event": dict(created)}

        existing = await self.get_by_update_id(
            owner_id,
            telegram_update_id,
            for_update=True,
        )
        if existing is None:
            raise RuntimeError("The ingestion event could not be claimed.")
        if existing["status"] == "succeeded":
            return {
                "duplicate": True,
                "item_id": existing.get("item_id"),
                "event": existing,
            }

        result = await self._execute(
            update(ingestion_events)
            .where(
                ingestion_events.c.owner_telegram_user_id == owner_id,
                ingestion_events.c.telegram_update_id == telegram_update_id,
            )
            .values(
                status="processing",
                item_id=None,
                error_code=None,
                completed_at=None,
            )
            .returning(*ingestion_events.c)
        )
        claimed = result.mappings().first()
        if claimed is None:
            raise RuntimeError("The ingestion event could not be claimed.")
        return {"duplicate": False, "event": dict(claimed)}

    async def record(
        self,
        owner_telegram_user_id: int,
        *,
        telegram_update_id: int,
        status: str,
        item_id: UUID | str | None = None,
        error_code: str | None = None,
        completed_at: datetime | None = None,
    ) -> dict[str, Any]:
        self._require_transaction()
        owner_id = self._require_owner(owner_telegram_user_id)
        parsed_item_id = require_uuid(item_id, "item ID") if item_id is not None else None
        if status in {"succeeded", "failed"} and completed_at is None:
            completed_at = datetime.now(UTC)
        existing = await self.get_by_update_id(
            owner_id,
            telegram_update_id,
            for_update=True,
        )
        values = {
            "item_id": parsed_item_id,
            "status": status,
            "error_code": error_code,
            "completed_at": completed_at,
        }
        if existing is not None:
            result = await self._execute(
                update(ingestion_events)
                .where(
                    ingestion_events.c.owner_telegram_user_id == owner_id,
                    ingestion_events.c.telegram_update_id == telegram_update_id,
                )
                .values(**values)
                .returning(*ingestion_events.c)
            )
            return dict(result.mappings().one())

        result = await self._execute(
            insert(ingestion_events)
            .values(
                owner_telegram_user_id=owner_id,
                telegram_update_id=telegram_update_id,
                **values,
            )
            .returning(*ingestion_events.c)
        )
        return dict(result.mappings().one())

    async def record_failure(
        self,
        owner_telegram_user_id: int,
        *,
        telegram_update_id: int,
        error_code: str,
    ) -> dict[str, Any]:
        """Persist a safe failure and keep successful updates idempotent."""
        self._require_transaction()
        owner_id = self._require_owner(owner_telegram_user_id)
        completed_at = datetime.now(UTC)
        inserted = await self._execute(
            pg_insert(ingestion_events)
            .values(
                owner_telegram_user_id=owner_id,
                telegram_update_id=telegram_update_id,
                status="failed",
                error_code=error_code,
                completed_at=completed_at,
            )
            .on_conflict_do_nothing(
                index_elements=[
                    ingestion_events.c.owner_telegram_user_id,
                    ingestion_events.c.telegram_update_id,
                ]
            )
            .returning(*ingestion_events.c)
        )
        created = inserted.mappings().first()
        if created is not None:
            return dict(created)

        existing = await self.get_by_update_id(
            owner_id,
            telegram_update_id,
            for_update=True,
        )
        if existing is None:
            raise RuntimeError("The ingestion failure event could not be recorded.")
        if existing["status"] == "succeeded":
            return existing

        result = await self._execute(
            update(ingestion_events)
            .where(
                ingestion_events.c.owner_telegram_user_id == owner_id,
                ingestion_events.c.telegram_update_id == telegram_update_id,
            )
            .values(
                status="failed",
                item_id=None,
                error_code=error_code,
                completed_at=completed_at,
            )
            .returning(*ingestion_events.c)
        )
        return dict(result.mappings().one())

    async def save_item(
        self,
        owner_telegram_user_id: int,
        *,
        telegram_update_id: int,
        content_kind: str,
        caption: str | None = None,
        plain_text: str | None = None,
        url: str | None = None,
        asset: AssetPayload | None = None,
        message: MessagePayload | None = None,
        category_id: UUID | str | None = None,
        category_names: str = "",
    ) -> dict[str, Any]:
        """Save an item bundle; call only through `Database.transaction()`."""
        self._require_transaction()
        owner_id = self._require_owner(owner_telegram_user_id)
        claim = await self.claim(
            owner_id,
            telegram_update_id=telegram_update_id,
        )
        if claim["duplicate"]:
            return claim

        from telegram_library.infrastructure.database.repositories.assets import AssetRepository
        from telegram_library.infrastructure.database.repositories.items import (
            LibraryItemRepository,
        )
        from telegram_library.infrastructure.database.repositories.messages import (
            MessageReferenceRepository,
        )
        from telegram_library.infrastructure.database.repositories.organization import (
            OrganizationRepository,
        )
        from telegram_library.infrastructure.database.repositories.search import SearchRepository

        item = await LibraryItemRepository(self.session).create(
            owner_id,
            content_kind=content_kind,
            caption=caption,
            plain_text=plain_text,
            url=url,
        )
        if asset is not None:
            await AssetRepository(self.session).create(
                owner_id,
                item_id=item["id"],
                asset_kind=asset.asset_kind,
                telegram_file_id=asset.telegram_file_id,
                telegram_file_unique_id=asset.telegram_file_unique_id,
                file_name=asset.file_name,
                mime_type=asset.mime_type,
                file_size_bytes=asset.file_size_bytes,
                width=asset.width,
                height=asset.height,
                duration_seconds=asset.duration_seconds,
            )
        if message is not None:
            await MessageReferenceRepository(self.session).create(
                owner_id,
                item_id=item["id"],
                telegram_chat_id=message.telegram_chat_id,
                telegram_message_id=message.telegram_message_id,
                message_date=message.message_date,
            )
        if category_id is not None:
            await OrganizationRepository(self.session).assign_category(
                owner_id,
                item_id=item["id"],
                category_id=category_id,
            )
        await SearchRepository(self.session).upsert(
            owner_id,
            item_id=item["id"],
            filename=asset.file_name if asset and asset.file_name else "",
            caption=caption or "",
            url=url or "",
            plain_text=plain_text or "",
            category_names=category_names,
        )
        event = await self.record(
            owner_id,
            telegram_update_id=telegram_update_id,
            status="succeeded",
            item_id=item["id"],
        )
        return {"duplicate": False, "item": item, "event": event}

    async def save_media_group_item(
        self,
        owner_telegram_user_id: int,
        *,
        telegram_update_ids: list[int],
        media_group_id: str,
        media_group_chat_id: int,
        caption: str | None = None,
        plain_text: str | None = None,
        url: str | None = None,
        assets: list[AssetPayload] | None = None,
        messages: list[MessagePayload] | None = None,
        category_id: UUID | str | None = None,
        category_names: str = "",
    ) -> dict[str, Any]:
        """Append one Telegram album message to a single owner-scoped item."""
        self._require_transaction()
        owner_id = self._require_owner(owner_telegram_user_id)
        if not telegram_update_ids or not media_group_id.strip() or media_group_chat_id == 0:
            raise ValueError("media group identity must not be empty")
        assets = assets or []
        messages = messages or []

        from telegram_library.infrastructure.database.repositories.assets import AssetRepository
        from telegram_library.infrastructure.database.repositories.items import (
            LibraryItemRepository,
        )
        from telegram_library.infrastructure.database.repositories.messages import (
            MessageReferenceRepository,
        )
        from telegram_library.infrastructure.database.repositories.organization import (
            OrganizationRepository,
        )
        from telegram_library.infrastructure.database.repositories.search import SearchRepository

        item_repository = LibraryItemRepository(self.session)
        claims = [
            await self.claim(owner_id, telegram_update_id=update_id)
            for update_id in telegram_update_ids
        ]
        new_update_ids = [
            update_id
            for update_id, claim in zip(telegram_update_ids, claims, strict=True)
            if not claim["duplicate"]
        ]
        if not new_update_ids:
            item_id = next(
                (
                    claim.get("item_id") or claim.get("event", {}).get("item_id")
                    for claim in claims
                    if claim.get("item_id") or claim.get("event", {}).get("item_id")
                ),
                None,
            )
            return {"duplicate": True, "item_id": item_id, "group_created": False}

        item, group_created = await item_repository.get_or_create_media_group(
            owner_id,
            chat_id=media_group_chat_id,
            media_group_id=media_group_id,
            caption=caption,
            plain_text=plain_text,
            url=url,
        )
        if group_created:
            if category_id is not None:
                await OrganizationRepository(self.session).assign_category(
                    owner_id,
                    item_id=item["id"],
                    category_id=category_id,
                )
        else:
            item = await item_repository.append_collection_metadata(
                owner_id,
                item["id"],
                plain_text=plain_text,
                url=url,
            )

        asset_repository = AssetRepository(self.session)
        for asset in assets:
            await asset_repository.create(
                owner_id,
                item_id=item["id"],
                asset_kind=asset.asset_kind,
                telegram_file_id=asset.telegram_file_id,
                telegram_file_unique_id=asset.telegram_file_unique_id,
                file_name=asset.file_name,
                mime_type=asset.mime_type,
                file_size_bytes=asset.file_size_bytes,
                width=asset.width,
                height=asset.height,
                duration_seconds=asset.duration_seconds,
            )
        message_repository = MessageReferenceRepository(self.session)
        for reference in messages:
            await message_repository.create(
                owner_id,
                item_id=item["id"],
                telegram_chat_id=reference.telegram_chat_id,
                telegram_message_id=reference.telegram_message_id,
                message_date=reference.message_date,
            )

        stored_assets = await asset_repository.list_for_item(owner_id, item["id"])
        item = await item_repository.append_collection_metadata(
            owner_id,
            item["id"],
            caption=self._collection_caption(stored_assets),
        )

        await SearchRepository(self.session).refresh_for_item(owner_id, item["id"])
        for update_id in new_update_ids:
            await self.record(
                owner_id,
                telegram_update_id=update_id,
                status="succeeded",
                item_id=item["id"],
            )
        return {
            "duplicate": False,
            "item": item,
            "item_id": item["id"],
            "group_created": group_created,
        }
