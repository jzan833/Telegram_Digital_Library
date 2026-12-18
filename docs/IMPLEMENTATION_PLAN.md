# Telegram Personal Digital Library Bot - Implementation Plan

## Plan Status

This plan is based on `PRD.md`, `Architecture.md`, the approved database model, and the approved Telegram user flows. It is a planning document only. No implementation is included here.

The priority is a reliable Telegram-only MVP. AI, OCR, embeddings, external storage, and backup remain out of scope until the MVP is accepted.

## Delivery Order

```text
Decision gates
  -> Project foundation
  -> Database and isolation
  -> Telegram shell
  -> Save and resend
  -> Organization
  -> Notes, favorites, recent items
  -> Search
  -> Reliability and security hardening
  -> Integration testing
  -> Deployment readiness
  -> MVP approval
  -> Future AI phases
```

## Phase 0 - Decision Gates

**Status:** Complete. The approved option values are recorded in `docs/PRD.md`, `docs/Architecture.md`, and `docs/PROGRESS.md`. Phase 1 is unblocked.

### Task 0.1: Resolve product and architecture decisions

**Objective:** Finalize decisions that affect schemas, handlers, and user flows before implementation.

**Expected files:**

- `docs/PRD.md`
- `docs/Architecture.md`
- `docs/IMPLEMENTATION_PLAN.md` if sequencing changes

**Acceptance criteria:**

- Direct private chat versus group/channel support is approved.
- Automatic save versus confirmation is approved.
- Maximum category depth and category-deletion behavior are approved.
- Final Inbox label is approved.
- Search fields and ranking are approved.
- Recent-item definition is approved.
- Resend filename/caption behavior is approved.
- Duplicate-file policy is approved.
- Database access and migration tools are selected.
- Free-hosting capacity assumptions are documented.

No implementation task should cross this gate when its behavior depends on an unresolved decision.

## Phase 1 - Project Foundation

### Task 1.1: Create the Python project skeleton

**Objective:** Establish the package structure defined by the architecture without implementing product behavior.

**Expected files:**

- `pyproject.toml`
- `.env.example`
- `src/telegram_library/__init__.py`
- `src/telegram_library/__main__.py`
- `src/telegram_library/config.py`
- `tests/`

**Acceptance criteria:**

- The package can be imported from the `src` layout.
- Configuration names are documented without real secrets.
- Local commands from `AGENTS.md` have a defined project target.
- No bot token, database URL, or personal data is committed.

### Task 1.2: Establish quality tooling

**Objective:** Make formatting, linting, typing, and testing repeatable.

**Expected files:**

- `pyproject.toml`
- Optional test configuration under `tests/`

**Acceptance criteria:**

- `pytest` and `pytest-asyncio` run successfully.
- `ruff check .` and `ruff format --check .` have defined behavior.
- `mypy src` has a defined configuration.
- A minimal test proves the test environment works.

## Phase 2 - Database and Ownership Foundation

### Task 2.1: Finalize the PostgreSQL schema

**Objective:** Convert the approved logical model into migration-ready schema specifications.

**Expected files:**

- `src/telegram_library/infrastructure/database/migrations/`
- `docs/` database notes if schema decisions need clarification

**Tables:**

- `users`
- `library_items`
- `telegram_assets`
- `telegram_message_refs`
- `ingestion_events`
- `categories`
- `item_categories`
- `tags`
- `item_tags`
- `item_notes`
- `favorites`
- `item_search`

**Acceptance criteria:**

- Every user-owned table contains an owner Telegram user ID.
- Foreign keys prevent cross-user relationships.
- Category parent relationships support nested categories.
- Many-to-many item/category and item/tag relationships are supported.
- File IDs and metadata are stored without file bytes.
- Search projection fields match the approved MVP search scope.

### Task 2.2: Implement database connection and repositories

**Objective:** Provide a database boundary that keeps SQL out of handlers and services.

**Expected files:**

