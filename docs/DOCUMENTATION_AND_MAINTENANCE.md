# Documentation & Maintenance

This is the operational handoff for the Telegram Personal Digital Library
MVP. It complements the product, architecture, implementation, progress, and
database documents; it does not replace them.

## Current product boundary

- Telegram is the only user interface.
- Users can save supported Telegram content, browse folders, use categories and
  tags, add notes and favorites, view recent items, search approved metadata,
  and resend their own saved content.
- Telegram remains the file host. PostgreSQL stores Telegram file IDs,
  references, metadata, organization data, and search projections.
- Every user-owned read, write, callback, FSM state, repository query, and
  database row is scoped to the Telegram user ID. PostgreSQL RLS is defense in
  depth.
- AI, OCR, extracted PDF/image text, vector search, external object storage,
  and application-managed backups are outside the MVP boundary.

The authoritative design and status records are:

| Purpose | Document |
|---|---|
| Product decisions and acceptance criteria | [`PRD.md`](PRD.md) |
| Runtime and security architecture | [`Architecture.md`](Architecture.md) |
| Task plan and completion gate | [`IMPLEMENTATION_PLAN.md`](IMPLEMENTATION_PLAN.md) |
| Implemented work and verification history | [`PROGRESS.md`](PROGRESS.md) |
| Schema contract | [`DATABASE_SCHEMA.md`](DATABASE_SCHEMA.md) |
| Database access and isolation boundary | [`DATABASE_ACCESS.md`](DATABASE_ACCESS.md) |
| Ordered SQL migration notes | [`../src/telegram_library/infrastructure/database/migrations/README.md`](../src/telegram_library/infrastructure/database/migrations/README.md) |

When behavior changes, update the smallest relevant source-of-truth document
and add the verification result to `PROGRESS.md`. Update this runbook when the
change affects operation, deployment, security, or maintenance.

## Configuration and secret handling

Required settings are documented in [`.env.example`](../.env.example):

| Setting | Use | Required |
|---|---|---:|
| `TELEGRAM_BOT_TOKEN` | BotFather token | Yes |
| `DATABASE_URL` | PostgreSQL/Neon connection URL | Yes |
| `TELEGRAM_WEBHOOK_SECRET` | Telegram webhook header validation | Hosted webhook |
| `DATABASE_ECHO` | SQLAlchemy debug logging | No; `false` |
| `DATABASE_POOL_SIZE` | Database pool size | No; `5` locally |
| `DATABASE_MAX_OVERFLOW` | Pool overflow limit | No; `10` locally |
| `APP_ENV` | Runtime environment label | No; `development` |
| `LOG_LEVEL` | Application log level | No; `INFO` |
| `PORT` | Local polling health server port | No; `8080` |
| `HEALTH_HOST` | Local health server bind host | No; `127.0.0.1` |

Rules:

1. Keep real values in local `.env` or the hosting provider's secret store.
2. Never commit, paste, or print bot tokens, database URLs, webhook secrets,
   message contents, or unnecessary personal metadata.
3. Use `DATABASE_POOL_SIZE=1` and `DATABASE_MAX_OVERFLOW=0` for the documented
   Vercel Hobby deployment unless the hosting plan and database capacity are
   deliberately changed.
4. If a secret is exposed, rotate it immediately: rotate the bot token in
   BotFather, replace the webhook secret in Vercel and Telegram, or rotate the
   database credential in Neon and the hosting environment.

## Local development and verification

From the repository root on Windows PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
# Fill .env privately, then apply the database migrations.
.venv\Scripts\python.exe -m telegram_library
```

The local runtime uses polling and exposes a private-data-free health endpoint
at `http://127.0.0.1:8080/healthz` by default. Do not run local polling while
the same bot token is configured for a Telegram webhook.

Run the normal quality gate before every release:

```powershell
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\ruff.exe check .
.venv\Scripts\ruff.exe format --check src tests
.venv\Scripts\mypy.exe src
.venv\Scripts\python.exe -m compileall -q src
.venv\Scripts\python.exe -m pip check
```

The default suite does not need Telegram or PostgreSQL. Live integration tests
are opt-in and require a disposable migrated database:

```powershell
$env:RUN_DATABASE_INTEGRATION = "1"
$env:DATABASE_URL = "<private PostgreSQL test URL>"
.venv\Scripts\python.exe -m pytest -m integration -q
Remove-Item Env:RUN_DATABASE_INTEGRATION
Remove-Item Env:DATABASE_URL
```

