import re
from pathlib import Path

MIGRATION_PATH = (
    Path(__file__).parents[1]
    / "src"
    / "telegram_library"
    / "infrastructure"
    / "database"
    / "migrations"
    / "0001_initial_schema.sql"
)
RLS_MIGRATION_PATH = MIGRATION_PATH.with_name("0002_enable_owner_rls.sql")
PDF_MIGRATION_PATH = MIGRATION_PATH.with_name("0003_add_pdf_content_kind.sql")
COLLECTION_MIGRATION_PATH = MIGRATION_PATH.with_name("0005_add_media_collections.sql")
ASSET_DEDUPE_MIGRATION_PATH = MIGRATION_PATH.with_name("0006_dedupe_collection_assets.sql")


EXPECTED_TABLES = {
    "users",
    "fsm_states",
    "library_items",
    "telegram_assets",
    "telegram_message_refs",
    "ingestion_events",
    "categories",
    "item_categories",
    "tags",
    "item_tags",
    "item_notes",
    "favorites",
    "item_search",
}


def _migration_sql() -> str:
    return MIGRATION_PATH.read_text(encoding="utf-8")


def _rls_migration_sql() -> str:
    return RLS_MIGRATION_PATH.read_text(encoding="utf-8")


def _pdf_migration_sql() -> str:
    return PDF_MIGRATION_PATH.read_text(encoding="utf-8")


def _collection_migration_sql() -> str:
    return COLLECTION_MIGRATION_PATH.read_text(encoding="utf-8")


def _asset_dedupe_migration_sql() -> str:
    return ASSET_DEDUPE_MIGRATION_PATH.read_text(encoding="utf-8")


def _table_body(sql: str, table_name: str) -> str:
    match = re.search(
        rf"CREATE TABLE {table_name} \((.*?)(?:\n\);)",
        sql,
        flags=re.DOTALL,
    )
    assert match, f"missing CREATE TABLE for {table_name}"
    return match.group(1)


def test_initial_migration_declares_the_approved_tables() -> None:
    sql = _migration_sql()

    declared_tables = set(re.findall(r"CREATE TABLE (\w+) \(", sql))

    assert declared_tables == EXPECTED_TABLES


def test_every_tenant_owned_table_has_an_owner_key() -> None:
    sql = _migration_sql()

    for table_name in EXPECTED_TABLES - {"users"}:
        assert "owner_telegram_user_id BIGINT NOT NULL" in _table_body(sql, table_name)

    assert "telegram_user_id BIGINT PRIMARY KEY" in _table_body(sql, "users")


def test_owned_relationships_use_composite_foreign_keys() -> None:
    sql = _migration_sql()

    required_relationships = {
        "telegram_assets": "REFERENCES library_items (owner_telegram_user_id, id)",
        "telegram_message_refs": "REFERENCES library_items (owner_telegram_user_id, id)",
        "ingestion_events": "REFERENCES library_items (owner_telegram_user_id, id)",
        "categories": "REFERENCES categories (owner_telegram_user_id, id)",
        "item_categories": "REFERENCES categories (owner_telegram_user_id, id)",
        "item_tags": "REFERENCES tags (owner_telegram_user_id, id)",
        "item_notes": "REFERENCES library_items (owner_telegram_user_id, id)",
        "favorites": "REFERENCES library_items (owner_telegram_user_id, id)",
        "item_search": "REFERENCES library_items (owner_telegram_user_id, id)",
    }

    for table_name, relationship in required_relationships.items():
        assert relationship in _table_body(sql, table_name)


def test_schema_supports_nested_categories_and_many_to_many_links() -> None:
    sql = _migration_sql()

    categories = _table_body(sql, "categories")
    assert "parent_category_id UUID" in categories
    assert "FOREIGN KEY (owner_telegram_user_id, parent_category_id)" in categories
    assert "ON DELETE RESTRICT" in categories

    assert "PRIMARY KEY (owner_telegram_user_id, item_id, category_id)" in _table_body(
        sql, "item_categories"
    )
    assert "PRIMARY KEY (owner_telegram_user_id, item_id, tag_id)" in _table_body(sql, "item_tags")


def test_schema_stores_telegram_metadata_but_no_file_bytes() -> None:
    sql = _migration_sql()
    assets = _table_body(sql, "telegram_assets")

    for column in (
        "telegram_file_id TEXT NOT NULL",
        "telegram_file_unique_id TEXT",
        "file_name TEXT",
        "mime_type TEXT",
        "file_size_bytes BIGINT",
    ):
        assert column in assets

    assert "bytea" not in assets.lower()
    assert "file_content" not in assets.lower()


def test_schema_persists_owner_scoped_fsm_state_for_webhooks() -> None:
    sql = _migration_sql()
    fsm = _table_body(sql, "fsm_states")

    assert "owner_telegram_user_id BIGINT NOT NULL" in fsm
    assert "data JSONB NOT NULL" in fsm
    assert "PRIMARY KEY" in fsm
    assert "FOREIGN KEY (owner_telegram_user_id)" in fsm


def test_search_projection_matches_the_approved_mvp_scope() -> None:
    search = _table_body(_migration_sql(), "item_search")

    for field in (
        "filename TEXT",
        "caption TEXT",
        "url TEXT",
        "plain_text TEXT",
        "notes TEXT",
        "category_names TEXT",
        "tag_names TEXT",
        "search_vector TSVECTOR GENERATED ALWAYS",
    ):
        assert field in search

    assert "pdf" not in search.lower()
    assert "ocr" not in search.lower()


def test_schema_allows_pdf_content_kind_for_existing_and_fresh_databases() -> None:
    initial_sql = _migration_sql()
    upgrade_sql = _pdf_migration_sql()

    assert "'pdf'" in _table_body(initial_sql, "library_items")
    assert "DROP CONSTRAINT IF EXISTS library_items_content_kind_check" in upgrade_sql
    assert "content_kind IN ('pdf', 'document'" in upgrade_sql


def test_schema_supports_one_owner_scoped_media_collection() -> None:
    initial_sql = _migration_sql()
    upgrade_sql = _collection_migration_sql()

    assert "'collection'" in _table_body(initial_sql, "library_items")
    assert "ADD COLUMN IF NOT EXISTS telegram_media_group_id TEXT" in upgrade_sql
    assert "telegram_media_group_chat_id BIGINT" in upgrade_sql
    assert "uq_library_items_owner_media_group" in upgrade_sql
    assert "'collection'" in upgrade_sql


def test_collection_asset_migration_removes_and_blocks_duplicates() -> None:
    sql = _asset_dedupe_migration_sql()

    assert "ROW_NUMBER() OVER" in sql
    assert "DELETE FROM telegram_assets" in sql
    assert "uq_telegram_assets_owner_item_file" in sql
    assert "ON CONFLICT" not in sql


def test_rls_migration_forces_owner_policies_on_every_tenant_table() -> None:
    sql = _rls_migration_sql()

    assert "current_setting('app.current_telegram_user_id', true)" in sql
    assert "CREATE OR REPLACE FUNCTION public.current_telegram_user_id" in sql

    for table_name in EXPECTED_TABLES:
        assert f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY" in sql
        assert f"ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY" in sql
        assert f"CREATE POLICY {table_name}_owner_isolation ON {table_name}" in sql

    assert "WITH CHECK (owner_telegram_user_id = public.current_telegram_user_id())" in sql
    assert "WITH CHECK (telegram_user_id = public.current_telegram_user_id())" in sql
