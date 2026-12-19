-- Telegram Personal Digital Library
-- Migration 0001: ownership-safe PostgreSQL schema
--
-- This migration stores Telegram references and metadata only. File contents
-- remain on Telegram and are never copied into PostgreSQL.

BEGIN;

CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE users (
    telegram_user_id BIGINT PRIMARY KEY,
    username TEXT,
    first_name TEXT,
    last_name TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Conversation state is persisted because webhook/serverless instances are
-- not guaranteed to keep the same in-memory process between Telegram updates.
CREATE TABLE fsm_states (
    owner_telegram_user_id BIGINT NOT NULL,
    bot_id BIGINT NOT NULL,
    chat_id BIGINT NOT NULL,
    user_id BIGINT NOT NULL,
    thread_id BIGINT NOT NULL DEFAULT 0,
    business_connection_id TEXT NOT NULL DEFAULT '',
    destiny TEXT NOT NULL,
    is_guest BOOLEAN NOT NULL DEFAULT FALSE,
    state TEXT,
    data JSONB NOT NULL DEFAULT '{}'::JSONB,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT fk_fsm_states_owner
        FOREIGN KEY (owner_telegram_user_id)
        REFERENCES users (telegram_user_id)
        ON DELETE CASCADE,
    CONSTRAINT pk_fsm_states PRIMARY KEY (
        owner_telegram_user_id,
        bot_id,
        chat_id,
        user_id,
        thread_id,
        business_connection_id,
        destiny,
        is_guest
    )
);

CREATE INDEX ix_fsm_states_owner_updated
    ON fsm_states (owner_telegram_user_id, updated_at DESC);

CREATE TABLE library_items (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_telegram_user_id BIGINT NOT NULL,
    content_kind TEXT NOT NULL CHECK (
        content_kind IN ('pdf', 'document', 'file', 'photo', 'video', 'audio', 'voice', 'url', 'text', 'collection')
    ),
    caption TEXT,
    plain_text TEXT,
    url TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_accessed_at TIMESTAMPTZ,
    CONSTRAINT fk_library_items_owner
        FOREIGN KEY (owner_telegram_user_id)
        REFERENCES users (telegram_user_id)
        ON DELETE CASCADE,
    CONSTRAINT uq_library_items_owner_id
        UNIQUE (owner_telegram_user_id, id)
);

CREATE INDEX ix_library_items_owner_created
    ON library_items (owner_telegram_user_id, created_at DESC);
CREATE INDEX ix_library_items_owner_accessed
    ON library_items (owner_telegram_user_id, last_accessed_at DESC NULLS LAST);

CREATE TABLE telegram_assets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_telegram_user_id BIGINT NOT NULL,
    item_id UUID NOT NULL,
    asset_kind TEXT NOT NULL CHECK (
        asset_kind IN ('document', 'file', 'photo', 'video', 'audio', 'voice')
    ),
    telegram_file_id TEXT NOT NULL,
    telegram_file_unique_id TEXT,
    file_name TEXT,
    mime_type TEXT,
    file_size_bytes BIGINT CHECK (file_size_bytes IS NULL OR file_size_bytes >= 0),
    width INTEGER CHECK (width IS NULL OR width >= 0),
    height INTEGER CHECK (height IS NULL OR height >= 0),
    duration_seconds INTEGER CHECK (duration_seconds IS NULL OR duration_seconds >= 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT fk_telegram_assets_owner
        FOREIGN KEY (owner_telegram_user_id)
        REFERENCES users (telegram_user_id)
        ON DELETE CASCADE,
    CONSTRAINT fk_telegram_assets_item_owner
        FOREIGN KEY (owner_telegram_user_id, item_id)
        REFERENCES library_items (owner_telegram_user_id, id)
        ON DELETE CASCADE,
    CONSTRAINT uq_telegram_assets_owner_item_file
        UNIQUE (owner_telegram_user_id, item_id, telegram_file_id),
    CONSTRAINT uq_telegram_assets_owner_id
        UNIQUE (owner_telegram_user_id, id)
);

CREATE INDEX ix_telegram_assets_owner_item
    ON telegram_assets (owner_telegram_user_id, item_id);

CREATE TABLE telegram_message_refs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_telegram_user_id BIGINT NOT NULL,
    item_id UUID NOT NULL,
    telegram_chat_id BIGINT NOT NULL,
    telegram_message_id BIGINT NOT NULL,
    message_date TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT fk_telegram_message_refs_owner
        FOREIGN KEY (owner_telegram_user_id)
        REFERENCES users (telegram_user_id)
        ON DELETE CASCADE,
    CONSTRAINT fk_telegram_message_refs_item_owner
        FOREIGN KEY (owner_telegram_user_id, item_id)
        REFERENCES library_items (owner_telegram_user_id, id)
        ON DELETE CASCADE,
    CONSTRAINT uq_telegram_message_refs_owner_message
        UNIQUE (owner_telegram_user_id, telegram_chat_id, telegram_message_id),
    CONSTRAINT uq_telegram_message_refs_owner_id
        UNIQUE (owner_telegram_user_id, id)
);

