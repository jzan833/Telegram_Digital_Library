"""Enumerations used by the content-ingestion boundary."""

from enum import StrEnum


class ContentKind(StrEnum):
    """Content kinds supported by the PostgreSQL library-item schema."""

    PDF = "pdf"
    DOCUMENT = "document"
    FILE = "file"
    PHOTO = "photo"
    VIDEO = "video"
    AUDIO = "audio"
    VOICE = "voice"
    URL = "url"
    TEXT = "text"
    COLLECTION = "collection"


class AssetKind(StrEnum):
    """Telegram-hosted media kinds whose references are persisted."""

    DOCUMENT = "document"
    FILE = "file"
    PHOTO = "photo"
    VIDEO = "video"
    AUDIO = "audio"
    VOICE = "voice"
