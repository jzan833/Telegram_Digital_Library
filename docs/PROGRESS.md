# Project Progress

## Current Status

**Phase 9 - Task 9.1 Complete; Vercel webhook deployment ready**

The approved PRD, architecture, database model, and user-flow design have been reviewed. The Phase 0 product and architecture decisions are now recorded.

The project foundation, migration-ready PostgreSQL schema, async database
connection boundary, owner-scoped repositories, database isolation protection,
and Telegram runtime shell are complete. Onboarding and help are now connected
to the owner-scoped database boundary. Telegram content ingestion now saves
owner-scoped metadata and Telegram references transactionally while leaving
actual file bytes on Telegram.
Saved media, text, and URLs can now be retrieved through owner-scoped Telegram
resend flows, with successful retrievals updating the recent-access timestamp.
Ingestion retries now use an atomic update claim, safe failure events, and
retry recovery without duplicating item bundles.
Categories now support owner-scoped nested browsing, creation, renaming,
assignment, and safe deletion with Inbox reassignment.
Tags now support owner-scoped creation, listing, renaming, removal, item
assignment, and unassignment. Tag changes also refresh the approved search
projection in the same transaction.
Notes now support owner-scoped add, list, edit, and delete operations. Note
changes refresh the approved search projection in the same transaction.
The normal note flow now uses inline buttons on saved and retrieved items, so
users do not need to copy item or note UUIDs. Note lists provide numbered edit
and delete buttons while UUIDs remain internal callback data.
Recent items now use successful retrieval timestamps for owner-scoped,
paginated `/recent` views. Failed or missing retrievals do not update the
recent ordering.
Search now supports owner-scoped, paginated metadata search across the approved
MVP projection. Search uses a simple Burmese prompt and item buttons, without
requiring users to type item IDs.
Search projection maintenance now refreshes affected items inside the same
owner-bound transaction for category, tag, and note changes. Database cascades
and owner-scoped joins prevent deleted or inaccessible items from appearing.
The tag UX now uses a Burmese inline-button menu, guided add/rename prompts,
and a direct "Tag ထည့်ရန်" button on newly saved items so users do not need to
copy UUIDs for the normal flow.
Task 8.1 now standardizes pagination labels, adds inline cancel/back navigation
to guided flows, hides favorite UUIDs from user-facing lists, and maps stale
callbacks to a safe Burmese message.
Task 8.2 now adds a reusable live-PostgreSQL test helper, a complete synthetic
MVP workflow/isolation test, unsupported-content coverage, and README test
instructions. Local quality checks pass; live PostgreSQL execution remains
blocked by the current environment's outbound database connection restriction.
The UX refinement now uses Burmese subject-folder labels, automatic content-type
views, folder-first search results, readable items inside folders, and consistent
emoji-based Home/Back/action buttons. Telegram does not support custom button
background colors, so emoji and layout provide the visual grouping instead.
The Windows pytest temporary-directory cleanup issue is also fixed by restoring
the original working directory before the `.env` configuration test finishes.

The latest UI pass restores short Burmese labels: `📁 စာကြည့်တိုက်`,
`🔎 ရှာရန်`, and `❓ သုံးနည်း`. Type folders are now inside the library root,
matching a private Telegram channel folder flow.

## Library UX, Search, and Fast Button Response

**Status: Implemented and locally verified; deploy and Telegram smoke test are next.**

This pass addresses the final simplified-library flow:

- The Library root now shows one `📁 စာကြည့်တိုက်` title, a clear `📍 Root`
  path, the default `📂 အမျိုးအစား` and `📥 Inbox` labels, and the current
  user-folder count.
- The Help and start guidance explain that content sent without selecting a
  folder is saved automatically to `📥 Inbox (Default)`.
- Inbox has no folder-create, rename, or delete controls. Incoming files still
  save automatically to Inbox; user-created subject folders stay at the root.
- Search now uses partial matching across item text, filename, URL, content
  type, folder names, notes, and tags. One-character fragments and literal
  `%`, `_`, or `\` query characters are handled safely.
- The saved-item Tag button opens the tag prompt immediately; item ownership is
  validated again when the tag is assigned.
- Bare domains such as `www.redhope.site` are recognized as URL items when
  sent by themselves.
- Inline callbacks acknowledge Telegram before database work, and stale
  callback `TelegramBadRequest` failures are logged safely and returned as
  HTTP 200 for callback updates so Telegram does not retry them.

**Verification:**

- Full local suite: **153 passed, 12 skipped**.
- Focused changed-area tests: **passed**.
- Ruff check: **passed**.
- Ruff format check: **passed**.
- Mypy: **passed**.
- Compileall and dependency check: **passed**.
- `git diff --check`: **passed**.

The remaining manual check is to deploy, open a fresh Library screen, press
one current folder/type button, add a tag from a saved item, send
`www.redhope.site`, and search with a single-character fragment. Exact end-to-
end `0.2` second delivery cannot be guaranteed because Telegram network time,
Vercel cold starts, and Neon latency are external; the callback spinner is
stopped before those slower operations begin.

## Grouped content and direct folder creation

**Status: Implemented in code; migration and Telegram album smoke test remain.**

- Telegram albums/media groups are stored as one owner/chat-scoped `📦`
  collection item. The collection keeps multiple Telegram assets and message
  references under one item, so folder/search results do not repeat one row per
  photo or video.
- Collection retrieval resends every stored asset and any grouped text/link
  metadata. Folder and search item buttons use the `📦` icon so the item type is
  visible before opening it.
- Saved-item actions now include `📂 Folder အသစ်ထဲ သိမ်း`; entering a new folder
  name creates the root folder and moves that item into it immediately.
- Category/type queries aggregate asset filenames so a collection does not
  produce duplicate folder rows.
- Added migration `0005_add_media_collections.sql` for the media-group columns,
  collection content kind, and the owner/chat/group uniqueness index.

**Verification:**

- Collection ingestion, retrieval, direct-folder action, and migration tests:
  **41 passed** in the focused run.
- Telegram API behavior note: only messages delivered with a shared
  `media_group_id` can be safely grouped automatically. Arbitrary text/link
  forwards without that identifier remain separate to avoid accidental merges.

Before production use, apply migration `0005` in Neon, deploy, then send one
Telegram photo/video album and verify that Library shows one `📦` row and that
opening it resends all album members.

**Deployment verification (2026-12-19):** Neon migration `0005` was applied,
commit `2eed796` was pushed to `main`, and Vercel Production deployment
`dpl_7y5z3A12PaWLA9AeGjjxeaN3Uhg7` reached **Ready**. The production alias
`https://telegram-digital-library.vercel.app/api/health` returned **200 OK**.
Telegram album smoke testing is the remaining user-side check.

## Approved Phase 0 Decisions

- Forwarded content from private chats, groups, and channels is accepted when Telegram delivers it to the bot.
- Content is saved automatically to `Inbox`.
- Category nesting has no product-defined depth limit.
- When a category is deleted, its assigned items and child subcategories move under `Inbox`.
- The default category name is `Inbox`.
- MVP search uses filename, caption, URL, plain text, notes, categories, and tags.
- Search ranks relevance first and uses newest items as the tie-breaker.
- Recent items are based on last access/retrieval time.
- Resends preserve the original filename and caption where Telegram allows it.
- Duplicate files/messages are saved; repeated delivery of the same Telegram update remains idempotent.
- The database stack is SQLAlchemy Async with asyncpg and Alembic, based on the approved easiest-method instruction.
- If free hosting cannot support the workload, MVP scope is reduced before paid hosting is considered.

## Phase 0 Acceptance-Criteria Verification

| Criterion | Status | Result |
|---|---|---|
| Direct private chat versus group/channel support approved | **Confirmed** | Accept forwarded content from private chats, groups, and channels when Telegram delivers it to the bot. |
| Automatic save versus confirmation approved | **Confirmed** | Save automatically to `Inbox`. |
| Maximum category depth approved | **Confirmed** | No product-defined nesting limit. |
| Category deletion behavior approved | **Confirmed** | Move assigned items and child subcategories under `Inbox`. |
| Final Inbox label approved | **Confirmed** | The default category is named `Inbox`. |
| Search fields and ranking approved | **Confirmed** | Approved fields are searched; relevance ranks first and newest breaks ties. |
| Recent-item definition approved | **Confirmed** | Recent means last accessed or retrieved. |
| Resend filename/caption behavior approved | **Confirmed** | Preserve original filename and caption where Telegram allows it. |
| Duplicate-file policy approved | **Confirmed** | Intentionally duplicated files/messages are saved; Telegram update retries are idempotent. |
| Database access and migration tools selected | **Confirmed** | SQLAlchemy Async, asyncpg, and Alembic. |
| Free-hosting capacity assumptions documented | **Confirmed** | Reduce MVP scope before considering paid hosting. |

## Work Completed

- Reviewed `AGENTS.md`.
- Reviewed `docs/PRD.md`.
- Reviewed `docs/Architecture.md`.
- Reviewed `docs/IMPLEMENTATION_PLAN.md`.
- Verified that the implementation plan placed Phase 0 before database and application work.
- Recorded all Phase 0 option values from the user's approval.
- Updated the PRD and architecture to match the approved decisions.
- Created this progress record.
- Added the migration-ready PostgreSQL schema for the approved logical model.
- Added schema design notes and structural migration tests for Task 2.1.
- Added the SQLAlchemy Async connection, transaction, policy, and repository boundary for Task 2.2.
- Added database access documentation and owner-scoped boundary tests.
- Added PostgreSQL Row-Level Security policies and bound-owner session context for Task 2.3.
- Added owner-isolation unit and opt-in live integration tests.
- Documented live Neon-to-DBeaver PostgreSQL connection steps.
- Added the owner-scoped category service, Telegram category commands, inline
  browsing/deletion keyboards, and category isolation tests for Task 5.1.
- Simplified the category UX so normal users browse and manage categories with
  inline buttons and one-message name prompts instead of copying UUIDs.
- Added one-tap item-to-category assignment immediately after save and after
  resend; users can choose category names and open nested categories without
  copying UUIDs.
- Verified the category owner-isolation flow against the configured Neon
  PostgreSQL database: the live integration test passed.
- Added local `.env` loading for development so the bot can start without
  manually copying `DATABASE_URL` and `TELEGRAM_BOT_TOKEN` into PowerShell.
- Added the owner-scoped tag service, tag repository operations, Telegram tag
  commands, search-projection refresh, and tag isolation unit tests for Task 5.2.
- Simplified tag UX with `/tags`, a main-menu Tags button, inline tag actions,
  guided FSM prompts, and save-result tag assignment buttons.
- Added the owner-scoped note service, item-scoped note CRUD commands, Burmese
  note input flow, search-projection refresh, and note isolation tests for Task 6.1.
- Simplified the normal note UX with inline add/list buttons on item actions
  and numbered edit/delete buttons on note lists. UUID-based commands remain
  available as an advanced fallback.
- Added the owner-scoped favorite service, `/favorite`, `/unfavorite`, and
  paginated `/favorites` Telegram flows, inline favorite controls, and favorite
  isolation and duplicate-prevention tests for Task 6.2.
- Added the owner-scoped recent-item repository query, recent service, Telegram
  `/recent` and main-menu routes, pagination callbacks, and recent-item tests for
  Task 6.3.
