-- Telegram Personal Digital Library
-- Migration 0006: make collection assets idempotent and remove old duplicates

BEGIN;

-- Older deployments could receive the same media-group update concurrently.
-- Keep the first reference to each Telegram file inside an item and remove
-- later copies before adding the database-level guard.
WITH ranked_assets AS (
    SELECT
        id,
        ROW_NUMBER() OVER (
            PARTITION BY owner_telegram_user_id, item_id, telegram_file_id
            ORDER BY created_at, id
        ) AS duplicate_rank
    FROM telegram_assets
)
DELETE FROM telegram_assets AS assets
USING ranked_assets AS ranked
WHERE assets.id = ranked.id
  AND ranked.duplicate_rank > 1;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'uq_telegram_assets_owner_item_file'
          AND conrelid = 'telegram_assets'::regclass
    ) THEN
        ALTER TABLE telegram_assets
            ADD CONSTRAINT uq_telegram_assets_owner_item_file
            UNIQUE (owner_telegram_user_id, item_id, telegram_file_id);
    END IF;
END $$;

COMMIT;
