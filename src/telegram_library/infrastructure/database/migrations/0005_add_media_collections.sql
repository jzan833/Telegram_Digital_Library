-- Telegram Personal Digital Library
-- Migration 0005: group Telegram media albums into one library item

BEGIN;

ALTER TABLE library_items
    ADD COLUMN IF NOT EXISTS telegram_media_group_id TEXT,
    ADD COLUMN IF NOT EXISTS telegram_media_group_chat_id BIGINT;

ALTER TABLE library_items
    DROP CONSTRAINT IF EXISTS library_items_content_kind_check;

ALTER TABLE library_items
    ADD CONSTRAINT library_items_content_kind_check CHECK (
        content_kind IN (
            'pdf', 'document', 'file', 'photo', 'video', 'audio', 'voice',
            'url', 'text', 'collection'
        )
    );

CREATE UNIQUE INDEX IF NOT EXISTS uq_library_items_owner_media_group
    ON library_items (
        owner_telegram_user_id,
        telegram_media_group_chat_id,
        telegram_media_group_id
    )
    WHERE telegram_media_group_id IS NOT NULL
      AND telegram_media_group_chat_id IS NOT NULL;

COMMIT;