- Added the owner-scoped search service, Burmese `/search` and main-menu search
  flow, result pagination callbacks, metadata search tests, and live search
  isolation coverage for Task 7.1.
- Added the transactional `SearchProjectionService`, category projection
  refreshes, category item-ID lookup, rollback coverage, and end-to-end search
  projection tests for Task 7.2.

## Phase 0 Exit Result

Phase 0 is **Complete**. The approved option values are recorded consistently in:

- `docs/PRD.md`
- `docs/Architecture.md`
- `docs/IMPLEMENTATION_PLAN.md`
- `docs/PROGRESS.md`

Phase 1 foundation work and Phase 2 Tasks 2.1, 2.2, and 2.3 are complete in
code. Phase 3 Tasks 3.1 and 3.2 and Phase 4 Tasks 4.1, 4.2, and 4.3 are
complete. Phase 5 Tasks 5.1 and 5.2 and Phase 6 Tasks 6.1, 6.2, and 6.3 are
complete in code. Phase 7 Tasks 7.1 and 7.2 and Phase 8 Task 8.1 are complete;
Phase 8 Task 8.2 is implemented, with live PostgreSQL verification pending.

## Phase 1 Progress

### Task 1.1: Create the Python Project Skeleton

**Status:** Complete

**Implemented files:**

- `pyproject.toml`
- `.env.example`
- `src/telegram_library/__init__.py`
- `src/telegram_library/__main__.py`
- `src/telegram_library/config.py`
- `tests/.gitkeep`

**Acceptance criteria verification:**

- **Package import:** passed. `telegram_library` imports from the installed `src` layout and reports version `0.1.0`.
- **Configuration documentation:** passed. Required and optional environment variable names are documented in `.env.example` with no real values.
- **Local command targets:** passed. Both `python -m telegram_library` and the `telegram-library` entry point run the placeholder skeleton command.
- **Secret hygiene:** passed. No bot token, database URL, or personal data was added to the project files.
- **Quality verification:** passed. Source compilation, Ruff, mypy, and `pip check` all pass.

The entry point intentionally reports that bot runtime is not implemented yet. No Telegram handlers, database connection, migrations, or product behavior were added.

### Task 1.2: Establish Quality Tooling

**Status:** Complete

**Implemented files:**

- `pyproject.toml` updated with pytest `src` path and async test configuration.
- `tests/test_project_skeleton.py` added as the minimal async test baseline.

**Acceptance criteria verification:**

- **Pytest:** passed. One test collected and passed.
- **pytest-asyncio:** passed. The async test ran with `asyncio_mode = "auto"`.
- **Ruff lint:** passed with `ruff check .`.
- **Ruff formatting:** passed with `ruff format --check .`.
- **Mypy:** passed with `mypy src`.
- **Dependency consistency:** passed with `pip check`.

Task 1.2 is complete. No bot handlers, database connections, migrations, or product behavior were added.

## Phase 2 Progress

### Task 2.1: Finalize the PostgreSQL Schema

**Status:** Complete

**Implemented files:**

- `src/telegram_library/infrastructure/database/migrations/0001_initial_schema.sql`
- `src/telegram_library/infrastructure/database/migrations/README.md`
- `docs/DATABASE_SCHEMA.md`
- `tests/test_schema_migration.py`

**Acceptance criteria verification:**

| Criterion | Status | Evidence |
|---|---|---|
| Every user-owned table contains an owner Telegram user ID | **Passed** | All tenant tables declare `owner_telegram_user_id`; `users` uses its canonical `telegram_user_id` identity key. |
| Foreign keys prevent cross-user relationships | **Passed** | Owned child relationships use composite foreign keys containing the owner ID. |
| Category parent relationships support nested categories | **Passed** | `categories` has a self-referencing owner-scoped parent key with no depth constraint. |
| Many-to-many item/category and item/tag relationships are supported | **Passed** | `item_categories` and `item_tags` use owner-scoped composite primary keys and foreign keys. |
| File IDs and metadata are stored without file bytes | **Passed** | `telegram_assets` stores Telegram IDs and metadata; no `bytea` or file-content column exists. |
| Search projection fields match the approved MVP scope | **Passed** | `item_search` stores filename, caption, URL, plain text, notes, category names, and tag names, with a PostgreSQL full-text vector. |

**Verification performed:**

- `python -m pytest` — passed, including the migration acceptance tests.
- `ruff check .` — passed.
- `ruff format --check .` — passed.
- `mypy src` — passed.
- PostgreSQL execution was not run locally because `psql` is not installed; the
  structural migration tests passed and validate the schema acceptance criteria.

The migration remains the schema contract consumed by the Task 2.2 database
boundary. Task 2.3 remains responsible for live/integration isolation coverage
and database-level defense-in-depth policies.

### Task 2.2: Implement Database Connection and Repositories

**Status:** Complete

**Implemented files:**

- `pyproject.toml`
- `requirements.txt`
- `.env.example`
- `src/telegram_library/config.py`
- `src/telegram_library/application/policies.py`
- `src/telegram_library/infrastructure/database/connection.py`
- `src/telegram_library/infrastructure/database/tables.py`
- `src/telegram_library/infrastructure/database/unit_of_work.py`
- `src/telegram_library/infrastructure/database/repositories/`
- `docs/DATABASE_ACCESS.md`
- `tests/test_database_boundary.py`

**Acceptance criteria verification:**

| Criterion | Status | Evidence |
|---|---|---|
| Connections are configured from environment variables | **Passed** | `load_settings()` reads `DATABASE_URL` and pool settings; `Database.from_settings()` creates an asyncpg engine with `pool_pre_ping`. |
| Repository methods require an owner Telegram user ID for owned data | **Passed** | Owned repository methods validate the owner and include it in read predicates, updates, deletes, and composite inserts. |
| Transactions are used for multi-table save and organization operations | **Passed** | `Database.transaction()` provides an all-or-nothing `DatabaseUnitOfWork`; mutating repositories and `IngestionRepository.save_item()` require that explicit transaction. |
| Database errors are converted into safe application errors | **Passed** | SQLAlchemy/driver failures map to conflict, unavailable, or generic operation errors without exposing SQL, credentials, or personal content. |
| Migration and database-access tools are documented | **Passed** | SQLAlchemy Async, asyncpg, and Alembic are declared dependencies and documented in `docs/DATABASE_ACCESS.md`. |

**Verification performed:**

- `python -m pytest` — 17 passed.
- `ruff check .` — passed.
- `ruff format --check .` — passed.
- `mypy src` — passed.
- `pip check` — passed.
- Live Neon Python connection smoke test: **Passed** after normalizing Neon URL parameters for `asyncpg`.
- Local `psql` is not installed; migration execution is supported through the Neon SQL Editor.
- DBeaver connection procedure is documented; final DBeaver **Test Connection** verification remains pending.

Task 2.3 adds the live/integration isolation coverage and database-level
defense-in-depth policy described below.

### Task 2.3: Add Database Isolation Protection

**Status:** Complete in code; live RLS migration execution and opt-in integration
verification remain deployment steps.

**Implemented files:**

- `src/telegram_library/infrastructure/database/migrations/0002_enable_owner_rls.sql`
- `src/telegram_library/infrastructure/database/connection.py`
- `src/telegram_library/application/policies.py`
- `src/telegram_library/infrastructure/database/repositories/base.py`
- `tests/unit/test_owner_isolation_policy.py`
- `tests/integration/test_user_isolation.py`

**Acceptance criteria verification:**

| Criterion | Status | Evidence |
|---|---|---|
| User A cannot access User B records | **Passed at boundary level** | Every repository query remains owner-scoped, bound sessions reject owner mismatches, and migration `0002` forces RLS on every tenant table. |
| Item IDs and callback values cannot bypass owner filtering | **Passed** | `OwnershipViolationError` rejects an owner different from the session context before SQL execution; direct-ID isolation tests cover this path. |
| Isolation covers direct IDs, search, categories, tags, notes, and favorites | **Passed at unit/static level** | Repository boundary tests and the opt-in integration test cover each required data path. |
| Logs do not expose secrets or full personal content | **Passed** | Isolation and database error policies expose only safe fixed messages; no new logging of query content or credentials was added. |

**Verification performed:**

- `python -m pytest` — **21 passed, 1 skipped**; the live integration test is skipped unless `RUN_DATABASE_INTEGRATION=1` is set.
- `ruff check .` — passed.
- `ruff format --check .` — passed.
- `mypy src` — passed.
- `pip check` — passed.
- Apply `0002_enable_owner_rls.sql` in the Neon SQL Editor after `0001_initial_schema.sql`, then run `RUN_DATABASE_INTEGRATION=1 pytest tests/integration/test_user_isolation.py` for live verification.

Task 2.3 protects the future resend flow at its item-loading boundary; the
Telegram resend service itself belongs to Task 4.2.

## Phase 3 Progress

### Task 3.1: Configure aiogram and Update Routing

**Status:** Complete

**Implemented files:**

- `src/telegram_library/application/services/shell.py`
- `src/telegram_library/bot/router.py`
- `src/telegram_library/bot/states.py`
- `src/telegram_library/bot/middleware.py`
- `src/telegram_library/bot/handlers/commands.py`
- `src/telegram_library/bot/handlers/content.py`
- `src/telegram_library/bot/handlers/callbacks.py`
- `src/telegram_library/infrastructure/telegram/adapter.py`
- `src/telegram_library/localization/my/messages.py`
- `src/telegram_library/__main__.py` updated for polling startup
- `tests/test_bot_shell.py`

**Acceptance criteria verification:**

- **Bot starts from configured settings:** passed by building `Bot` and `Dispatcher` with placeholder environment values; real polling was not started because no real Telegram token was configured.
- **Routing:** passed. Dispatcher registers `message` and `callback_query` update routes.
- **Service boundary:** passed. Handlers call `BotApplicationService`; they do not access repositories directly.
- **FSM cancellation:** passed by implementing `/cancel` with `FSMContext.clear()`.
- **Burmese UI separation:** passed. Shell messages are stored under `localization/my/messages.py`, separate from handlers and services.
- **Test suite:** passed at the time of Task 3.1 implementation; the current full suite is recorded under Task 3.2.
- **Targeted quality checks:** passed. Ruff lint, Ruff formatting, mypy for Task 3.1 modules, and `pip check` passed.

**Verification:** Full-project pytest, Ruff, formatting, mypy, and pip-check
verification pass after the Task 2.2 database boundary was added.

The shell still uses placeholder responses for content, callback, and
unimplemented commands. Onboarding is implemented; saving and remaining
product behavior remain future tasks.

### Task 3.2: Implement Onboarding and Help

**Status:** Complete

**Implemented files:**

- `src/telegram_library/application/services/onboarding.py`
- `src/telegram_library/bot/handlers/start.py`
- `src/telegram_library/bot/handlers/commands.py` updated to keep `/cancel` separate
- `src/telegram_library/bot/keyboards/main_menu.py`
- `src/telegram_library/localization/my/messages.py`
- `src/telegram_library/bot/router.py` updated with the onboarding service
- `src/telegram_library/__main__.py` updated to connect the database boundary
- `tests/unit/test_onboarding.py`

**Acceptance criteria verification:**

