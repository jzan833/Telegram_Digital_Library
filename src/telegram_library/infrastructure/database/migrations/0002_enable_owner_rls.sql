-- Telegram Personal Digital Library
-- Migration 0002: database-level owner isolation with PostgreSQL RLS
--
-- The application must set app.current_telegram_user_id at the start of every
-- runtime session/transaction. Missing context intentionally matches no rows.

BEGIN;

CREATE OR REPLACE FUNCTION public.current_telegram_user_id()
RETURNS BIGINT
LANGUAGE SQL
STABLE
AS $$
    SELECT NULLIF(current_setting('app.current_telegram_user_id', true), '')::BIGINT;
$$;

ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE users FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS users_owner_isolation ON users;
CREATE POLICY users_owner_isolation ON users
    USING (telegram_user_id = public.current_telegram_user_id())
    WITH CHECK (telegram_user_id = public.current_telegram_user_id());

ALTER TABLE fsm_states ENABLE ROW LEVEL SECURITY;
ALTER TABLE fsm_states FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS fsm_states_owner_isolation ON fsm_states;
CREATE POLICY fsm_states_owner_isolation ON fsm_states
    USING (owner_telegram_user_id = public.current_telegram_user_id())
    WITH CHECK (owner_telegram_user_id = public.current_telegram_user_id());

ALTER TABLE library_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE library_items FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS library_items_owner_isolation ON library_items;
CREATE POLICY library_items_owner_isolation ON library_items
    USING (owner_telegram_user_id = public.current_telegram_user_id())
    WITH CHECK (owner_telegram_user_id = public.current_telegram_user_id());

ALTER TABLE telegram_assets ENABLE ROW LEVEL SECURITY;
ALTER TABLE telegram_assets FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS telegram_assets_owner_isolation ON telegram_assets;
CREATE POLICY telegram_assets_owner_isolation ON telegram_assets
    USING (owner_telegram_user_id = public.current_telegram_user_id())
    WITH CHECK (owner_telegram_user_id = public.current_telegram_user_id());

ALTER TABLE telegram_message_refs ENABLE ROW LEVEL SECURITY;
ALTER TABLE telegram_message_refs FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS telegram_message_refs_owner_isolation ON telegram_message_refs;
CREATE POLICY telegram_message_refs_owner_isolation ON telegram_message_refs
    USING (owner_telegram_user_id = public.current_telegram_user_id())
    WITH CHECK (owner_telegram_user_id = public.current_telegram_user_id());

ALTER TABLE ingestion_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE ingestion_events FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS ingestion_events_owner_isolation ON ingestion_events;
CREATE POLICY ingestion_events_owner_isolation ON ingestion_events
    USING (owner_telegram_user_id = public.current_telegram_user_id())
    WITH CHECK (owner_telegram_user_id = public.current_telegram_user_id());

ALTER TABLE categories ENABLE ROW LEVEL SECURITY;
ALTER TABLE categories FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS categories_owner_isolation ON categories;
CREATE POLICY categories_owner_isolation ON categories
    USING (owner_telegram_user_id = public.current_telegram_user_id())
    WITH CHECK (owner_telegram_user_id = public.current_telegram_user_id());

ALTER TABLE item_categories ENABLE ROW LEVEL SECURITY;
ALTER TABLE item_categories FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS item_categories_owner_isolation ON item_categories;
CREATE POLICY item_categories_owner_isolation ON item_categories
    USING (owner_telegram_user_id = public.current_telegram_user_id())
    WITH CHECK (owner_telegram_user_id = public.current_telegram_user_id());

ALTER TABLE tags ENABLE ROW LEVEL SECURITY;
ALTER TABLE tags FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tags_owner_isolation ON tags;
CREATE POLICY tags_owner_isolation ON tags
    USING (owner_telegram_user_id = public.current_telegram_user_id())
    WITH CHECK (owner_telegram_user_id = public.current_telegram_user_id());

ALTER TABLE item_tags ENABLE ROW LEVEL SECURITY;
ALTER TABLE item_tags FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS item_tags_owner_isolation ON item_tags;
CREATE POLICY item_tags_owner_isolation ON item_tags
    USING (owner_telegram_user_id = public.current_telegram_user_id())
    WITH CHECK (owner_telegram_user_id = public.current_telegram_user_id());

ALTER TABLE item_notes ENABLE ROW LEVEL SECURITY;
ALTER TABLE item_notes FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS item_notes_owner_isolation ON item_notes;
CREATE POLICY item_notes_owner_isolation ON item_notes
    USING (owner_telegram_user_id = public.current_telegram_user_id())
    WITH CHECK (owner_telegram_user_id = public.current_telegram_user_id());

ALTER TABLE favorites ENABLE ROW LEVEL SECURITY;
ALTER TABLE favorites FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS favorites_owner_isolation ON favorites;
CREATE POLICY favorites_owner_isolation ON favorites
    USING (owner_telegram_user_id = public.current_telegram_user_id())
    WITH CHECK (owner_telegram_user_id = public.current_telegram_user_id());

ALTER TABLE item_search ENABLE ROW LEVEL SECURITY;
ALTER TABLE item_search FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS item_search_owner_isolation ON item_search;
CREATE POLICY item_search_owner_isolation ON item_search
    USING (owner_telegram_user_id = public.current_telegram_user_id())
    WITH CHECK (owner_telegram_user_id = public.current_telegram_user_id());

COMMIT;
