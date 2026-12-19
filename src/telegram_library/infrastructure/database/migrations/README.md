# Database migrations

This directory contains the migration-ready PostgreSQL schema for the Telegram
personal digital library. `0001_initial_schema.sql` is the first schema
revision and is intentionally kept as SQL as the source-of-truth migration
contract. Task 2.2 now provides the SQLAlchemy Async database boundary; Alembic
can apply this contract when migration commands are wired into deployment.

Apply `0002_enable_owner_rls.sql` after the initial schema. It enables and
forces PostgreSQL Row-Level Security on every user-owned table. The application
sets the transaction-local owner context before repository queries run.

Apply `0003_add_pdf_content_kind.sql` after `0002` when upgrading an existing
database. It extends the `library_items.content_kind` check so PDF uploads can
be saved as `pdf`; fresh installs already include `pdf` in `0001`.

Apply `0004_add_fsm_state_storage.sql` when upgrading an existing database.
It adds owner-scoped PostgreSQL-backed aiogram conversation state, which is
required by stateless webhook deployments such as Vercel. Fresh installs get
the same table from `0001` and its RLS policy from `0002`.

Apply `0005_add_media_collections.sql` when upgrading an existing database.
It adds owner/chat-scoped Telegram `media_group_id` metadata and permits one
`collection` item to contain multiple Telegram-hosted assets and message
references. This is used for Telegram albums and forwarded media groups.

Apply `0006_dedupe_collection_assets.sql` after `0005`. It removes duplicate
Telegram file references created by older concurrent album deliveries and adds
an owner/item/file uniqueness guard so a collection cannot store the same media
twice.

The schema uses `users.telegram_user_id` as the ownership identity. Every
tenant-owned table also stores `owner_telegram_user_id`; relationships between
owned rows use composite foreign keys containing that owner ID. This prevents a
row belonging to one Telegram user from being linked to another user's item,
category, tag, or note at the database boundary.

PostgreSQL stores Telegram file IDs and metadata only. Telegram remains the
file host, so the schema has no file-content or byte-storage column.

The `item_search` table is a denormalized projection. Its source fields are
filename, caption, URL, plain text, notes, category names, and tag names. PDF or
image extracted text is deliberately absent from the MVP projection.
