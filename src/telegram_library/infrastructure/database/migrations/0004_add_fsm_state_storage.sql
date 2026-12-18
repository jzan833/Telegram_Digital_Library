-- Telegram Personal Digital Library
-- Migration 0004: persist aiogram conversation state for webhook runtimes

BEGIN;

CREATE TABLE IF NOT EXISTS fsm_states (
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

CREATE INDEX IF NOT EXISTS ix_fsm_states_owner_updated
    ON fsm_states (owner_telegram_user_id, updated_at DESC);

ALTER TABLE fsm_states ENABLE ROW LEVEL SECURITY;
ALTER TABLE fsm_states FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS fsm_states_owner_isolation ON fsm_states;
CREATE POLICY fsm_states_owner_isolation ON fsm_states
    USING (owner_telegram_user_id = public.current_telegram_user_id())
    WITH CHECK (owner_telegram_user_id = public.current_telegram_user_id());

COMMIT;
