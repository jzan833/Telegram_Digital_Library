"""SQLAlchemy table metadata matching the initial PostgreSQL migration."""

from __future__ import annotations

from sqlalchemy import (
    BIGINT,
    BOOLEAN,
    INTEGER,
    TEXT,
    TIMESTAMP,
    UUID,
    Column,
    ForeignKey,
    ForeignKeyConstraint,
    MetaData,
    PrimaryKeyConstraint,
    Table,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR

metadata = MetaData()

users = Table(
    "users",
    metadata,
    Column("telegram_user_id", BIGINT, primary_key=True),
    Column("username", TEXT),
    Column("first_name", TEXT),
    Column("last_name", TEXT),
    Column("created_at", TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")),
    Column("updated_at", TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")),
)

fsm_states = Table(
    "fsm_states",
    metadata,
    Column("owner_telegram_user_id", BIGINT, nullable=False),
    Column("bot_id", BIGINT, nullable=False),
    Column("chat_id", BIGINT, nullable=False),
    Column("user_id", BIGINT, nullable=False),
    Column("thread_id", BIGINT, nullable=False, server_default=text("0")),
    Column("business_connection_id", TEXT, nullable=False, server_default=text("''")),
    Column("destiny", TEXT, nullable=False),
    Column("is_guest", BOOLEAN, nullable=False, server_default=text("false")),
    Column("state", TEXT),
    Column("data", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("updated_at", TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")),
    ForeignKeyConstraint(
        ["owner_telegram_user_id"],
        ["users.telegram_user_id"],
        ondelete="CASCADE",
        name="fk_fsm_states_owner",
    ),
    PrimaryKeyConstraint(
        "owner_telegram_user_id",
        "bot_id",
        "chat_id",
        "user_id",
        "thread_id",
        "business_connection_id",
        "destiny",
        "is_guest",
        name="pk_fsm_states",
    ),
)

library_items = Table(
    "library_items",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    Column(
        "owner_telegram_user_id",
        BIGINT,
        ForeignKey("users.telegram_user_id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("content_kind", TEXT, nullable=False),
    Column("caption", TEXT),
    Column("plain_text", TEXT),
    Column("url", TEXT),
    Column("telegram_media_group_id", TEXT),
    Column("telegram_media_group_chat_id", BIGINT),
    Column("created_at", TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")),
    Column("updated_at", TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")),
    Column("last_accessed_at", TIMESTAMP(timezone=True)),
    UniqueConstraint("owner_telegram_user_id", "id", name="uq_library_items_owner_id"),
)

telegram_assets = Table(
    "telegram_assets",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    Column(
        "owner_telegram_user_id",
        BIGINT,
        ForeignKey("users.telegram_user_id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("item_id", UUID(as_uuid=True), nullable=False),
    Column("asset_kind", TEXT, nullable=False),
    Column("telegram_file_id", TEXT, nullable=False),
    Column("telegram_file_unique_id", TEXT),
    Column("file_name", TEXT),
    Column("mime_type", TEXT),
    Column("file_size_bytes", BIGINT),
    Column("width", INTEGER),
    Column("height", INTEGER),
    Column("duration_seconds", INTEGER),
    Column("created_at", TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")),
    ForeignKeyConstraint(
        ["owner_telegram_user_id", "item_id"],
        ["library_items.owner_telegram_user_id", "library_items.id"],
        ondelete="CASCADE",
        name="fk_telegram_assets_item_owner",
    ),
    UniqueConstraint(
        "owner_telegram_user_id",
        "item_id",
        "telegram_file_id",
        name="uq_telegram_assets_owner_item_file",
    ),
    UniqueConstraint("owner_telegram_user_id", "id", name="uq_telegram_assets_owner_id"),
)

telegram_message_refs = Table(
    "telegram_message_refs",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    Column(
        "owner_telegram_user_id",
        BIGINT,
        ForeignKey("users.telegram_user_id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("item_id", UUID(as_uuid=True), nullable=False),
    Column("telegram_chat_id", BIGINT, nullable=False),
    Column("telegram_message_id", BIGINT, nullable=False),
    Column("message_date", TIMESTAMP(timezone=True)),
    Column("created_at", TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")),
    ForeignKeyConstraint(
        ["owner_telegram_user_id", "item_id"],
        ["library_items.owner_telegram_user_id", "library_items.id"],
        ondelete="CASCADE",
        name="fk_telegram_message_refs_item_owner",
    ),
    UniqueConstraint(
        "owner_telegram_user_id",
        "telegram_chat_id",
        "telegram_message_id",
        name="uq_telegram_message_refs_owner_message",
    ),
    UniqueConstraint("owner_telegram_user_id", "id", name="uq_telegram_message_refs_owner_id"),
)

ingestion_events = Table(
    "ingestion_events",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    Column(
        "owner_telegram_user_id",
        BIGINT,
        ForeignKey("users.telegram_user_id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("telegram_update_id", BIGINT, nullable=False),
    Column("item_id", UUID(as_uuid=True)),
    Column("status", TEXT, nullable=False, server_default=text("'received'")),
    Column("error_code", TEXT),
    Column("received_at", TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")),
    Column("completed_at", TIMESTAMP(timezone=True)),
    ForeignKeyConstraint(
        ["owner_telegram_user_id", "item_id"],
        ["library_items.owner_telegram_user_id", "library_items.id"],
        ondelete="CASCADE",
        name="fk_ingestion_events_item_owner",
    ),
    UniqueConstraint(
        "owner_telegram_user_id",
        "telegram_update_id",
        name="uq_ingestion_events_owner_update",
    ),
    UniqueConstraint("owner_telegram_user_id", "id", name="uq_ingestion_events_owner_id"),
)

categories = Table(
    "categories",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    Column(
        "owner_telegram_user_id",
        BIGINT,
        ForeignKey("users.telegram_user_id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("parent_category_id", UUID(as_uuid=True)),
    Column("name", TEXT, nullable=False),
    Column("name_normalized", TEXT, nullable=False),
    Column("is_system", BOOLEAN, nullable=False, server_default=text("false")),
    Column("created_at", TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")),
    Column("updated_at", TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")),
    ForeignKeyConstraint(
        ["owner_telegram_user_id", "parent_category_id"],
        ["categories.owner_telegram_user_id", "categories.id"],
        ondelete="RESTRICT",
        name="fk_categories_parent_owner",
    ),
    UniqueConstraint("owner_telegram_user_id", "id", name="uq_categories_owner_id"),
)

item_categories = Table(
    "item_categories",
    metadata,
    Column("owner_telegram_user_id", BIGINT, nullable=False),
    Column("item_id", UUID(as_uuid=True), nullable=False),
    Column("category_id", UUID(as_uuid=True), nullable=False),
    Column("created_at", TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")),
    ForeignKeyConstraint(
        ["owner_telegram_user_id"],
        ["users.telegram_user_id"],
        ondelete="CASCADE",
        name="fk_item_categories_owner",
    ),
    ForeignKeyConstraint(
        ["owner_telegram_user_id", "item_id"],
        ["library_items.owner_telegram_user_id", "library_items.id"],
        ondelete="CASCADE",
        name="fk_item_categories_item_owner",
    ),
    ForeignKeyConstraint(
        ["owner_telegram_user_id", "category_id"],
        ["categories.owner_telegram_user_id", "categories.id"],
        ondelete="CASCADE",
        name="fk_item_categories_category_owner",
    ),
    PrimaryKeyConstraint(
        "owner_telegram_user_id",
        "item_id",
        "category_id",
        name="pk_item_categories",
    ),
)

tags = Table(
    "tags",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    Column(
        "owner_telegram_user_id",
        BIGINT,
        ForeignKey("users.telegram_user_id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("name", TEXT, nullable=False),
    Column("name_normalized", TEXT, nullable=False),
    Column("created_at", TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")),
    Column("updated_at", TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")),
    UniqueConstraint("owner_telegram_user_id", "id", name="uq_tags_owner_id"),
    UniqueConstraint("owner_telegram_user_id", "name_normalized", name="uq_tags_owner_name"),
)

item_tags = Table(
    "item_tags",
    metadata,
    Column("owner_telegram_user_id", BIGINT, nullable=False),
    Column("item_id", UUID(as_uuid=True), nullable=False),
    Column("tag_id", UUID(as_uuid=True), nullable=False),
    Column("created_at", TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")),
    ForeignKeyConstraint(
        ["owner_telegram_user_id"],
        ["users.telegram_user_id"],
        ondelete="CASCADE",
        name="fk_item_tags_owner",
    ),
    ForeignKeyConstraint(
        ["owner_telegram_user_id", "item_id"],
        ["library_items.owner_telegram_user_id", "library_items.id"],
        ondelete="CASCADE",
        name="fk_item_tags_item_owner",
    ),
    ForeignKeyConstraint(
        ["owner_telegram_user_id", "tag_id"],
        ["tags.owner_telegram_user_id", "tags.id"],
        ondelete="CASCADE",
        name="fk_item_tags_tag_owner",
    ),
    PrimaryKeyConstraint("owner_telegram_user_id", "item_id", "tag_id", name="pk_item_tags"),
)

item_notes = Table(
    "item_notes",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    Column(
        "owner_telegram_user_id",
        BIGINT,
        ForeignKey("users.telegram_user_id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("item_id", UUID(as_uuid=True), nullable=False),
    Column("body", TEXT, nullable=False),
    Column("created_at", TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")),
    Column("updated_at", TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")),
    ForeignKeyConstraint(
        ["owner_telegram_user_id", "item_id"],
        ["library_items.owner_telegram_user_id", "library_items.id"],
        ondelete="CASCADE",
        name="fk_item_notes_item_owner",
    ),
    UniqueConstraint("owner_telegram_user_id", "id", name="uq_item_notes_owner_id"),
)

favorites = Table(
    "favorites",
    metadata,
    Column("owner_telegram_user_id", BIGINT, nullable=False),
    Column("item_id", UUID(as_uuid=True), nullable=False),
    Column("created_at", TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")),
    ForeignKeyConstraint(
        ["owner_telegram_user_id"],
        ["users.telegram_user_id"],
        ondelete="CASCADE",
        name="fk_favorites_owner",
    ),
    ForeignKeyConstraint(
        ["owner_telegram_user_id", "item_id"],
        ["library_items.owner_telegram_user_id", "library_items.id"],
        ondelete="CASCADE",
        name="fk_favorites_item_owner",
    ),
    PrimaryKeyConstraint("owner_telegram_user_id", "item_id", name="pk_favorites"),
)

item_search = Table(
    "item_search",
    metadata,
    Column("owner_telegram_user_id", BIGINT, nullable=False),
    Column("item_id", UUID(as_uuid=True), nullable=False),
    Column("filename", TEXT, nullable=False, server_default=text("''")),
    Column("caption", TEXT, nullable=False, server_default=text("''")),
    Column("url", TEXT, nullable=False, server_default=text("''")),
    Column("plain_text", TEXT, nullable=False, server_default=text("''")),
    Column("notes", TEXT, nullable=False, server_default=text("''")),
    Column("category_names", TEXT, nullable=False, server_default=text("''")),
    Column("tag_names", TEXT, nullable=False, server_default=text("''")),
    Column("updated_at", TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")),
    Column("search_vector", TSVECTOR, nullable=False),
    ForeignKeyConstraint(
        ["owner_telegram_user_id"],
        ["users.telegram_user_id"],
        ondelete="CASCADE",
        name="fk_item_search_owner",
    ),
    ForeignKeyConstraint(
        ["owner_telegram_user_id", "item_id"],
        ["library_items.owner_telegram_user_id", "library_items.id"],
        ondelete="CASCADE",
        name="fk_item_search_item_owner",
    ),
    PrimaryKeyConstraint("owner_telegram_user_id", "item_id", name="pk_item_search"),
)