CREATE INDEX ix_telegram_message_refs_owner_item
    ON telegram_message_refs (owner_telegram_user_id, item_id);

CREATE TABLE ingestion_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_telegram_user_id BIGINT NOT NULL,
    telegram_update_id BIGINT NOT NULL,
    item_id UUID,
    status TEXT NOT NULL DEFAULT 'received' CHECK (
        status IN ('received', 'processing', 'succeeded', 'failed')
    ),
    error_code TEXT,
    received_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at TIMESTAMPTZ,
    CONSTRAINT fk_ingestion_events_owner
        FOREIGN KEY (owner_telegram_user_id)
        REFERENCES users (telegram_user_id)
        ON DELETE CASCADE,
    CONSTRAINT fk_ingestion_events_item_owner
        FOREIGN KEY (owner_telegram_user_id, item_id)
        REFERENCES library_items (owner_telegram_user_id, id)
        ON DELETE CASCADE,
    CONSTRAINT uq_ingestion_events_owner_update
        UNIQUE (owner_telegram_user_id, telegram_update_id),
    CONSTRAINT uq_ingestion_events_owner_id
        UNIQUE (owner_telegram_user_id, id),
    CONSTRAINT ck_ingestion_events_completion CHECK (
        (status IN ('succeeded', 'failed') AND completed_at IS NOT NULL)
        OR (status IN ('received', 'processing') AND completed_at IS NULL)
    )
);

CREATE INDEX ix_ingestion_events_owner_status
    ON ingestion_events (owner_telegram_user_id, status, received_at DESC);