| Criterion | Status | Evidence |
|---|---|---|
| `/start` creates once and reopens without duplication | **Passed** | `OnboardingService` uses the existing owner-scoped `UserRepository.upsert()` inside a transaction; the unit test starts the same user twice and verifies one identity record. |
| Burmese guidance and approved main menu | **Passed** | `/start` sends Burmese guidance with a ReplyKeyboard menu for search, recent items, categories, favorites, and help. |
| No user can initialize or load another user's library | **Passed** | The handler derives identity from `Message.from_user`; the service validates the positive Telegram ID and opens `Database.transaction()` bound to that same owner. Tests verify separate identities and invalid-owner rejection before database access. |
| `/help` describes approved MVP functions | **Passed** | Burmese help text covers automatic Inbox saving, supported content, search, categories/subcategories, favorites, recent items, notes/tags, and `/cancel`. |

**Verification performed:**

- `python -m pytest` — **25 passed, 1 skipped**.
- Targeted Ruff lint — passed.
- Targeted Ruff format check — passed.
- Targeted mypy — passed.
- Main-menu smoke check — passed; all approved entry-point buttons and help commands are present.

The actual Telegram polling path now constructs `Database.from_settings()` and
injects `OnboardingService`. A real bot-token/database smoke test was not run
because no production credentials are stored in the repository.

## Phase 4 Progress

### Task 4.1: Implement Telegram Content Ingestion

**Status:** Complete in code; live PostgreSQL verification remains opt-in.

**Implemented files:**

- `src/telegram_library/domain/entities.py`
- `src/telegram_library/domain/enums.py`
- `src/telegram_library/domain/errors.py`
- `src/telegram_library/application/services/ingestion.py`
- `src/telegram_library/infrastructure/telegram/adapter.py`
- `src/telegram_library/infrastructure/database/repositories/categories.py`
- `src/telegram_library/infrastructure/database/repositories/ingestion.py`
- `src/telegram_library/application/services/shell.py`
- `src/telegram_library/bot/handlers/content.py`
- `src/telegram_library/__main__.py`
- `src/telegram_library/localization/my/messages.py`
- `tests/unit/test_ingestion.py`
- `tests/integration/test_content_save.py`

**Acceptance criteria verification:**

| Criterion | Status | Evidence |
|---|---|---|
| Documents, files, photos, videos, audio, voice messages, PDFs, URLs, and plain text are handled | **Passed** | `TelegramAdapter` maps supported aiogram message fields to the approved database content kinds; PDFs use Telegram's document/file metadata path. |
| Telegram IDs, filenames, MIME types, sizes, captions, URLs, and message references are stored where available | **Passed** | `TelegramAsset`, `TelegramMessageReference`, `AssetPayload`, and `MessagePayload` preserve available metadata; the ingestion integration test verifies the saved rows. |
| Actual file bytes are not stored outside Telegram | **Passed** | The adapter reads only Telegram `file_id`/metadata and never calls a download API; the existing schema has no file-byte column. |
| Items without a selected category are assigned to Inbox | **Passed** | `CategoryRepository.get_or_create_inbox()` creates or loads an owner-scoped root Inbox and `IngestionRepository.save_item()` assigns it in the same transaction. |
| Protected or unsupported content produces a Burmese failure message | **Passed** | Protected-content and unsupported-message classification returns safe Burmese messages and creates no item; the unit tests cover both paths. |

**Additional reliability and isolation behavior:**

- Telegram `Update.update_id` is passed from the handler to the ingestion service; Task 4.3 now atomically claims owner-scoped `ingestion_events` rows so repeated delivery is idempotent even when retries overlap.
- The handler routes all message types through the service so unsupported content receives a clear response while handlers remain free of SQL and business rules.
- User identity is derived from `Message.from_user` and every write uses the existing owner-bound database transaction.
- No content bytes, tokens, database URLs, or message bodies are logged.

**Verification performed:**

- `.venv\Scripts\python.exe -m pytest` — **29 passed, 2 skipped**; live PostgreSQL tests are skipped unless `RUN_DATABASE_INTEGRATION=1` and `DATABASE_URL` are configured.
- `.venv\Scripts\ruff.exe check .` — passed.
- `.venv\Scripts\ruff.exe format --check .` — passed.
- `.venv\Scripts\mypy.exe src` — passed.
- `.venv\Scripts\python.exe -m compileall -q src` — passed.

To run the live content-save test after applying the migrations, use:

```powershell
$env:RUN_DATABASE_INTEGRATION = "1"
\.venv\Scripts\python.exe -m pytest tests/integration/test_content_save.py tests/integration/test_user_isolation.py
```

The test creates a temporary owner and removes its records in the cleanup
transaction. It does not require a Telegram bot token or download a file.

### Task 4.2: Implement Resend and Item Details

**Status:** Complete in code; live PostgreSQL verification remains opt-in.

**Implemented files:**

- `src/telegram_library/application/services/retrieval.py`
- `src/telegram_library/infrastructure/telegram/adapter.py` updated with safe resend methods
- `src/telegram_library/bot/handlers/items.py`
- `src/telegram_library/application/services/shell.py`
- `src/telegram_library/bot/router.py`
- `src/telegram_library/__main__.py`
- `src/telegram_library/domain/errors.py`
- `src/telegram_library/localization/my/messages.py`
- `tests/unit/test_retrieval.py`
- `tests/integration/test_resend.py`

**Acceptance criteria verification:**

| Criterion | Status | Evidence |
|---|---|---|
| A user can retrieve media using the stored Telegram file ID | **Passed** | `TelegramAdapter.send_asset()` selects the correct Telegram send method and uses the stored `telegram_file_id`; no file download is needed. |
| Plain text and URLs are returned in Telegram | **Passed** | `RetrievalService` sends saved `plain_text` and URL content through `send_message`; unit tests cover both. |
| Retrieval updates the approved recent-item timestamp | **Passed** | `last_accessed_at` is updated only after Telegram delivery succeeds through `touch_last_accessed()`. |
| Filename/caption behavior follows the approved decision | **Passed** | The original Telegram file ID is reused, which preserves Telegram's stored filename where supported, and the saved caption is passed to media send methods. |
| Telegram resend failures produce a safe Burmese error | **Passed** | Telegram adapter errors are converted to `TelegramDeliveryError`; handlers expose only the localized safe failure message. |
| Cross-user retrieval is impossible | **Passed** | Item, asset, and message-reference loads require the authenticated owner ID; unit and live integration tests cover a second user trying a known UUID. |

**Verification performed:**

- `.venv\Scripts\python.exe -m pytest` — **39 passed, 6 skipped**; live PostgreSQL tests are skipped unless `RUN_DATABASE_INTEGRATION=1` and `DATABASE_URL` are configured.
- `.venv\Scripts\ruff.exe check .` — passed.
- `.venv\Scripts\ruff.exe format --check .` — passed.
- `.venv\Scripts\mypy.exe src` — passed.
- `.venv\Scripts\python.exe -m pip check` — passed.
- `.venv\Scripts\python.exe -m compileall -q src` — passed.

Users can retrieve an item with `/item <item_uuid>`. Future search/category
keyboards can use callback data `item:<item_uuid>` or `retrieve:<item_uuid>`.

To run the live resend and ownership test after applying the migrations, use:

```powershell
$env:RUN_DATABASE_INTEGRATION = "1"
\.venv\Scripts\python.exe -m pytest tests/integration/test_resend.py tests/integration/test_user_isolation.py
```

### Task 4.3: Add Ingestion Retry and Idempotency Handling

**Status:** Complete in code; live PostgreSQL verification remains opt-in.

**Implemented files:**

- `src/telegram_library/infrastructure/database/repositories/ingestion.py`
- `src/telegram_library/application/services/ingestion.py`
- `tests/unit/test_ingestion.py`
- `tests/integration/test_ingestion_retries.py`
- `src/telegram_library/infrastructure/database/repositories/tags.py` typing-only fix needed to restore the repository mypy gate
- `src/telegram_library/__main__.py`, `src/telegram_library/bot/router.py`, and `src/telegram_library/application/services/shell.py` quality-only cleanup required by repository-wide checks

**Implementation behavior:**

- A transaction atomically claims `(owner_telegram_user_id, telegram_update_id)` using PostgreSQL conflict handling.
- A previously succeeded update returns the existing item as a duplicate and does not create assets, categories, or search rows again.
- A failed event can be claimed again and retried; its error status is cleared before processing.
- Failed classification/database operations are recorded with fixed safe error categories such as `protected`, `unsupported`, `invalid_content`, and `database`.
- Intentionally repeated files/messages with a new Telegram update ID remain separate library items, matching the approved duplicate policy.
- All event reads, updates, and claims remain owner-scoped and inside the existing transaction boundary.

**Acceptance criteria verification:**

| Criterion | Status | Evidence |
|---|---|---|
| Repeated delivery of the same Telegram update does not create duplicate items | **Passed** | `IngestionRepository.claim()` uses owner-scoped PostgreSQL conflict handling; the integration test retries one update and verifies one item/event bundle. |
| Approved duplicate-file policy is enforced | **Passed** | The integration test sends the same content with a new update/message identity and verifies two items, two assets, two message references, two search rows, and one Inbox category. |
| Failed ingestion is recorded with a safe error category | **Passed** | `IngestionService._record_failure()` writes fixed error codes without Telegram content or driver details; unit and integration tests verify `failed/protected`. |
| Retry behavior does not duplicate assets, categories, or search projections | **Passed** | The claim occurs before the item bundle transaction; the integration test verifies exact counts after a retry and a deliberate duplicate. |

**Verification performed:**

- `.venv\Scripts\python.exe -m pytest` — **57 passed, 8 skipped**.
- `.venv\Scripts\ruff.exe check .` — passed.
- `.venv\Scripts\ruff.exe format --check .` — passed.
- `.venv\Scripts\mypy.exe src` — passed.
- `.venv\Scripts\python.exe -m compileall -q src` — passed.
- Live retry tests are skipped unless `RUN_DATABASE_INTEGRATION=1` and `DATABASE_URL` are configured.

To run the live retry and related PostgreSQL tests after applying migrations:

```powershell
$env:RUN_DATABASE_INTEGRATION = "1"
\.venv\Scripts\python.exe -m pytest tests/integration/test_ingestion_retries.py tests/integration/test_content_save.py tests/integration/test_resend.py tests/integration/test_user_isolation.py
```

## Phase 5 Progress

### Task 5.1: Implement Categories and Nested Subcategories

**Status:** Complete; unit tests and live Neon PostgreSQL category isolation
verification passed.

**Implemented files:**

- `src/telegram_library/application/policies.py`
- `src/telegram_library/application/services/categories.py`
- `src/telegram_library/application/services/shell.py`
- `src/telegram_library/bot/states.py`
- `src/telegram_library/bot/handlers/items.py`
- `src/telegram_library/infrastructure/database/repositories/categories.py`
- `src/telegram_library/infrastructure/database/repositories/organization.py`
- `src/telegram_library/bot/handlers/categories.py`
- `src/telegram_library/bot/keyboards/categories.py`
- `src/telegram_library/bot/router.py`
- `src/telegram_library/__main__.py`
- `src/telegram_library/localization/my/messages.py`
- `tests/unit/test_categories.py`
- `tests/integration/test_category_isolation.py`

**What was implemented:**

- Root and nested categories can be created, browsed, and renamed.
- The user flow no longer requires copying or typing UUIDs: users open
  `/categories`, tap a category, and choose the next action from inline buttons.
- Create and rename are one-message FSM flows with `/cancel`; delete has a
  confirmation step and returns to the refreshed category list.
