from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest
from aiogram.types import Audio, Chat, Document, Message, PhotoSize, User, Video, Voice

from telegram_library.application.services.ingestion import IngestionService
from telegram_library.domain.enums import ContentKind
from telegram_library.domain.errors import ProtectedContentError, UnsupportedContentError
from telegram_library.infrastructure.telegram.adapter import TelegramAdapter
from telegram_library.localization.my import messages

OWNER_ID = 810000001
CHAT_ID = 810000002
MESSAGE_DATE = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)


def make_message(**kwargs: object) -> Message:
    return Message(
        message_id=kwargs.pop("message_id", 7),
        date=MESSAGE_DATE,
        chat=Chat(id=CHAT_ID, type="private"),
        from_user=User(id=OWNER_ID, is_bot=False, first_name="Test", username="tester"),
        **kwargs,
    )


class FakeWork:
    def __init__(self, *, duplicate: bool = False) -> None:
        self.inbox_id = uuid4()
        self.item_id = uuid4()
        self.duplicate = duplicate
        self.profile: dict[str, object] | None = None
        self.save_kwargs: dict[str, object] | None = None
        self.group_save_kwargs: dict[str, object] | None = None
        self.save_calls = 0
        self.failed_events: list[dict[str, object]] = []
        self.users = SimpleNamespace(upsert=self.upsert_user)
        self.categories = SimpleNamespace(get_or_create_inbox=self.get_or_create_inbox)
        self.ingestion = SimpleNamespace(
            save_item=self.save_item,
            save_media_group_item=self.save_media_group_item,
            record_failure=self.record_failure,
        )

    async def upsert_user(self, owner_id: int, **profile: object) -> None:
        self.profile = {"owner_id": owner_id, **profile}

    async def get_or_create_inbox(self, owner_id: int) -> dict[str, object]:
        assert owner_id == OWNER_ID
        return {"id": self.inbox_id, "name": "Inbox"}

    async def save_item(self, owner_id: int, **kwargs: object) -> dict[str, object]:
        assert owner_id == OWNER_ID
        self.save_calls += 1
        self.save_kwargs = kwargs
        if self.duplicate:
            return {"duplicate": True, "item_id": self.item_id}
        return {"duplicate": False, "item": {"id": self.item_id}}

    async def save_media_group_item(self, owner_id: int, **kwargs: object) -> dict[str, object]:
        assert owner_id == OWNER_ID
        self.group_save_kwargs = kwargs
        return {
            "duplicate": False,
            "item": {"id": self.item_id},
            "group_created": True,
        }

    async def record_failure(
        self,
        owner_id: int,
        *,
        telegram_update_id: int,
        error_code: str,
    ) -> dict[str, object]:
        assert owner_id == OWNER_ID
        event = {
            "telegram_update_id": telegram_update_id,
            "status": "failed",
            "error_code": error_code,
        }
        self.failed_events.append(event)
        return event


class FakeDatabase:
    def __init__(self, work: FakeWork) -> None:
        self.work = work

    @asynccontextmanager
    async def transaction(self, owner_id: int):
        assert owner_id == OWNER_ID
        yield self.work


@pytest.mark.asyncio
async def test_document_ingestion_persists_telegram_metadata_and_inbox_reference() -> None:
    work = FakeWork()
    document = Document(
        file_id="document-file-id",
        file_unique_id="document-unique-id",
        file_name="guide.pdf",
        mime_type="application/pdf",
        file_size=2048,
    )
    message = make_message(document=document, caption="A useful guide")

    result = await IngestionService(FakeDatabase(work)).ingest(
        message,
        telegram_update_id=1234,
    )

    assert result.success is True
    assert result.content_kind == ContentKind.PDF.value
    assert result.user_message == messages.CONTENT_SAVED
    assert work.save_kwargs is not None
    assert work.save_kwargs["telegram_update_id"] == 1234
    assert work.save_kwargs["category_id"] == work.inbox_id
    assert work.save_kwargs["category_names"] == "Inbox"
    assert work.save_kwargs["caption"] == "A useful guide"
    asset = work.save_kwargs["asset"]
    assert asset.telegram_file_id == "document-file-id"
    assert asset.telegram_file_unique_id == "document-unique-id"
    assert asset.file_name == "guide.pdf"
    assert asset.mime_type == "application/pdf"
    assert asset.file_size_bytes == 2048
    message_ref = work.save_kwargs["message"]
    assert message_ref.telegram_chat_id == CHAT_ID
    assert message_ref.telegram_message_id == 7
    assert message_ref.message_date == MESSAGE_DATE