- `src/telegram_library/infrastructure/database/connection.py`
- `src/telegram_library/infrastructure/database/repositories/`
- `src/telegram_library/application/policies.py`

**Acceptance criteria:**

- Connections are configured from environment variables.
- Repository methods require an owner Telegram user ID for owned data.
- Transactions are used for multi-table save and organization operations.
- Database errors are converted into safe application errors.
- The selected migration and database-access tools are documented.

### Task 2.3: Add database isolation protection

**Objective:** Prevent cross-user access at both application and database boundaries.

**Expected files:**

- Database migration/policy files
- `tests/integration/test_user_isolation.py`
- Repository tests under `tests/unit/`

**Acceptance criteria:**

- User A cannot read, search, update, delete, favorite, annotate, or resend User B's records.
- Item IDs and callback values cannot bypass owner filtering.
- Isolation tests cover direct IDs, search, categories, tags, notes, and favorites.
- Logs do not expose secrets or full personal content.

## Phase 3 - Telegram Application Shell

### Task 3.1: Configure aiogram and update routing

**Objective:** Establish the Telegram runtime and handler boundaries.

**Expected files:**

- `src/telegram_library/bot/handlers/`
- `src/telegram_library/bot/keyboards/`
- `src/telegram_library/bot/middleware.py`
- `src/telegram_library/bot/states.py`
- `src/telegram_library/infrastructure/telegram/adapter.py`

**Acceptance criteria:**

- The bot starts using configured settings.
- Handlers route commands, messages, media, and callbacks.
- Handlers call application services rather than repositories directly.
- `/cancel` exits any active multi-step flow.
- Burmese user-facing messages are separated from business logic.

### Task 3.2: Implement onboarding and help

**Objective:** Let any Telegram user start a private library.

**Expected files:**

- `bot/handlers/start.py`
- `application/services/onboarding.py`
- `localization/my/`
- `tests/unit/test_onboarding.py`

**Acceptance criteria:**

- `/start` creates a user once and reopens an existing user without duplication.
- The user receives Burmese guidance and the approved main menu.
- No user can initialize or load another user's library.
- `/help` describes the approved MVP functions.

## Phase 4 - Save and Retrieve Content

### Task 4.1: Implement Telegram content ingestion

**Objective:** Save supported forwarded or sent content to PostgreSQL while leaving files on Telegram.

**Expected files:**

- `bot/handlers/content.py`
- `application/services/ingestion.py`
- `domain/entities.py`
- `domain/enums.py`
- `infrastructure/telegram/adapter.py`
- `tests/unit/test_ingestion.py`
- `tests/integration/test_content_save.py`

**Acceptance criteria:**

- Documents, files, photos, videos, audio, voice messages, PDFs, URLs, and plain text are handled according to Telegram availability.
- Telegram file IDs, unique IDs, filenames, MIME types, sizes, captions, URLs, and message references are stored where available.
- Actual file bytes are not stored outside Telegram.
- Items without a selected category are assigned to the approved Inbox category.
- Protected or unsupported content produces a Burmese failure message.

### Task 4.2: Implement resend and item details

**Objective:** Retrieve saved content through Telegram.

**Expected files:**

- `application/services/retrieval.py`
- `bot/handlers/items.py`
- `tests/unit/test_retrieval.py`
- `tests/integration/test_resend.py`

**Acceptance criteria:**

- A user can retrieve media using the stored Telegram file ID.
- Plain text and URLs are returned in Telegram.
- Retrieval updates the approved recent-item timestamp.
- Filename/caption behavior follows the approved decision.
- Telegram resend failures produce a safe Burmese error.
- Cross-user retrieval is impossible.

### Task 4.3: Add ingestion retry and idempotency handling

**Objective:** Prevent duplicate records from Telegram delivery retries and provide safe failure recovery.

**Expected files:**

- `application/services/ingestion.py`
- `infrastructure/database/repositories/ingestion_events.py`
- `tests/integration/test_ingestion_retries.py`

**Acceptance criteria:**