Integration fixtures use synthetic users and clean up their rows. Keep the
cross-user isolation tests enabled for every feature touching user-owned data.

## Database maintenance

The SQL files in
`src/telegram_library/infrastructure/database/migrations/` are the ordered
schema contract:

1. `0001_initial_schema.sql` creates the core schema and search projection.
2. `0002_enable_owner_rls.sql` enables and forces owner-scoped RLS.
3. `0003_add_pdf_content_kind.sql` permits PDF items on upgraded databases.
4. `0004_add_fsm_state_storage.sql` provides PostgreSQL-backed FSM state for
   serverless webhook instances.
5. `0005_add_media_collections.sql` groups Telegram albums under one library
   item and stores only Telegram file IDs and message references.

For a new database, apply all migrations in order. For an existing database,
apply any missing migrations in order before deploying application code that
depends on them. Use the Neon SQL Editor or another controlled PostgreSQL
client; never edit an already-applied migration to change production schema.
Create a new numbered forward migration instead.

After a migration:

- Run the structural and application tests.
- Run the live integration suite against a disposable or approved test
  database.
- Confirm RLS is enabled and forced on every tenant table.
- Confirm the application can save, retrieve, search, and complete a guided
  FSM flow.
- Record the migration and verification in `PROGRESS.md`.

The application stores references and metadata, not file bytes. Database
retention and provider-level backups are infrastructure responsibilities; do
not describe them as application backups unless an approved backup process is
actually added.

## Vercel webhook operations

The supported hosted path is Vercel's Python Functions:

- `https://<production-domain>/api/telegram` receives Telegram webhook POSTs.
- `https://<production-domain>/api/health` returns only `ok` with HTTP 200.
- `vercel.json` limits the webhook function to the documented 60-second
  duration.
- FSM state is stored in PostgreSQL so cold starts do not lose multi-step
  category, tag, note, or search flows.
- Warm Vercel workers reuse the asyncio runner, Bot session, Dispatcher, and
  database pool. `/start` sends the guide and menu before waiting for the
  onboarding write, so the first visible response does not wait for Neon.
- Inline-button handlers acknowledge callback queries before database work.
  A stale or unchanged Telegram edit is treated as a handled callback with
  HTTP 200 so Telegram does not retry it as a webhook failure.

Release sequence:

1. Run the local quality gate and inspect `git diff` for secrets.
2. Apply required database migrations before sending traffic to new code.
3. Deploy from the intended Git commit with Production environment variables.
4. Verify `/api/health` returns HTTP 200 and `ok`.
5. Verify Telegram `getWebhookInfo` points to the production `/api/telegram`
   URL and has no new error.
6. Send `/start`, save one supported item, retrieve it, and exercise one
   multi-step flow.
7. Record the deployment and result in `PROGRESS.md` when the operational
   behavior or deployment configuration changed.

To return to local polling, delete the Telegram webhook first, then start the
local process. Never run polling and webhook delivery for the same token at the
same time. The exact PowerShell commands are maintained in [`README.md`](../README.md).

## Monitoring and incident response

Configure an uptime check against `/api/health`; credentials must not be put in
the repository. The local `/healthz` endpoint is for a polling process and is
not a public production check. A GET to `/api/telegram` is expected to return
405; Telegram updates must use the protected POST endpoint.

Use this order when the bot appears unavailable:

1. Check the health endpoint and the Vercel deployment status.
2. Check Vercel function logs for the error type and timing. Logs must remain
   redacted and must not be expanded with message or credential contents.
3. Check Telegram `getWebhookInfo` for the webhook URL, pending updates, and
   the latest delivery error.
4. Check `DATABASE_URL`, connection capacity, and whether all required
   migrations are applied.
5. Reproduce with a synthetic test user and run the smallest relevant test
   before changing production data.

Common symptoms:

| Symptom | First checks |
|---|---|
| HTTP 403 from webhook | `TELEGRAM_WEBHOOK_SECRET` matches the Telegram `setWebhook` secret and Production environment. |
| HTTP 500 from webhook | Vercel logs, database connectivity, migration state, and the safe application error type. |
| `TelegramNetworkError` from webhook | The function logs the redacted client reason and retries the Telegram API update once; repeated failure returns 500 so Telegram can redeliver it. |
| `TelegramBadRequest` from a screen button | Reopen the current folder/item screen if the button is old; verify the log reason. Stale callback failures return HTTP 200 and are not retried. |
| Bot replies but guided flow resets | `fsm_states` exists, `0004` is applied, and its RLS policy is active. |
| Search or organization data is missing | Owner ID, transaction commit, projection refresh, and RLS context. |
| Local bot cannot start | Required variables, migration state, and whether a webhook is still active. |