- After saving an item, selecting a Recent item, or using `/item`,
  `📂 Category ထည့်ရန်` opens a
  category picker. Users select a category name directly; `📂 အောက်ဆင်းရန်`
  opens nested categories while the item ID remains in owner-scoped FSM state.
- Category callback values still use UUIDs internally, and the application
  service rechecks the authenticated Telegram owner before every database
  operation.
- `Inbox` is created automatically and cannot be renamed or deleted.
- Category deletion moves direct child categories and item-category links to
  the owner's Inbox inside one transaction.
- An item can be assigned to multiple categories; duplicate links remain
  prevented by the existing composite primary key.
- Burmese command responses and inline keyboards keep Telegram presentation
  separate from database and business rules.

**Acceptance criteria verification:**

| Criterion | Status | Evidence |
|---|---|---|
| Create, rename, browse, and delete categories | **Passed** | `CategoryService`, `/categories`, inline category detail actions, one-message create/rename flows, and confirmed delete are implemented and unit-tested. Legacy commands remain available as fallback. |
| Nested categories have no product-defined depth limit | **Passed** | The existing self-referencing `categories` foreign key supports arbitrary nesting; creation validates only the owner-scoped parent. |
| Parent and child categories belong to the same user | **Passed** | Owner-bound transactions, owner predicates, composite foreign keys, and the category isolation integration test enforce this boundary. |
| Deletion follows approved Inbox reassignment | **Passed** | Direct children are reparented and item links are moved to Inbox before the source category is deleted, atomically. |
| Items can belong to multiple categories | **Passed** | `CategoryService.assign_item()` uses the existing many-to-many repository; the composite primary key prevents duplicate links without limiting different categories. The post-retrieval picker provides the normal user flow. |

**Verification performed:**

- `.venv\Scripts\python.exe -m pytest -q` — **64 passed, 10 skipped**; live PostgreSQL tests are skipped unless `RUN_DATABASE_INTEGRATION=1` and `DATABASE_URL` are configured.
- `RUN_DATABASE_INTEGRATION=1 .venv\Scripts\python.exe -m pytest tests/integration/test_category_isolation.py -q` — **1 passed** against the configured Neon database.
- `.venv\Scripts\ruff.exe check .` — passed.
- `.venv\Scripts\ruff.exe format --check .` — passed.
- `.venv\Scripts\python.exe -m mypy src` — passed.
- `.venv\Scripts\python.exe -m pip check` — passed.
- `.venv\Scripts\python.exe -m compileall -q src` — passed.

To run the live category isolation test after applying migrations in Neon:

```powershell
$env:RUN_DATABASE_INTEGRATION = "1"
\.venv\Scripts\python.exe -m pytest tests/integration/test_category_isolation.py -q
```

The live test uses temporary owners and removes their records in cleanup. It
does not require a Telegram bot token or external file storage.

### Task 5.2: Implement Tags

**Status:** Complete in code; live PostgreSQL tag isolation verification remains
opt-in.

**Implemented files:**

- `src/telegram_library/application/services/tags.py`
- `src/telegram_library/infrastructure/database/repositories/tags.py`
- `src/telegram_library/infrastructure/database/repositories/search.py`
- `src/telegram_library/bot/handlers/tags.py`
- `src/telegram_library/bot/keyboards/tags.py`
- `src/telegram_library/bot/keyboards/main_menu.py`
- `src/telegram_library/bot/states.py`
- `src/telegram_library/application/services/shell.py`
- `src/telegram_library/bot/router.py`
- `src/telegram_library/__main__.py`
- `src/telegram_library/localization/my/messages.py`
- `tests/unit/test_tags.py`

**What was implemented:**

- `/tag add <name>` creates a tag with readable whitespace and case-folded
  uniqueness normalization.
- `/tag list` lists only the authenticated user's tags and shows IDs needed by
  assignment commands.
- `/tag rename <tag-id> <name>` and `/tag remove <tag-id>` update or delete
  only owner-owned tags.
- `/tag assign <item-id> <tag-id>`, `/tag unassign <item-id> <tag-id>`, and
  `/tag item <item-id>` manage and display owner-scoped item links.
- `/tags` or the main-menu `🏷️ Tags` button opens a button-based tag menu;
  normal users can select tag names without seeing or copying tag UUIDs.
- After saving content, `🏷️ ဒီ item ကို Tag ထည့်ရန်` opens a tag picker. A new
  tag can be entered once and is assigned to that item immediately.
- Rename and create flows use one plain-text reply and support `/cancel`.
- Tag create/rename conflicts become safe Burmese responses. No SQL or
  database details are exposed to Telegram users.
- Assign, unassign, rename, and remove refresh `item_search.tag_names` in the
  same owner-bound transaction, so tag search metadata stays synchronized.

**Acceptance criteria verification:**

| Criterion | Status | Evidence |
|---|---|---|
| Users can add, rename, remove, and assign tags | **Passed** | `TagService`, `TagRepository`, Telegram `/tag` commands, and unit tests cover create/list/rename/remove/assign/unassign flows. |
| Tag names are unique per user using the approved normalization rule | **Passed** | `normalize_tag_name()` trims repeated whitespace and applies `casefold()`; PostgreSQL enforces `(owner_telegram_user_id, name_normalized)` uniqueness; duplicate and invalid-name tests pass. |
| Tags from another user cannot be assigned or displayed | **Passed** | Every tag/item lookup requires the authenticated owner; composite `item_tags` foreign keys and RLS add database-level protection; unit and opt-in integration isolation tests cover the boundary. |

**Verification performed:**

- `.venv\Scripts\python.exe -m pytest` — **57 passed, 7 skipped**.
- `.venv\Scripts\ruff.exe check .` — passed.
- `.venv\Scripts\ruff.exe format --check .` — passed.
- `.venv\Scripts\mypy.exe src` — passed.
- `.venv\Scripts\python.exe -m compileall -q src` — passed.
- Live PostgreSQL tests remain skipped unless `RUN_DATABASE_INTEGRATION=1`
  and `DATABASE_URL` are configured.

To run the live owner-isolation verification after migrations are applied:

```powershell
$env:RUN_DATABASE_INTEGRATION = "1"
\.venv\Scripts\python.exe -m pytest tests/integration/test_user_isolation.py tests/integration/test_category_isolation.py -q
```

## Phase 6 Progress

### Task 6.1: Implement Notes

**Status:** Complete in code; live PostgreSQL note verification remains opt-in.

**Implemented files:**

- `src/telegram_library/application/services/notes.py`
- `src/telegram_library/infrastructure/database/repositories/notes.py`
- `src/telegram_library/bot/handlers/notes.py`
- `src/telegram_library/bot/keyboards/notes.py`
- `src/telegram_library/bot/keyboards/categories.py`
- `src/telegram_library/bot/router.py`
- `src/telegram_library/__main__.py`
- `src/telegram_library/localization/my/messages.py`
- `tests/unit/test_notes.py`
- `tests/integration/test_notes.py`

**What was implemented:**

- `/notes <item_id>` lists multiple notes for one owner-owned item.
- `/note_add <item_id>` starts a Burmese one-message input flow.
- `/note_edit <item_id> <note_id>` edits only a note attached to that item.
- `/note_delete <item_id> <note_id>` deletes only an owner/item-matching note.
- `/cancel` exits the add/edit note input state through the existing FSM flow.
- Every note mutation refreshes `item_search.notes` in the same owner-bound transaction.

**Simplified user flow:**

1. Save or retrieve an item and press `📝 Note ထည့်ရန်`.
2. Send one note message; `/cancel` still cancels the input flow.
3. Press `📋 Notes ကြည့်ရန်` to view notes.
4. Use the numbered `ပြင်ရန်` or `ဖျက်ရန်` buttons for an existing note.

The item and note UUIDs are kept in callback data and are not shown in the
normal user-facing text. The existing UUID commands remain available for
advanced/manual use.

**Acceptance criteria verification:**

| Criterion | Status | Evidence |
|---|---|---|
| Users can add, list, edit, and delete multiple notes on their items | **Passed** | `NoteService`, Telegram note commands, Burmese input prompts, and unit CRUD tests cover all four operations and multiple notes. |
| Notes are owner-scoped and item-scoped | **Passed** | Service verifies the owner-owned item and note's matching `item_id`; repository queries require owner ID; unit and opt-in live tests cover cross-owner and wrong-item access. |
| Approved note content is included in the search projection | **Passed in code; live pending** | Create/update/delete call `SearchRepository.refresh_for_item()` in the same transaction; the integration test verifies projection text before and after changes when a live database is configured. |

**Verification performed:**

- `.venv\Scripts\python.exe -m pytest` — **57 passed, 7 skipped**.
- `.venv\Scripts\ruff.exe check .` — passed.
- `.venv\Scripts\ruff.exe format --check .` — passed.
- `.venv\Scripts\mypy.exe src` — passed.
- Live PostgreSQL note tests are skipped unless `RUN_DATABASE_INTEGRATION=1` and `DATABASE_URL` are configured.

**UX refinement verification:**

- `.venv\Scripts\python.exe -m pytest -q` — **64 passed, 10 skipped**.
- `.venv\Scripts\python.exe -m ruff check .` — passed.
- `.venv\Scripts\python.exe -m ruff format --check src tests` — passed.
- `.venv\Scripts\python.exe -m mypy src` — passed.
- `.venv\Scripts\python.exe -m compileall -q src` — passed.
- `.venv\Scripts\python.exe -m pip check` — passed.

To run the live note test after applying migrations:

```powershell
$env:RUN_DATABASE_INTEGRATION = "1"
\.venv\Scripts\python.exe -m pytest tests/integration/test_notes.py -q
```

### Task 6.2: Implement Favorites

**Status:** Complete in code; live PostgreSQL verification remains opt-in.

**Implemented files:**

- `src/telegram_library/application/services/favorites.py`
- `src/telegram_library/bot/handlers/favorites.py`
- `src/telegram_library/bot/keyboards/favorites.py`
- `src/telegram_library/application/services/shell.py`
- `src/telegram_library/bot/router.py`
- `src/telegram_library/__main__.py`
- `src/telegram_library/localization/my/messages.py`
- `tests/unit/test_favorites.py`

The existing owner-scoped `favorites` table and repository are reused. No new
schema migration is required because the composite owner/item primary key
already prevents duplicate favorite rows.

**What was implemented:**

- `/favorite <item_id>` adds an owner-owned item to favorites.
- `/unfavorite <item_id>` removes the owner's favorite.
- `/favorites [page]` lists favorites with bounded pagination.
- Saved or retrieved item action menus include a direct `⭐ Favorite ထည့်ရန်`
  button, so users do not need to copy an item UUID for the normal flow.
- Burmese inline controls support removing a favorite and moving between pages.
- Service and repository boundaries verify the requesting Telegram user before
  reading or changing favorite records.
- Repeated favorite requests are idempotent and do not create duplicate rows.

**Acceptance criteria verification:**

| Criterion | Status | Evidence |
|---|---|---|
| Users can favorite and unfavorite an item | **Passed** | `FavoriteService`, Telegram commands, inline callbacks, and mutation tests cover add/remove and repeated requests. |
| Favorite listing is paginated and owner-scoped | **Passed** | `list_page()` fetches one extra row for `has_next`; repository queries filter by owner; pagination and cross-owner unit tests pass. |
| An item cannot have duplicate favorite records | **Passed** | The `(owner_telegram_user_id, item_id)` primary key plus PostgreSQL `ON CONFLICT DO NOTHING` makes add idempotent; duplicate-add test passes. |