- Repeated delivery of the same Telegram update does not create duplicate items.
- The approved duplicate-file policy is enforced.
- Failed ingestion is recorded with a safe error category.
- Retry behavior does not duplicate assets, categories, or search projections.

## Phase 5 - Organization Features

### Task 5.1: Implement categories and nested subcategories

**Objective:** Support user-owned category trees and item assignment.

**Expected files:**

- `application/services/categories.py`
- `bot/handlers/categories.py`
- `bot/keyboards/categories.py`
- `tests/unit/test_categories.py`
- `tests/integration/test_category_isolation.py`

**Acceptance criteria:**

- Users can create, rename, browse, and delete approved categories.
- Nested categories are supported without a product-defined depth limit.
- Parent and child categories always belong to the same user.
- Category deletion follows the approved reassignment behavior.
- An item can belong to multiple categories.

### Task 5.2: Implement tags

**Objective:** Add user-owned labels for flexible organization.

**Expected files:**

- `application/services/tags.py`
- `bot/handlers/tags.py`
- `tests/unit/test_tags.py`

**Acceptance criteria:**

- Users can add, rename, remove, and assign tags.
- Tag names are unique per user according to the approved normalization rule.
- Tags from another user cannot be assigned or displayed.

## Phase 6 - Notes, Favorites, and Recent Items

### Task 6.1: Implement notes

**Objective:** Allow multiple notes per item.

**Expected files:**

- `application/services/notes.py`
- `bot/handlers/notes.py`
- `tests/unit/test_notes.py`

**Acceptance criteria:**

- Users can add, list, edit, and delete multiple notes on their items.
- Notes are owner-scoped and item-scoped.
- Approved note content is included in the search projection.

### Task 6.2: Implement favorites

**Objective:** Let users mark and list favorite items.

**Expected files:**

- `application/services/favorites.py`
- `bot/handlers/favorites.py`
- `tests/unit/test_favorites.py`

**Acceptance criteria:**

- Users can favorite and unfavorite an item.
- Favorite listing is paginated and owner-scoped.
- An item cannot have duplicate favorite records.

### Task 6.3: Implement recent items

**Objective:** Provide the approved recent-item view.

**Expected files:**

- `application/services/recent.py`
- `bot/handlers/recent.py`
- `tests/unit/test_recent.py`

**Acceptance criteria:**

- Recent ordering follows last accessed/retrieved time.
- Results are paginated and owner-scoped.
- Missing or failed retrievals do not corrupt recent ordering.

## Phase 7 - Search

### Task 7.1: Implement owner-scoped metadata search

**Objective:** Search approved MVP fields without PDF/image extraction or AI.

**Expected files:**

- `application/services/search.py`
- `bot/handlers/search.py`
- `infrastructure/database/repositories/search.py`
- `tests/unit/test_search.py`
- `tests/integration/test_search_isolation.py`

**Acceptance criteria:**

- Search supports the approved fields: filename, caption, URL, plain text, notes, categories, and tags.
- Search returns only the requesting user's items.
- Results support pagination and item retrieval.
- Empty queries, long queries, and no-result queries produce clear Burmese responses.
- PDF/image internal text is not searched in the MVP.

### Task 7.2: Maintain the search projection

**Objective:** Keep `item_search` synchronized with item organization and notes.

**Expected files:**

- `application/services/search_projection.py`
- Relevant repositories and transaction services
- `tests/integration/test_search_projection.py`

**Acceptance criteria:**

- New items appear in search after save.
- Category, tag, and note changes update search content.
- Deleted or inaccessible records do not appear in results.
- Projection updates are transactionally safe or recoverable.

## Phase 8 - MVP Hardening and Verification

### Task 8.1: Standardize errors, pagination, and Burmese UX

**Objective:** Make all flows consistent and understandable in Telegram.

**Expected files:**

- `bot/keyboards/`
- `localization/my/`
- `domain/errors.py`
- `tests/unit/test_user_messages.py`

**Acceptance criteria:**

