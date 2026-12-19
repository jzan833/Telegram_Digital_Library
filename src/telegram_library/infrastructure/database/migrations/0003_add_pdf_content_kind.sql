-- Telegram Personal Digital Library
-- Migration 0003: allow PDF items created by the PDF/file classifier

BEGIN;

ALTER TABLE library_items
    DROP CONSTRAINT IF EXISTS library_items_content_kind_check;

ALTER TABLE library_items
    ADD CONSTRAINT library_items_content_kind_check CHECK (
        content_kind IN ('pdf', 'document', 'file', 'photo', 'video', 'audio', 'voice', 'url', 'text', 'collection')
    );

COMMIT;