For an application regression, redeploy the last known-good commit. Do not
blindly reverse a database migration; if the new code has written data under a
new schema, use a forward-compatible fix or an approved recovery procedure.

## Response-speed behavior

The user-visible response has two parts:

1. Telegram callback acknowledgement: an inline screen button is acknowledged
   before database work so the button spinner can stop quickly.
2. Screen content: the folder, item, search, or type result still requires a
   Telegram API call and, for owner-scoped data, a PostgreSQL query.

The implementation reuses warm serverless resources and sends the `/start`
menu before onboarding persistence. An exact end-to-end `0.2` second guarantee
is not possible because Telegram network time, Vercel cold starts, and Neon
latency are external dependencies. A cold first request can still be slower;
subsequent requests in the same warm worker should avoid the previous repeated
runtime and connection setup cost.

Inline buttons now use the callback acknowledgement itself as the immediate
`⏳ ဖွင့်နေပါတယ်...` toast, then update the existing screen once the result is
ready. This removes the extra loading-message send/edit pair from screen
navigation and keeps the button response visible immediately. Reply-keyboard
pages still show the loading message before their database query.

When checking timing, use a new `/start`, then press one inline folder/type
button. Compare the Vercel request duration and confirm that no new 500 or
`TelegramBadRequest` entry appears. Do not repeatedly press an old button;
open the current screen again after a deployment or a stale-message error.

## Grouped Telegram content

Telegram albums and forwarded media groups carry a `media_group_id`. The bot
stores all messages from that group under one `📦` collection item, keeps the
Telegram file IDs and message references, and resends the collection's media
and saved text together. The folder and search views show it as one item rather
than repeating one row per asset.

Telegram does not provide one shared batch identifier for arbitrary separately
sent text, links, and messages. Those messages remain separate items unless
Telegram itself delivers them as a media group; guessing based on timing would
silently merge unrelated user content.

Collection writes are concurrency-safe. Each media-group row is created with
an atomic owner/chat/group conflict guard, and each Telegram file reference is
idempotent within its collection. Apply migration `0006_dedupe_collection_assets.sql`
to remove duplicates created by older deployments and enforce the asset guard.
When a collection is reopened, the first returned media includes a summary such
as `📦 Collection — 🖼️ Photo × 2 · 🎬 Video × 1`, followed by every stored asset.

## Security and ownership invariants

Any change to handlers, services, repositories, callbacks, FSM storage, or SQL
must preserve all of the following:

- The authenticated Telegram user ID is required for every owned operation.
- Direct UUIDs and callback payloads are checked against that owner before use.
- Composite foreign keys prevent cross-owner relationships.
- RLS remains enabled and forced on tenant tables.
- Search projections, favorites, recent items, notes, and FSM state are owner
  scoped just like primary items.
- User-facing errors are safe Burmese messages and do not reveal SQL,
  credentials, or another user's data.

Every new user-owned feature needs success, validation failure, retry or
idempotency where applicable, and User A/User B isolation tests. Keep Telegram
handlers thin; business rules belong in services and database access belongs
behind repositories.

## Documentation and release checklist

Before merging or deploying a change:

- [ ] The relevant source-of-truth document is updated.
- [ ] New configuration names are added to `.env.example` without real values.
- [ ] Schema changes have a new ordered migration and migration notes.
- [ ] Unit and integration/isolation tests cover the changed behavior.
- [ ] `pytest`, Ruff, format, mypy, compile, and dependency checks pass.
- [ ] Production deployment and webhook/health checks are complete when the
      change affects hosted runtime behavior.
- [ ] No secret, private Telegram content, database URL, or local artifact is
      included in the diff.
- [ ] `PROGRESS.md` records the implementation and verification result.

Use focused imperative commit subjects such as `Add category service` or
`Fix user isolation query`. Keep future AI, OCR, vector search, external
storage, and processing-worker work outside this MVP document until privacy,
cost, and infrastructure decisions are explicitly approved.