- Every multi-step flow supports cancel and back navigation where approved.
- Lists use consistent pagination.
- User-facing errors are Burmese and do not reveal internal details.
- Stale buttons and missing items are handled safely.

### Task 8.2: Complete integration and security testing

**Objective:** Validate the complete MVP against the PRD acceptance criteria.

**Expected files:**

- `tests/integration/`
- `tests/fixtures/`
- `README.md` test instructions

**Acceptance criteria:**

- Tests cover onboarding, save, resend, categories, subcategories, tags, notes, favorites, recent items, and search.
- Tests cover unsupported content and retry behavior.
- Cross-user access tests pass for every user-owned operation.
- `pytest`, `ruff`, and `mypy` pass.
- No AI, OCR, external storage, or backup is used by MVP tests.

## Phase 9 - Deployment Readiness

### Task 9.1: Prepare Vercel webhook deployment configuration

**Objective:** Make the approved MVP deployable on Vercel's serverless Python
Functions without adding product features.

**Expected files:**

- `api/telegram.py`
- `api/health.py`
- `vercel.json`
- `src/telegram_library/runtime.py`
- `src/telegram_library/infrastructure/database/fsm_storage.py`
- `src/telegram_library/infrastructure/database/migrations/0004_add_fsm_state_storage.sql`
- `.env.example`
- `README.md` deployment instructions

**Acceptance criteria:**

- Required environment variables are documented.
- Secrets are not committed.
- Telegram webhook updates are accepted through a Vercel Python Function.
- Webhook requests validate Telegram's secret header and return safe errors.
- Serverless requests finish deferred content ingestion before closing resources.
- FSM state is owner-scoped and persisted outside the function process.
- Health monitoring does not expose private data.
- Vercel function limits and local-polling fallback are documented.

### Task 9.2: Configure basic monitoring

**Objective:** Detect bot service availability failures.

**Expected files:**

- Vercel health-check endpoint/module
- Deployment and operations documentation

**Acceptance criteria:**

- The `/api/health` check verifies service availability without exposing secrets.
- UptimeRobot configuration steps are documented, not committed with credentials.
- Application logs avoid tokens and personal content.

## MVP Completion Gate

The MVP is ready for approval only when:

- All Phase 0 decisions are resolved.
- All MVP acceptance criteria in the PRD pass.
- User isolation tests pass.
- Supported content can be saved and resent through Telegram.
- Categories, nested subcategories, tags, notes, favorites, recent items, and search work end to end.
- No AI, OCR, vector search, external storage, or backup is required for operation.
- Deployment and rollback instructions are documented.

## Deferred AI and Processing Plan

These tasks must not start until the MVP is accepted and privacy/provider decisions are approved.

### Future Task A: Processing job infrastructure

**Objective:** Add durable asynchronous processing for document and media analysis.

**Expected files:** A future worker module, job repositories, migrations, and worker tests.

**Acceptance criteria:** Jobs are retryable, idempotent, observable, owner-scoped, and do not block Telegram handlers.

### Future Task B: PDF extraction and OCR

**Objective:** Extract searchable text from PDFs and images.

**Expected files:** Future extraction adapters, processing services, migrations, and representative-language tests.

**Acceptance criteria:** Extracted content is linked to the correct item and owner, failures are reported, and license/deployment requirements are approved.

### Future Task C: Embeddings and semantic search

**Objective:** Add related-file and semantic-search capabilities.

**Expected files:** Future embedding tables, repository/service modules, vector indexes, and evaluation tests.

**Acceptance criteria:** Vector queries are owner-scoped, model/version metadata is stored, and relevance is evaluated before release.

### Future Task D: AI summary and library Q&A

**Objective:** Add Smart Summary and Ask My Library after privacy approval.

**Expected files:** Future AI adapters, prompt/version records, processing jobs, citations, and safety tests.

**Acceptance criteria:** Provider retention and cost are approved, user data handling is documented, answers cite owner-scoped sources, and AI failures never expose another user's data.