**Verification performed:**

- `.venv\Scripts\python.exe -m pytest` — **58 passed, 8 skipped**.
- `.venv\Scripts\python.exe -m pytest tests/unit/test_favorites.py tests/test_bot_shell.py` — **6 passed**.
- `.venv\Scripts\ruff.exe check .` — passed.
- `.venv\Scripts\ruff.exe format --check .` — passed.
- `.venv\Scripts\mypy.exe src` — passed.
- `.venv\Scripts\python.exe -m compileall -q src` — passed.
- Live PostgreSQL integration tests remain skipped unless
  `RUN_DATABASE_INTEGRATION=1` and `DATABASE_URL` are configured.

To run the focused favorite tests:

```powershell
\.venv\Scripts\python.exe -m pytest tests/unit/test_favorites.py -q
```

**Simplest user flow:**

1. Send or retrieve an item in the bot.
2. Press `⭐ Favorite ထည့်ရန်` from the item action buttons.
3. Press `⭐ Favorites` in the main menu, or send `/favorites`.
4. Press the remove button beside an item when it is no longer needed.

The UUID commands are still available for advanced use:

```text
/favorite <item_id>
/unfavorite <item_id>
```

To run the live owner-isolation checks after applying migrations:

```powershell
$env:RUN_DATABASE_INTEGRATION = "1"
\.venv\Scripts\python.exe -m pytest tests/integration/test_user_isolation.py -q
```

### Task 6.3: Implement Recent Items

**Status:** Complete in code; live PostgreSQL verification remains opt-in.

**Implemented files:**

- `src/telegram_library/infrastructure/database/repositories/items.py`
- `src/telegram_library/application/services/recent.py`
- `src/telegram_library/bot/handlers/recent.py`
- `src/telegram_library/bot/router.py`
- `src/telegram_library/__main__.py`
- `src/telegram_library/localization/my/messages.py`
- `tests/unit/test_recent.py`
- `tests/integration/test_recent.py`

**What was implemented:**

- `list_recent()` returns only the authenticated owner's successfully accessed
  items, ordered by `last_accessed_at` newest first with stable tie-breakers.
- `RecentService` validates pagination, keeps the owner transaction-bound, and
  fetches one extra row to determine whether a next page exists.
- `/recent` and the Burmese main-menu recent button render item retrieval
  buttons plus previous/next page callbacks.
- Retrieval timestamps remain unchanged when an item is missing or Telegram
  delivery fails because `touch_last_accessed()` is called only after delivery
  succeeds.

**Simplest user flow:**

1. Run `/start` once to open the library.
2. Tap `🕘 လတ်တလော` in the main menu, or send `/recent`.
3. Tap an item button to receive the saved content again.
4. Use the `နောက်စာမျက်နှာ` and `အရင်စာမျက်နှာ` buttons when more items exist.

Users do not need to copy or type item UUIDs or page numbers in the normal
flow; UUIDs and pagination callbacks remain internal Telegram actions.

**Acceptance criteria verification:**

| Criterion | Status | Evidence |
|---|---|---|
| Recent ordering follows last accessed/retrieved time | **Passed** | The repository orders by `last_accessed_at DESC`, then stable `created_at` and item-ID tie-breakers; the unit test verifies newest-to-oldest access order. |
| Results are paginated and owner-scoped | **Passed** | Service pagination plus Telegram page callbacks are implemented; every query uses the authenticated owner, and the unit test verifies page slicing and a second owner's isolation. |
| Missing or failed retrievals do not corrupt recent ordering | **Passed** | Retrieval updates `last_accessed_at` only after Telegram delivery; the unit test verifies a failed resend leaves both timestamps and ordering unchanged. |

**Verification performed:**

- `.venv\Scripts\python.exe -m pytest tests/unit/test_recent.py -q` — **4 passed**.
- `.venv\Scripts\python.exe -m pytest tests/unit/test_recent.py tests/integration/test_recent.py -q` — **4 passed, 1 skipped**.
- `.venv\Scripts\python.exe -m pytest -q` — **57 passed, 8 skipped**.
- `.venv\Scripts\ruff.exe check .` — passed.
- `.venv\Scripts\ruff.exe format --check src tests` — passed.
- `.venv\Scripts\mypy.exe src` — passed.
- `.venv\Scripts\python.exe -m compileall -q src` — passed.
- Live PostgreSQL tests remain skipped unless `RUN_DATABASE_INTEGRATION=1`
  and `DATABASE_URL` are configured.

Task 6.3 is complete. Phase 7 Tasks 7.1 and 7.2 and Phase 8 Tasks 8.1 and 8.2
are implemented; live Task 8.2 PostgreSQL verification remains pending.

## Phase 7 Progress

### Task 7.1: Implement Owner-Scoped Metadata Search

**Status:** Complete in code; live PostgreSQL verification remains opt-in.

**Implemented files:**

- `src/telegram_library/application/policies.py`
- `src/telegram_library/application/services/search.py`
- `src/telegram_library/infrastructure/database/repositories/search.py`
- `src/telegram_library/bot/handlers/search.py`
- `src/telegram_library/bot/router.py`
- `src/telegram_library/__main__.py`
- `src/telegram_library/localization/my/messages.py`
- `tests/unit/test_search.py`
- `tests/integration/test_search_isolation.py`

**What was implemented:**

- Search uses the existing `item_search` projection for filename, caption, URL,
  plain text, notes, category names, and tag names.
- `SearchService` validates owner, query length, page number, and pagination
  before opening the database transaction.
- `/search` accepts optional text. The main-menu `🔎 ရှာဖွေရန်` button opens a
  simple prompt, and result buttons retrieve items without typed UUIDs.
- Result pages use Previous/Next buttons and keep the query in the requesting
  user's FSM state rather than callback data.
- Empty, too-long, invalid-page, database-failure, and no-result cases return
  safe Burmese messages.
- Only the approved metadata projection is searched; PDF/image extraction,
  OCR, and AI are not used.

**Simplest user flow:**

1. Send `/start` once.
2. Tap `🔎 ရှာဖွေရန်` in the main menu.
3. Send a word or short phrase such as `စာအုပ်` or `project`.
4. Tap a result button to retrieve the saved item.
5. Use Previous/Next for more results; use `/cancel` to leave search.

**Acceptance criteria verification:**

| Criterion | Status | Evidence |
|---|---|---|
| Search supports the seven approved metadata fields | **Passed** | `SearchRepository` queries the generated `item_search.search_vector`; the integration test seeds projection metadata and retrieves the matching item. |
| Search is owner-scoped | **Passed** | Repository and owner-bound transaction filter by Telegram user ID; unit and opt-in PostgreSQL tests verify the second owner receives no results. |
| Results support pagination and item retrieval | **Passed** | `SearchService` fetches one extra row for `has_next`; buttons use internal `item:<uuid>` callbacks handled by owner-scoped retrieval. |
| Empty, long, and no-result queries return clear Burmese responses | **Passed** | Empty/201-character unit tests are rejected before database access; handler messages cover invalid query, no result, and failure. |
| PDF/image internal text is not searched | **Passed** | Search reads only `item_search`; no download, OCR, PDF extraction, or AI path was added. |

**Verification performed:**

- `.venv\Scripts\python.exe -m pytest tests/unit/test_search.py -q` — **4 passed**.
- `.venv\Scripts\python.exe -m pytest tests/unit/test_search.py tests/integration/test_search_isolation.py -q` — **4 passed, 1 skipped**.
- `.venv\Scripts\python.exe -m pytest -q` — **64 passed, 10 skipped**.
- `.venv\Scripts\ruff.exe check .` — passed.
- `.venv\Scripts\ruff.exe format --check src tests` — passed.
- `.venv\Scripts\mypy.exe src` — passed.
- `.venv\Scripts\python.exe -m compileall -q src` — passed.
- `.venv\Scripts\python.exe -m pip check` — passed.
- Live PostgreSQL tests remain skipped unless `RUN_DATABASE_INTEGRATION=1`
  and `DATABASE_URL` are configured.

Task 7.1 is complete. Task 7.2 is complete in code and has passed the live
PostgreSQL projection/isolation verification.

### Task 7.2: Maintain the Search Projection

**Status:** Complete; live PostgreSQL verification passed.

**Implemented files:**

- `src/telegram_library/application/services/search_projection.py`
- `src/telegram_library/application/services/categories.py`
- `src/telegram_library/application/services/tags.py`
- `src/telegram_library/application/services/notes.py`
- `src/telegram_library/infrastructure/database/repositories/organization.py`
- `tests/integration/test_search_projection.py`

**What was implemented:**

- Added `SearchProjectionService` helpers that refresh affected items through
  the caller's existing transaction, without opening nested transactions.
- Category assignment, rename, and deletion now refresh all affected item
  projections. Deleting a category refreshes items after their links move to
  Inbox, so the search result reflects the approved reassignment.
- Existing tag and note mutation flows now use the same projection helper while
  preserving their owner-bound transaction behavior.
- Added owner-scoped `list_item_ids_for_category()` to identify every item that
  needs a category projection refresh.
- Projection changes roll back with the organization/note/tag transaction if a
  later operation fails. Deleted items disappear through the existing composite
  foreign-key cascade, and search joins exclude inaccessible records.

**Acceptance criteria verification:**

| Criterion | Status | Evidence |
|---|---|---|
| New items appear in search after save | **Passed** | The projection integration test creates an item and projection in one transaction, then retrieves it through `SearchService`. Existing content-save integration also verifies the ingestion path. |
| Category, tag, and note changes update search content | **Passed** | Live projection test verifies category assign/rename/delete, tag assign/rename, and note create/update/delete; unit tests continue to cover tag/note refresh calls. |
| Deleted or inaccessible records do not appear | **Passed** | Live test deletes the item and verifies the search result disappears; a second owner searches the same phrase and receives no result. Foreign-key cascade and owner-scoped joins provide database protection. |
| Projection updates are transactionally safe or recoverable | **Passed** | Live test performs an organization change plus projection refresh, raises an error, and verifies both the relationship and projection remain rolled back. All normal mutation flows use the same transaction boundary. |

**Verification performed:**

- `.venv\Scripts\python.exe -m pytest tests/integration/test_search_projection.py tests/integration/test_search_isolation.py -q` with configured Neon PostgreSQL — **2 passed**.
- `.venv\Scripts\python.exe -m pytest -q` — **64 passed, 10 skipped**.
- `.venv\Scripts\ruff.exe check .` — passed.
- `.venv\Scripts\ruff.exe format --check src tests` — passed.
- `.venv\Scripts\mypy.exe src` — passed.
- `.venv\Scripts\python.exe -m compileall -q src` — passed.
- `.venv\Scripts\python.exe -m pip check` — passed.

Task 7.2 is complete. Phase 8 Tasks 8.1 and 8.2 are implemented; live Task 8.2
PostgreSQL verification remains pending before deployment-readiness work.

## Phase 8 Progress

### Task 8.1: Standardize errors, pagination, and Burmese UX

**Status:** Complete in code.

**Implemented files:**