def test_non_pdf_document_is_classified_as_a_file() -> None:
    message = make_message(
        document=Document(
            file_id="archive-file-id",
            file_unique_id="archive-unique-id",
            file_name="semester-notes.docx",
            mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
    )

    content = TelegramAdapter().extract_content(message, telegram_update_id=1235)

    assert content.content_kind is ContentKind.FILE
    assert content.asset is not None
    assert content.asset.file_name == "semester-notes.docx"


@pytest.mark.asyncio
async def test_ingestion_supports_photo_video_audio_voice_url_and_text() -> None:
    adapter = TelegramAdapter()
    photo = make_message(
        photo=[
            PhotoSize(file_id="small", file_unique_id="small-u", width=90, height=90),
            PhotoSize(
                file_id="large",
                file_unique_id="large-u",
                width=1000,
                height=800,
                file_size=5000,
            ),
        ]
    )
    video = make_message(
        video=Video(
            file_id="video-id",
            file_unique_id="video-u",
            width=1920,
            height=1080,
            duration=12,
            file_name="clip.mp4",
            mime_type="video/mp4",
            file_size=4000,
        )
    )
    audio = make_message(
        audio=Audio(
            file_id="audio-id",
            file_unique_id="audio-u",
            duration=20,
            file_name="song.mp3",
            mime_type="audio/mpeg",
            file_size=3000,
        )
    )
    voice = make_message(
        voice=Voice(
            file_id="voice-id",
            file_unique_id="voice-u",
            duration=8,
            mime_type="audio/ogg",
            file_size=1000,
        )
    )
    url = make_message(text="https://example.com/library")
    bare_url = make_message(text="www.redhope.site")
    text = make_message(text="plain text saved in my library")

    photo_content = adapter.extract_content(photo, telegram_update_id=1)
    video_content = adapter.extract_content(video, telegram_update_id=2)
    audio_content = adapter.extract_content(audio, telegram_update_id=3)
    voice_content = adapter.extract_content(voice, telegram_update_id=4)
    url_content = adapter.extract_content(url, telegram_update_id=5)
    bare_url_content = adapter.extract_content(bare_url, telegram_update_id=6)
    text_content = adapter.extract_content(text, telegram_update_id=7)

    assert photo_content.asset is not None
    assert photo_content.asset.file_id == "large"
    assert photo_content.asset.width == 1000
    assert video_content.asset is not None and video_content.asset.duration_seconds == 12
    assert audio_content.asset is not None and audio_content.asset.file_name == "song.mp3"
    assert voice_content.asset is not None and voice_content.asset.mime_type == "audio/ogg"
    assert url_content.content_kind is ContentKind.URL
    assert url_content.url == "https://example.com/library"
    assert bare_url_content.content_kind is ContentKind.URL
    assert bare_url_content.url == "www.redhope.site"
    assert text_content.content_kind is ContentKind.TEXT
    assert text_content.plain_text == "plain text saved in my library"


@pytest.mark.asyncio
async def test_media_group_is_saved_as_one_collection_item() -> None:
    work = FakeWork()
    first = make_message(
        message_id=20,
        media_group_id="album-1",
        photo=[PhotoSize(file_id="photo-1", file_unique_id="photo-u1", width=100, height=100)],
    )
    second = make_message(
        message_id=21,
        media_group_id="album-1",
        video=Video(
            file_id="video-1",
            file_unique_id="video-u1",
            width=640,
            height=480,
            duration=4,
        ),
    )

    result = await IngestionService(FakeDatabase(work)).ingest_group(
        [first, second],
        telegram_update_ids=[2001, 2002],
        media_group_id="album-1",
    )

    assert result.success is True
    assert result.content_kind == ContentKind.COLLECTION.value
    assert result.group_created is True
    assert work.group_save_kwargs is not None
    assert work.group_save_kwargs["media_group_id"] == "album-1"
    assert len(work.group_save_kwargs["assets"]) == 2
    assert len(work.group_save_kwargs["messages"]) == 2


@pytest.mark.asyncio
async def test_protected_and_unsupported_content_return_safe_burmese_failures() -> None:
    protected = make_message(has_protected_content=True, text="secret")
    unsupported = make_message()

    with pytest.raises(ProtectedContentError):
        TelegramAdapter().extract_content(protected, telegram_update_id=10)
    with pytest.raises(UnsupportedContentError):
        TelegramAdapter().extract_content(unsupported, telegram_update_id=11)

    protected_work = FakeWork()
    unsupported_work = FakeWork()
    protected_result = await IngestionService(FakeDatabase(protected_work)).ingest(
        protected,
        telegram_update_id=10,
    )
    unsupported_result = await IngestionService(FakeDatabase(unsupported_work)).ingest(
        unsupported,
        telegram_update_id=11,
    )

    assert protected_result.success is False
    assert protected_result.error_code == "protected"
    assert protected_result.user_message == messages.CONTENT_PROTECTED
    assert protected_work.failed_events[0]["error_code"] == "protected"
    assert unsupported_result.success is False
    assert unsupported_result.error_code == "unsupported"
    assert unsupported_result.user_message == messages.CONTENT_UNSUPPORTED
    assert unsupported_work.failed_events[0]["error_code"] == "unsupported"


@pytest.mark.asyncio
async def test_repeated_update_is_reported_without_creating_a_second_item() -> None:
    work = FakeWork(duplicate=True)
    message = make_message(text="same update")

    result = await IngestionService(FakeDatabase(work)).ingest(
        message,
        telegram_update_id=9001,
    )

    assert result.success is True
    assert result.duplicate is True
    assert result.item_id == work.item_id
    assert result.user_message == messages.CONTENT_ALREADY_SAVED


@pytest.mark.asyncio
async def test_failure_is_recorded_and_same_update_can_retry_successfully() -> None:
    work = FakeWork()
    database = FakeDatabase(work)
    service = IngestionService(database)
    protected = make_message(has_protected_content=True, text="retry me")
    retry = make_message(text="retry me")

    failed = await service.ingest(protected, telegram_update_id=9100)
    saved = await service.ingest(retry, telegram_update_id=9100)

    assert failed.success is False
    assert failed.error_code == "protected"
    assert work.failed_events == [
        {"telegram_update_id": 9100, "status": "failed", "error_code": "protected"}
    ]
    assert saved.success is True
    assert saved.duplicate is False
    assert work.save_calls == 1