CREATE TABLE categories (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_telegram_user_id BIGINT NOT NULL,
    parent_category_id UUID,
    name TEXT NOT NULL CHECK (length(btrim(name)) > 0),
    name_normalized TEXT NOT NULL CHECK (length(btrim(name_normalized)) > 0),
    is_system BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT fk_categories_owner
        FOREIGN KEY (owner_telegram_user_id)
        REFERENCES users (telegram_user_id)
        ON DELETE CASCADE,
    CONSTRAINT fk_categories_parent_owner
        FOREIGN KEY (owner_telegram_user_id, parent_category_id)
        REFERENCES categories (owner_telegram_user_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT uq_categories_owner_id
        UNIQUE (owner_telegram_user_id, id),
    CONSTRAINT ck_categories_not_own_parent CHECK (
        parent_category_id IS NULL OR parent_category_id <> id
    )
);

CREATE UNIQUE INDEX uq_categories_owner_parent_name
    ON categories (
        owner_telegram_user_id,
        COALESCE(parent_category_id, '00000000-0000-0000-0000-000000000000'::UUID),
        name_normalized
    );
CREATE INDEX ix_categories_owner_parent
    ON categories (owner_telegram_user_id, parent_category_id);

CREATE TABLE item_categories (
    owner_telegram_user_id BIGINT NOT NULL,
    item_id UUID NOT NULL,
    category_id UUID NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (owner_telegram_user_id, item_id, category_id),
    CONSTRAINT fk_item_categories_owner
        FOREIGN KEY (owner_telegram_user_id)
        REFERENCES users (telegram_user_id)
        ON DELETE CASCADE,
    CONSTRAINT fk_item_categories_item_owner
        FOREIGN KEY (owner_telegram_user_id, item_id)
        REFERENCES library_items (owner_telegram_user_id, id)
        ON DELETE CASCADE,
    CONSTRAINT fk_item_categories_category_owner
        FOREIGN KEY (owner_telegram_user_id, category_id)
        REFERENCES categories (owner_telegram_user_id, id)
        ON DELETE CASCADE
);

CREATE INDEX ix_item_categories_owner_category
    ON item_categories (owner_telegram_user_id, category_id);

CREATE TABLE tags (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_telegram_user_id BIGINT NOT NULL,
    name TEXT NOT NULL CHECK (length(btrim(name)) > 0),
    name_normalized TEXT NOT NULL CHECK (length(btrim(name_normalized)) > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT fk_tags_owner
        FOREIGN KEY (owner_telegram_user_id)
        REFERENCES users (telegram_user_id)
        ON DELETE CASCADE,
    CONSTRAINT uq_tags_owner_id
        UNIQUE (owner_telegram_user_id, id),
    CONSTRAINT uq_tags_owner_name
        UNIQUE (owner_telegram_user_id, name_normalized)
);

CREATE TABLE item_tags (
    owner_telegram_user_id BIGINT NOT NULL,
    item_id UUID NOT NULL,
    tag_id UUID NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (owner_telegram_user_id, item_id, tag_id),
    CONSTRAINT fk_item_tags_owner
        FOREIGN KEY (owner_telegram_user_id)
        REFERENCES users (telegram_user_id)
        ON DELETE CASCADE,
    CONSTRAINT fk_item_tags_item_owner
        FOREIGN KEY (owner_telegram_user_id, item_id)
        REFERENCES library_items (owner_telegram_user_id, id)
        ON DELETE CASCADE,
    CONSTRAINT fk_item_tags_tag_owner
        FOREIGN KEY (owner_telegram_user_id, tag_id)
        REFERENCES tags (owner_telegram_user_id, id)
        ON DELETE CASCADE
);

CREATE INDEX ix_item_tags_owner_tag
    ON item_tags (owner_telegram_user_id, tag_id);

CREATE TABLE item_notes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_telegram_user_id BIGINT NOT NULL,
    item_id UUID NOT NULL,
    body TEXT NOT NULL CHECK (length(btrim(body)) > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT fk_item_notes_owner
        FOREIGN KEY (owner_telegram_user_id)
        REFERENCES users (telegram_user_id)
        ON DELETE CASCADE,
    CONSTRAINT fk_item_notes_item_owner
        FOREIGN KEY (owner_telegram_user_id, item_id)
        REFERENCES library_items (owner_telegram_user_id, id)
        ON DELETE CASCADE,
    CONSTRAINT uq_item_notes_owner_id
        UNIQUE (owner_telegram_user_id, id)
);

CREATE INDEX ix_item_notes_owner_item
    ON item_notes (owner_telegram_user_id, item_id, created_at DESC);

CREATE TABLE favorites (
    owner_telegram_user_id BIGINT NOT NULL,
    item_id UUID NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (owner_telegram_user_id, item_id),
    CONSTRAINT fk_favorites_owner
        FOREIGN KEY (owner_telegram_user_id)
        REFERENCES users (telegram_user_id)
        ON DELETE CASCADE,
    CONSTRAINT fk_favorites_item_owner
        FOREIGN KEY (owner_telegram_user_id, item_id)
        REFERENCES library_items (owner_telegram_user_id, id)
        ON DELETE CASCADE
);

CREATE INDEX ix_favorites_owner_created
    ON favorites (owner_telegram_user_id, created_at DESC);

CREATE TABLE item_search (
    owner_telegram_user_id BIGINT NOT NULL,
    item_id UUID NOT NULL,
    filename TEXT NOT NULL DEFAULT '',
    caption TEXT NOT NULL DEFAULT '',
    url TEXT NOT NULL DEFAULT '',
    plain_text TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    category_names TEXT NOT NULL DEFAULT '',
    tag_names TEXT NOT NULL DEFAULT '',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    search_vector TSVECTOR GENERATED ALWAYS AS (
        setweight(to_tsvector('simple'::regconfig, coalesce(filename, '')), 'A') ||
        setweight(to_tsvector('simple'::regconfig, coalesce(caption, '')), 'A') ||
        setweight(to_tsvector('simple'::regconfig, coalesce(url, '')), 'B') ||
        setweight(to_tsvector('simple'::regconfig, coalesce(plain_text, '')), 'B') ||
        setweight(to_tsvector('simple'::regconfig, coalesce(notes, '')), 'B') ||
        setweight(to_tsvector('simple'::regconfig, coalesce(category_names, '')), 'C') ||
        setweight(to_tsvector('simple'::regconfig, coalesce(tag_names, '')), 'C')
    ) STORED,
    PRIMARY KEY (owner_telegram_user_id, item_id),
    CONSTRAINT fk_item_search_owner
        FOREIGN KEY (owner_telegram_user_id)
        REFERENCES users (telegram_user_id)
        ON DELETE CASCADE,
    CONSTRAINT fk_item_search_item_owner
        FOREIGN KEY (owner_telegram_user_id, item_id)
        REFERENCES library_items (owner_telegram_user_id, id)
        ON DELETE CASCADE
);

CREATE INDEX ix_item_search_owner_vector
    ON item_search USING GIN (search_vector);

COMMIT;