- `src/telegram_library/bot/keyboards/navigation.py`
- `src/telegram_library/bot/keyboards/categories.py`
- `src/telegram_library/bot/keyboards/favorites.py`
- `src/telegram_library/bot/keyboards/notes.py`
- `src/telegram_library/bot/keyboards/tags.py`
- `src/telegram_library/bot/handlers/commands.py`
- `src/telegram_library/bot/handlers/search.py`
- `src/telegram_library/bot/handlers/recent.py`
- `src/telegram_library/bot/handlers/favorites.py`
- `src/telegram_library/bot/handlers/notes.py`
- `src/telegram_library/bot/handlers/tags.py`
- `src/telegram_library/application/services/shell.py`
- `src/telegram_library/domain/errors.py`
- `src/telegram_library/localization/my/messages.py`
- `tests/unit/test_user_messages.py`

**What was implemented:**

- Added one shared pagination-row helper and one Burmese previous/next label
  pair for favorites, recent items, and search results.
- Added an inline back-to-menu button to search, category, tag, and note input
  prompts. Item category, note list, and category-delete screens now provide
  an explicit back action.
- `/cancel` and inline cancel both clear FSM state and show the main menu.
- Replaced the generic callback placeholder with a safe stale-button message.
  Invalid and expired item/category/tag/note/favorite actions remain owner
  scoped and return Burmese errors without exception text or database details.
- Favorite list text and button labels now show readable item metadata instead
  of raw item UUIDs. UUIDs remain only in opaque callback data.
- Added a domain error type for stale Telegram interactions and message
  contract tests for Burmese/safe errors, shared pagination, flow navigation,
  and UUID-free favorite display.

**Acceptance criteria verification:**

| Criterion | Status | Evidence |
|---|---|---|
| Every multi-step flow supports cancel and back navigation where approved | **Passed** | Shared inline cancel is present for search/category/tag/note prompts; `/cancel` clears all FSM states; category/item-category/note screens expose back actions. |
| Lists use consistent pagination | **Passed** | Favorites, recent, and search use the shared `pagination_row()` helper and identical Burmese labels/callback shape. |
| User-facing errors are Burmese and do not reveal internal details | **Passed** | `tests/unit/test_user_messages.py` checks all mapped error messages for Burmese text and rejects traceback, SQLAlchemy, asyncpg, database URL, and PostgreSQL details. |
| Stale buttons and missing items are handled safely | **Passed** | Generic callbacks show a stale-button message; owner-scoped item/category/tag/note/favorite services map missing or invalid targets to safe Burmese responses. |

**Verification performed:**

- `.venv\Scripts\python.exe -m pytest tests/unit/test_user_messages.py -q` — **48 passed**.
- `.venv\Scripts\python.exe -m pytest -q` — **112 passed, 10 skipped**.
- `.venv\Scripts\ruff.exe check .` — passed.
- `.venv\Scripts\ruff.exe format --check src tests` — passed.
- `.venv\Scripts\mypy.exe src` — passed.
- `.venv\Scripts\python.exe -m compileall -q src` — passed.
- `.venv\Scripts\python.exe -m pip check` — passed.

Task 8.1 is complete. Task 8.2 integration/security tests are implemented;
live PostgreSQL verification is blocked by the current environment.

### Task 8.2: Complete integration and security testing

**Status:** Implemented in code; live PostgreSQL execution is **Blocked** by
the current environment's database connection restriction.

**Implemented files:**

- `tests/fixtures/__init__.py`
- `tests/fixtures/integration.py`
- `tests/integration/test_mvp_acceptance.py`
- `README.md`

**What was implemented:**

- Added a reusable opt-in PostgreSQL helper that takes the URL from the
  process environment without printing credentials and cleans synthetic users
  through composite-FK cascade cleanup.
- Added a complete synthetic owner-A workflow covering onboarding, document
  save, resend, nested categories, tags, notes, favorites, recent items, and
  metadata search.
- Added owner-B denial assertions for retrieval, categories, tags, notes,
  favorites, recent items, and search while owner-A data still exists.
- Added unsupported Telegram content coverage that verifies a safe Burmese
  response, a recorded failed ingestion event, and zero saved items.
- Documented local checks, opt-in live integration commands, migration setup,
  secret handling, and the MVP scope in `README.md`.
- Existing retry integration coverage verifies repeated updates are idempotent,
  intentional duplicate messages are saved, and a failed protected update can
  recover on retry.

**Acceptance criteria verification:**

| Criterion | Status | Evidence |
|---|---|---|
| Onboarding, save, resend, categories, subcategories, tags, notes, favorites, recent, and search are covered | **Passed in test code; live Blocked** | `tests/integration/test_mvp_acceptance.py` exercises the complete synthetic workflow, but the live PostgreSQL run could not connect in this environment. |
| Unsupported content and retry behavior are covered | **Passed in test code; live Blocked** | Unsupported content is asserted in the new acceptance test; protected-content retry and idempotent duplicate behavior are covered by `test_ingestion_retries.py`. |
| Cross-user access is denied for every user-owned operation | **Passed in test code; live Blocked** | The new owner-A/owner-B service workflow plus existing isolation, category, notes, resend, recent, and search integration tests assert owner boundaries. |
| `pytest`, `ruff`, and `mypy` pass | **Passed** | Local full suite: 135 passed, 12 live integration tests skipped; Ruff, format, and mypy passed. |
| No AI, OCR, external storage, or backup is used by MVP tests | **Passed** | Source/dependency audit found no such runtime imports; tests use Telegram file IDs/metadata only, and README records the scope boundary. |

**Verification performed:**

- `.venv\Scripts\python.exe -m pytest -q` — **135 passed, 12 skipped**.
- `.venv\Scripts\python.exe -m pytest tests/integration/test_mvp_acceptance.py -q` — **2 skipped** without live integration environment.
- `.venv\Scripts\ruff.exe check .` — passed.
- `.venv\Scripts\ruff.exe format --check src tests` — passed.
- `.venv\Scripts\mypy.exe src` — passed.
- `.venv\Scripts\python.exe -m compileall -q src` — passed.
- `.venv\Scripts\python.exe -m pip check` — passed.
- Live run with `RUN_DATABASE_INTEGRATION=1` was attempted without printing
  the configured URL; the sandbox blocked the database connection with
  `WinError 5`, and the escalated retry did not complete.

Task 8.2 implementation is complete, but deployment-readiness work should wait
until the live PostgreSQL command in `README.md` completes successfully.

### UX Refinement: Folder-first library navigation

**Status:** Implemented in code; live database verification remains blocked.

**What was implemented:**

- Renamed the primary navigation to Burmese `📁 ဘာသာရပ်များ` and added
  `📂 အမျိုးအစားများ`; Tags remain available from an item or `/tags` but no
  longer occupy a primary main-menu slot.
- Content continues to save automatically to Inbox, now explained to users as
  `📥 မခွဲရသေး Folder`; the item action screen lets the user move it into a
  subject folder without typing an ID.
- The internal system Inbox is shown in Telegram as `📥 မခွဲရသေး`, so users
  can immediately understand where an unsorted save went.
- Folder pages now show a `📍 လမ်းကြောင်း` breadcrumb such as
  `📥 မခွဲရသေး › ဘာသာရပ် › Subfolder`, with folder and item emoji signs.
- Added automatic type folders for files/PDFs, photos, videos, audio, voice,
  links, and text messages. These are owner-scoped views over one saved item,
  not duplicate storage.
- Category browse and detail screens now show readable item buttons inside the
  selected subject folder. Search now shows matching folder buttons before item
  results.
- Added a folder/type browsing service and owner-scoped repository queries with
  pagination, plus unit coverage for type-folder isolation, pagination, and
  UUID-free button labels.
- Reworked Burmese help text to explain save-to-Inbox, folder selection, type
  views, search, item actions, and Home navigation.
- The earlier four-button menu was superseded by a three-button menu:
  `📁 စာကြည့်တိုက်`, `🔎 ရှာရန်`, and `❓ သုံးနည်း`. Type folders are opened
  from inside the library root, while Recent and Favorites remain out of the
  primary flow.
- Fixed the Help button route so tapping `❓ သုံးနည်း` now returns the short
  Burmese guide and the three-button menu.
- Added consistent emoji visual cues and Home buttons to make Telegram's
  color-limited inline keyboards easier to scan.

**Acceptance criteria verification:**

| Criterion | Status | Evidence |
|---|---|---|
| Subject folders can be created, browsed, and show their items | **Passed in code** | `CategoryService` now loads folder items owner-scoped; browse/detail buttons retrieve readable items; category tests remain green. |
| PDF/photo/video/audio/link/text views are separate and do not duplicate storage | **Passed in code** | `LibraryBrowseService` and `list_by_content_kind()` provide automatic type views over `library_items`; unit tests cover type pagination and owner binding. |
| Search returns matching folders and items | **Passed in code** | `CategoryService.search()` adds owner-scoped folder matches to the search handler before item results. |
| Items saved without a folder remain discoverable | **Passed in code** | Ingestion keeps the Inbox relationship and user-facing save message now identifies it as `📥 မခွဲရသေး Folder`. |
| Help and navigation are clear Burmese UX | **Passed** | The Help button is routed, the guide is short, and the primary menu has only three actions with type folders inside the library. |
| Quality and ownership checks remain green | **Passed locally; live Blocked** | `135 passed, 12 skipped`; Ruff, format, mypy, and compileall pass. Live PostgreSQL tests still need a network-enabled run. |

**Files added or changed for this UX refinement:**

- `src/telegram_library/application/services/library.py`
- `src/telegram_library/application/services/categories.py`
- `src/telegram_library/infrastructure/database/repositories/items.py`
- `src/telegram_library/infrastructure/database/repositories/categories.py`
- `src/telegram_library/infrastructure/database/repositories/organization.py`
- `src/telegram_library/bot/handlers/types.py`
- `src/telegram_library/bot/handlers/start.py`
- `src/telegram_library/bot/handlers/search.py`
- `src/telegram_library/bot/keyboards/types.py`
- `src/telegram_library/bot/keyboards/categories.py`
- `src/telegram_library/bot/keyboards/main_menu.py`
- `src/telegram_library/bot/router.py`
- `src/telegram_library/localization/my/messages.py`
- `tests/unit/test_library_browse.py`
- `tests/unit/test_categories.py`
- `tests/unit/test_onboarding.py`

The next step is a network-enabled Telegram/PostgreSQL manual acceptance run;
deployment-readiness work should wait until that live flow is confirmed.

### UX Refinement: Color-cued two-column main menu

**Status:** Implemented in code; Telegram client controls native button
background colors.

The main menu now follows the reference mobile layout: a full-width primary
`🟢 📥 ဖိုင်သိမ်းရန်` button, two-column navigation rows, and a full-width Help
button. Each action has a distinct emoji cue so users can scan the menu even
when Telegram uses a dark or light theme. The save button explains that users
should send a PDF, file, photo, video, link, or text directly to the chat.

Telegram Bot API does not expose per-button background-color settings for
ReplyKeyboardMarkup or InlineKeyboardMarkup. Exact colored rectangular
buttons would require a Mini App/Web App, which is outside the approved
Telegram-only scope. The implementation therefore uses native Telegram
keyboards plus stable color-cued emoji labels.

Verification: `.venv\Scripts\python.exe -m pytest -q` — **131 passed, 12
skipped**; Ruff, format, mypy, compileall, and pip checks also passed.

### UX Refinement: Remove Favorites from the primary user flow

The `⭐ အကြိုက်ဆုံး` button was removed from the main menu because it was not
clear to the user. Favorite database tables and legacy commands remain intact
for now so existing data is not destructively deleted; a later migration can
remove them if the product decision is to retire Favorites completely.

Tags were renamed in the Burmese UI to `အမှတ်အသားများ` and now explain their
purpose with examples. Saved/retrieved item actions also expose
`🏷️ အမှတ်အသားထည့်ရန်`, so a user can choose an existing label or create one
without copying an item UUID.

### Test reliability: Windows temporary-directory cleanup

**Status:** Complete

`test_settings_load_local_env_file_without_overwriting_process_env` now restores
the original process working directory in a `finally` block. This prevents
Windows `WinError 5` during pytest's temporary-directory cleanup when the test
changes into its temporary `.env` directory.

**Verification:**

- Focused test — **1 passed**.
- Full suite — **135 passed, 12 skipped**.
- Ruff, format, mypy, compileall, and pip check — **passed**.

### Item lifecycle: move, delete, and immediate save response

**Status:** Implemented in code; live database and Telegram verification remain
blocked until a network-enabled manual run.

**What was implemented:**

- `📁 Folder ရွှေ့ရန်` now replaces the item's old folder link with the selected
  folder, so an item does not remain duplicated in the old Inbox/folder.
- Added `🗑 ဖျက်ရန်` to the item action row with a confirmation step. Deleting
  an item removes its Telegram metadata, folder links, notes, tags, favorites,
  and search projection through the existing PostgreSQL cascades.
- Added folder-level and type-level `🗑 အားလုံးဖျက်ရန်` actions with one
  confirmation, so users do not need to delete items one by one.
- Folder and type pages now show the current hierarchy/type path clearly, and
  save confirmation stays concise while the item is automatically available in
  its type view.
- Saving now sends `⏳ သိမ်းဆည်းနေပါတယ်...` immediately, then edits that same
  message to the final result and action buttons after the database operation.
- Added owner-scoped item deletion service/repository behavior and move/search
  projection tests.

**Acceptance criteria verification:**

| Criterion | Status | Evidence |
|---|---|---|
| An item can be moved to another folder | **Passed in code** | `CategoryService.move_item()` clears the old folder links, assigns the selected owner folder, and refreshes search projection. |
| An item can be safely deleted | **Passed in code** | `ItemService.delete()` and the confirmation keyboard use owner-scoped deletion; PostgreSQL cascades remove related metadata. |
| A folder/type list can be bulk deleted | **Passed in code** | Folder and type confirmation callbacks call owner-scoped bulk repository deletes and report the deleted count. |
| Folder hierarchy is visible | **Passed in code** | `CategoryService.browse()` returns ancestors and the shell renders a breadcrumb with folder/item signs. |
| Save gives immediate user feedback | **Passed in code** | The shell sends a processing message before awaiting ingestion and edits it with the final result. |
| Common item actions remain simple | **Passed** | The normal item row now contains only Folder, Delete, and Home; Tag/Note remain available only through their explicit commands. |
| Quality checks remain green | **Passed locally; live Blocked** | `135 passed, 12 skipped`; Ruff, format, mypy, compileall, and pip check pass. |

**Files added or changed:**

- `src/telegram_library/application/services/items.py`
- `src/telegram_library/application/services/categories.py`
- `src/telegram_library/application/services/shell.py`
- `src/telegram_library/infrastructure/database/repositories/items.py`
- `src/telegram_library/infrastructure/database/repositories/organization.py`
- `src/telegram_library/bot/keyboards/categories.py`
- `src/telegram_library/bot/keyboards/types.py`
- `src/telegram_library/bot/handlers/types.py`
- `src/telegram_library/bot/router.py`
- `src/telegram_library/localization/my/messages.py`
- `src/telegram_library/__main__.py`
- `tests/unit/test_items.py`
- `tests/unit/test_categories.py`

The next step is to run the bot with the configured `.env`, then manually test
save, move, delete, and response timing in Telegram.

### Live connectivity check

**Status:** Telegram API and PostgreSQL connectivity passed; end-to-end manual
Telegram interaction is blocked by another polling instance.

**Verification performed:**

- Started the bot with the configured `.env` using network-enabled execution.
- Telegram API authentication/endpoint reached the polling stage successfully.
- A read-only PostgreSQL `SELECT 1` returned `database-ok` without printing the
  configured URL or token.
- Telegram returned `Conflict: terminated by other getUpdates request`, which
  means another process/server is already polling this bot token. The temporary
  verification process was stopped to avoid competing with it.

Only one long-polling bot process may run for this token. Stop the other process
and start the latest local code before performing the save, move, delete, and
response-timing checklist in Telegram.

### Final private-channel-style folder UX

**Status:** Implemented and locally verified; Telegram manual verification is
the remaining next step.

**Current user flow:**

1. Main menu uses short labels: `📁 စာကြည့်တိုက်`, `🔎 ရှာရန်`, and
   `❓ သုံးနည်း`.
2. `📁 စာကြည့်တိုက်` opens the main data view. `📂 အမျိုးအစားများ (Auto)` is now
   the first folder action, followed by the automatic Inbox `📥` and user folders.
3. Every new message is saved to `📥` immediately. The item action row now
   contains only `📁`, `🗑`, and `🏠`.
4. PDF uploads are stored as `pdf` and shown under `📕 PDF`. Other Telegram
   documents are stored as `file` and shown under `📎 ဖိုင်များ`. Existing
   legacy `document` rows are separated by their stored MIME type or filename.
5. Folder and type item buttons prefer the original filename, then caption or
   text, and show one page at a time with pagination so large folders remain
   readable.
6. Folder/type pages offer one confirmed `🗑` action. Folder delete callbacks
   acknowledge Telegram before the database operation, then refresh the page.
   The delete operation is owner-scoped and removes the selected scope's items
   together with their PostgreSQL-cascaded metadata.
7. Saving sends `⏳ သိမ်းနေပါတယ်...` first and finishes in a background task,
   so a slow database/network operation does not block the next update.
8. The folder bulk-delete confirmation callbacks use compact identifiers under
   Telegram's 64-byte limit; the previous `BUTTON_DATA_INVALID` cause is fixed.
9. `/start` and Help now show the readable Burmese guide plus the explicit
   folder tree, while inline actions keep short icon-plus-label buttons.

**Latest verification:**

- Full suite: **135 passed, 12 skipped**.
- Ruff check: **passed**.
- Mypy: **passed** (`72` source files).
- Compileall: **passed**.
- The skipped tests are live integration tests requiring the configured
  PostgreSQL/network environment.

### PDF save failure fix

**Status:** Complete; focused live PostgreSQL verification passed.

The Telegram adapter already classified PDF uploads as `pdf`, but the existing
PostgreSQL `library_items_content_kind_check` constraint did not allow that
value. The insert therefore rolled back and Telegram showed the generic save
failure message.

**What was implemented:**

- Added `pdf` to the fresh-install `0001_initial_schema.sql` content-kind check.
- Added `0003_add_pdf_content_kind.sql` to replace the constraint for existing
  databases without changing saved data.
- Applied the PDF constraint migration to the configured PostgreSQL database.
- Updated the live content-save acceptance test to assert `content_kind = pdf`.

**Verification:**

- Focused live PDF save test: **1 passed**; it saved metadata, Telegram file
  IDs, the Inbox relationship, and cleaned up its test record.
- Full local suite: **135 passed, 12 skipped**.
- Ruff, format check, mypy, compileall, and pip check: **passed**.

Telegram manual check: restart the bot with the latest code, send one PDF, then
open `📁 စာကြည့်တိုက်` → `📂 အမျိုးအစားများ` → `📕 PDF`. The original PDF filename
should appear there.

### Inbox and automatic type-folder visibility fix

**Status:** Complete and locally verified.

**What was implemented:**

- Inbox and subject-folder item lists now use Previous/Next pagination instead
  of silently showing only the first ten saved items. Text, video, photo, PDF,
  voice, and other content kinds remain in the same owner-scoped Inbox list.
- `📂 အမျိုးအစားများ (Auto)` is placed first in the library view so it cannot be
  hidden below a long list of user folders.
- The Auto screen now explains that saved items are automatically separated and
  keeps dedicated PDF, File, Photo, Video, Audio, Voice, Link, and Text views.
- Added unit coverage for mixed-content Inbox pagination and the visible Auto
  folder entry.

**Verification:**

- Full local suite: **135 passed, 12 skipped**.
- Focused live MVP category/Inbox acceptance: **1 passed** against the
  configured PostgreSQL database; the owner-scoped workflow and cleanup passed.
- Read-only database check found **0** saved items without a folder link, so
  missing older Inbox items were caused by the old first-page-only list view.
- Ruff, format check, mypy, compileall, and pip check: **passed**.

Telegram manual check: restart the bot, open `📁 စာကြည့်တိုက်`, use the first
`📂 အမျိုးအစားများ (Auto)` button, and then open `📕 PDF` or another type. Open
`📥` to see mixed Inbox items; use `နောက် ▶️` when there are more than one page.

### Fast button responses, automatic type browsing, and useful tags

**Status:** Complete and locally verified.

**What was implemented:**

- Callback buttons acknowledge immediately before PostgreSQL work, so Telegram
  stops showing the loading spinner as soon as the button is pressed.
- Library, type, recent, tags, and favorites screens show `⏳ ဖွင့်နေပါတယ်...`
  immediately and replace that message with the loaded result.
- The Auto type menu is reachable from the first Library button and from Inbox;
  each type query remains owner-scoped and supports its own item list.
- Selecting a tag now shows the tagged items with readable filenames/text,
  item-open buttons, pagination, and rename/delete actions. Assigning a tag
  returns to that tag's item list, and tag text no longer exposes UUIDs.
- Added unit coverage for tagged-item browsing and the new tag item buttons.

**Verification:**

- Full local suite: **135 passed, 12 skipped**.
- Focused tags/categories/type tests: **24 passed**.
- Read-only type-view source check confirmed saved `pdf`, `photo`, `text`,
  `url`, `video`, and `voice` records are available for the automatic views.
- Ruff, format check, mypy, compileall, and pip check: **passed**.

Telegram manual flow: restart the bot, press `📁 စာကြည့်တိုက်` and confirm the
loading message appears immediately. Open `📂 အမျိုးအစားများ (Auto)` → `📕 PDF`.
For tags, open an item → `🏷️ အမှတ်အသားထည့်ရန်` → choose/create a tag → press
that tag; its saved items should appear as buttons.

**Telegram test requirement:** stop every other process polling this bot token,
then run exactly one current local bot process. A second polling process causes
Telegram `Conflict: terminated by other getUpdates request`, which makes the
bot appear slow or unresponsive even though the code is healthy.

### Automatic type owner fix and direct Home navigation

**Status:** Complete and locally verified.

**What was fixed:**

- Type-folder callbacks now use `callback.from_user.id`, the user who pressed
  the button. The previous code used `callback.message.from_user.id`, which is
  the bot's sender ID; therefore real Inbox items were incorrectly shown as
  empty in automatic folders.
- Type-folder loading still sends `⏳ ဖွင့်နေပါတယ်...` immediately and updates
  it with the owner-scoped result after the database query completes.
- Folder, item retrieval, Recent, Search, and Favorite callbacks now use the
  same loading-then-update pattern for slower database operations; the
  callback is acknowledged first so the Telegram spinner stops immediately.
- `🏠 မူလ` now returns directly to the main reply-keyboard menu and clears any
  active guided state. The callback is acknowledged before state work so the
  Telegram button does not remain spinning.
- Added regression tests for the clicking-user owner ID and direct Home flow.

**Acceptance verification:**

- Full local suite: **137 passed, 12 skipped**.
- Focused type/navigation tests: **20 passed**.
- Ruff and mypy: **passed**.
- Read-only production database check: saved `document` and `text` records are
  present; the exact owner-scoped PDF query returns the PDF for its owner.

Telegram manual check: restart the bot process, open `📁 စာကြည့်တိုက်` →
`📂 အမျိုးအစားများ (Auto)` → `📕 PDF`. The saved PDF should now appear. Press
`🏠 မူလ` from any inline page and the main menu should be sent immediately.

### Vercel serverless deployment adaptation

**Status:** Implemented in code; external Vercel deployment remains manual.

**What changed:**

- Added `api/telegram.py` as a Telegram HTTPS webhook Function and
  `api/health.py` as a safe `ok` liveness Function.
- Added `vercel.json` with Python Function bundling exclusions and a 60-second
  webhook duration limit.
- Moved shared bot/database/service construction into `runtime.py`, so polling
  and webhook deployments use the same application wiring.
- Added PostgreSQL-backed aiogram FSM storage and migration `0004`. This keeps
  category, search, tag, and note multi-step state across Vercel cold starts.
- Webhook requests now wait for deferred content ingestion to finish before
  closing the database and Telegram resources.
- Updated README and `.env.example` for Vercel environment variables, webhook
  registration, health verification, and switching back to local polling.

**Acceptance verification:**

- Webhook secret validation and JSON update validation tests: **16 focused
  tests passed**.
- Ruff, format, mypy, compileall: **passed**.
- Full local suite after this change: **143 passed, 12 skipped**.
- Configured PostgreSQL database: migration `0004` applied; `fsm_states` is
  present with RLS enabled and forced.
- Local Vercel config validation: `vercel.json`, `/api/telegram`, and
  `/api/health` routes are valid. Vercel build reached account authentication
  and stopped because the local Vercel login is expired; no deployment was
  created.
- Actual Vercel deploy, environment secrets, and Telegram webhook registration
  require the user's Vercel/BotFather accounts and remain manual; migration
  `0004` is already applied to the configured Neon database.

## Phase 9 Progress

### Task 9.1: Prepare Vercel webhook deployment configuration

**Status:** Complete in code and documentation; the Production deployment is
live and the remaining Telegram 500 investigation is instrumented safely.

**What was implemented:**

- Added `api/telegram.py` for Telegram HTTPS webhook updates and
  `api/health.py` for a private-data-free `ok` response.
- Added `vercel.json` with Python Function configuration and a 60-second
  webhook duration limit.
- Centralized bot/database/service construction in `runtime.py`.
- Added owner-scoped PostgreSQL FSM storage and migration `0004`, so serverless
  cold starts do not lose category, search, tag, or note flow state.
- Webhook requests wait for deferred ingestion before closing resources.
- Removed the unused legacy deployment configuration and made Vercel webhook
  the supported hosted deployment path.

**Acceptance criteria verification:**

| Criterion | Status | Evidence |
|---|---|---|
| Required environment variables are documented | **Passed** | `.env.example`, `README.md`, and Vercel instructions document token, database URL, webhook secret, and pool settings. |
| Secrets are not committed | **Passed** | `.env` and local database artifacts are ignored; Vercel secrets are entered in the dashboard. |
| Telegram webhook transport is supported | **Passed in code** | `api/telegram.py` validates the secret header and feeds Telegram `Update` objects to the aiogram dispatcher. |
| Serverless state is durable and owner-scoped | **Passed in code/database** | `fsm_states` uses the Telegram user ID, composite key, and forced RLS; migration `0004` is applied to the configured Neon database. |
| Health monitoring is private-data-free | **Passed** | `api/health.py` returns only `ok`. |
| Deployment/fallback instructions are documented | **Passed** | README documents Vercel deploy, webhook registration, health check, and returning to local polling. |

**Verification performed:**

- Full local suite: **143 passed, 12 skipped**.
- Ruff, format, mypy, compileall, and pip check: **passed**.
- Vercel config validation: `vercel.json`, `/api/telegram`, and `/api/health`
  routes are present and valid.
- Configured Neon database: `fsm_states` exists with RLS enabled and forced.
- Vercel CLI account access was verified without exposing secret values.
- Production contains `TELEGRAM_BOT_TOKEN`, `DATABASE_URL`, and
  `TELEGRAM_WEBHOOK_SECRET` with Production scope.
- Latest verified Production deployment `dpl_FN1pnmTDaeXq74KJFxou4dYhcBa4` is
  Ready and
  aliased to `https://telegram-digital-library.vercel.app`.
- The Production health endpoint returned `200 OK` with `ok`.

**Live deployment check:** The production webhook reached the Function. The
Vercel runtime log identified the repeated 500 cause as
`Router is already attached to <Dispatcher ...>`. A warm serverless process was
reusing module-level aiogram routers while building a new Dispatcher per
request. The dispatcher now receives an unattached clone for every request.

**Unresolved deployment decision:**

The hosted deployment uses Telegram webhook mode on Vercel. Local long polling
remains available as a development fallback; switch between the two by setting
or deleting the Telegram webhook, never by running both at once.

The next planned implementation is Task 9.2: document/configure basic
UptimeRobot monitoring using Vercel's `/api/health` without committing
credentials.

### Live webhook 500 investigation

**Status:** Diagnostic deployment complete; Telegram update-path verification
is the next manual check.

**What changed:**

- Added safe Vercel log markers for configuration and update-processing
  failures. RuntimeError details are bounded and configured secrets are
  redacted.
- Cloned module-level aiogram routers before attaching them to each Dispatcher,
  preventing the warm-webhook `Router is already attached` failure.
- Added `.vercelignore` for local caches, virtual environments, tests, and
  local environment files so Windows cache permissions cannot block deploys.
- Removed only the generated `.pytest_cache` and `.pytest-tmp` directories that
  blocked the Vercel CLI upload; source code and database files were untouched.

**Verification:**

- Full local suite: **144 passed, 12 skipped**.
- Ruff check: **passed**.
- Ruff format check and mypy: **passed**.
- `git diff --check`: **passed**.
- Production deployment `dpl_EW3qFsGSxA6EJPtWVWEyCyJo3BVr`: **Ready**.
- Production health check: **200 OK**.

**Next step:** Commit `1690e73` is pushed to `main`, and the Git-connected
Production deployment is Ready. Send `/start` once after this deployment and
confirm the bot reply; the latest deployment has not received a Telegram
request yet.

### Webhook response-speed optimization

**Status:** Implemented and locally verified; Production Telegram timing check
remains after deployment.

**What changed:**

- Warm Vercel workers now reuse one asyncio runner, aiogram Bot session,
  Dispatcher, and database pool instead of rebuilding and closing them for
  every webhook request.
- `/start` now sends the guide and main menu before waiting for the user setup
  database write, so the user sees the reply first while onboarding completes.
- The serverless runtime serializes access to its shared event loop and keeps
  the existing owner-scoped database and FSM behavior.

**Verification:**

- Full local suite: **146 passed, 12 skipped**.
- Ruff check and format check: **passed**.
- Mypy: **passed**.
- New `/start` fast-path and payload tests: **passed**.

**Next step:** Deploy this change, send `/start` and one main-menu button in
Telegram, then compare the Vercel request duration with the previous 6–8
second cold-request behavior.

### Inline-button TelegramBadRequest handling

**Status:** Implemented and locally verified; Production deployment is the
next step.

**What changed:**

- `TelegramBadRequest` details are logged in a bounded, redacted form so
  reasons such as stale callbacks or unchanged messages can be diagnosed.
- Callback updates that Telegram rejects after handler processing now return
  safe HTTP 200 instead of webhook HTTP 500, preventing repeated retries of an
  old screen button.
- `DOCUMENTATION_AND_MAINTENANCE.md` records callback timing expectations,
  stale-button recovery, monitoring, deployment, and release procedures.

**Verification:**

- Focused webhook and dispatcher tests: **11 passed**.
- Ruff and format checks: **passed**.
- Mypy: **passed**.

**Next step:** Deploy the latest commit, open the current Library screen, and
press one inline folder/type button once. Confirm the screen changes and that
Vercel shows no new 500 for that request.

### Telegram network error hardening

**Status:** Implemented and locally verified; Production deployment is the
next step.

- `TelegramNetworkError` now includes its bounded/redacted client reason in
  the diagnostic log.
- The webhook retries one transient Telegram API failure immediately. If the
  retry also fails, it returns HTTP 500 so Telegram can redeliver the update;
  update-id idempotency prevents duplicate saved items.
- This addresses the transient production error at
  `2026-12-19T14:53:36.591Z` without exposing the bot token or database URL.

### Collection completeness and media deduplication

**Status:** Implemented, Neon migration `0006` applied, and deployed to
production.

- Media-group collection creation now uses one atomic owner/chat/group lookup,
  so concurrent Telegram webhook deliveries append to the same collection
  instead of racing to create separate or incomplete rows.
- Telegram asset references are idempotent per owner, item, and file ID;
  repeated message references are also ignored. Migration `0006` removes old
  duplicate assets before adding the database uniqueness guard.
- Collection captions now summarize the complete content in one label, for
  example `📦 Collection — 🖼️ Photo × 2 · 🎬 Video × 1`. Retrieval places this
  label on the first returned media and sends every stored asset afterward.
- Existing text/link captions inside a collection are kept without repeatedly
  appending the same value.

**Verification:** Focused schema, ingestion, and retrieval tests: **25 passed**;
full local suite: **155 passed, 12 skipped**; Ruff check/format, mypy,
compileall, and `git diff --check`: **passed**. Production deployment
`dpl_DZGKt7ZjgTcBeGsh91pdi2uCxANW` is **Ready** and `/api/health` returned
**200 OK**.

**Next step:** Send one new mixed media album in Telegram. Open the saved
`📦 Collection` item and confirm every media appears once with the type summary
on the first returned item.

### Fast inline-button acknowledgement and screen updates

**Status:** Implemented, locally verified, and deployed to production.

- Inline callbacks now show the existing `⏳ ဖွင့်နေပါတယ်...` acknowledgement
  toast immediately, before database work.
- Removed the extra loading-message send/edit pair from type, category, search,
  recent, tag, favorite, and item navigation callbacks. The current screen is
  updated once with the final result instead of creating another loading
  message first.
- `/start` sends the guide and menu before the onboarding database upsert in
  the normal aiogram route as well as the Vercel fast path.
- Home callbacks acknowledge with a visible home toast before returning to the
  main reply keyboard.

**Verification:** Full local suite: **155 passed, 12 skipped**. Ruff check and
format, mypy, compileall, and `git diff --check`: **passed**.

Production deployment `dpl_FPepcrBrXbKeLCNYXX66mg58zQC6` is **Ready** and
`/api/health` returned **200 OK**.

**Next step:** Press one inline folder button, one type button, and one bottom
menu button in Telegram. The inline button should show the loading toast
immediately; the current screen should update once without a second loading
message.
