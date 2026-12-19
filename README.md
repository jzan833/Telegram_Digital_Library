# Telegram Personal Digital Library

Telegram-only personal library bot. Users save Telegram content, organize it
with categories and tags, add notes and favorites, search metadata, and resend
their own saved items. Files stay on Telegram; PostgreSQL stores Telegram file
IDs and metadata only.

## Local checks

From the repository root, run:

```powershell
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\ruff.exe check .
.venv\Scripts\ruff.exe format --check src tests
.venv\Scripts\mypy.exe src
.venv\Scripts\python.exe -m compileall -q src
.venv\Scripts\python.exe -m pip check
```

The normal test run does not require Telegram or PostgreSQL. Live database
tests are marked `integration` and skip safely unless both
`RUN_DATABASE_INTEGRATION=1` and `DATABASE_URL` are set in the current shell.
Never print, commit, or paste the database URL or bot token.

## Live PostgreSQL integration tests

Apply the migration SQL files in
`src/telegram_library/infrastructure/database/migrations/` to a disposable
PostgreSQL/Neon test database first. Then set the two environment variables in
a private PowerShell session and run:

```powershell
$env:RUN_DATABASE_INTEGRATION = "1"
$env:DATABASE_URL = "<private PostgreSQL test URL>"
.venv\Scripts\python.exe -m pytest -m integration -q
Remove-Item Env:RUN_DATABASE_INTEGRATION
Remove-Item Env:DATABASE_URL
```

The integration suite uses synthetic Telegram users and deletes their rows in
`finally` cleanup blocks. It covers onboarding, save, resend, nested
categories, tags, notes, favorites, recent items, search, unsupported content,
retry recovery, and cross-user access denial.

## Run the bot locally

Copy `.env.example` to `.env`, fill in the local values privately, apply the
migrations, and run:

```powershell
.venv\Scripts\python.exe -m telegram_library
```

The MVP intentionally does not use AI, OCR, external file storage, or backup
services. Telegram remains the file host and PostgreSQL remains the metadata
store.

## Deploy to Vercel

Vercel uses serverless Python Functions, so this deployment uses Telegram's
HTTPS webhook transport instead of the local long-polling process. The webhook
is `api/telegram.py`, the private-data-free liveness endpoint is
`api/health.py`, and `vercel.json` limits the Telegram function to the Hobby
plan's supported maximum duration.

Vercel deployment steps:

1. Push this repository to GitHub. Do not commit `.env`, bot tokens, database
   URLs, or webhook secrets.
2. In Vercel, choose **Add New → Project**, import the GitHub repository, and
   deploy from the repository root. Vercel automatically detects the root
   `api/` Python Functions.
3. In **Project Settings → Environment Variables**, add these values for
   **Production**:

   - `TELEGRAM_BOT_TOKEN` — the BotFather token.
   - `DATABASE_URL` — the pooled Neon/PostgreSQL connection URL.
   - `TELEGRAM_WEBHOOK_SECRET` — a private random value containing only letters,
     numbers, `_`, or `-`.
   - `DATABASE_POOL_SIZE=1`
   - `DATABASE_MAX_OVERFLOW=0`
   - `APP_ENV=production`

   `TELEGRAM_WEBHOOK_SECRET` must be exactly the same private value in local
   `.env`, Vercel Production Environment Variables, and the `setWebhook`
   request. If these differ, the endpoint correctly returns `403 Forbidden`.

4. Apply migrations `0001`, `0002`, `0003`, `0004`, and `0005` from
   `src/telegram_library/infrastructure/database/migrations/` to the database.
   Migration `0004` is required for persistent category/search/tag/note flow
   state on serverless instances. Migration `0005` is required for grouped
   Telegram album saves.
5. Deploy the Vercel project and copy its production URL, for example:
   `https://your-project.vercel.app`.
6. Stop every local process polling this bot token, then set the Telegram
   webhook from a private PowerShell session:

   ```powershell
   $webhookUrl = "https://your-project.vercel.app/api/telegram"
   Invoke-RestMethod `
     -Method Post `
     -Uri ("https://api.telegram.org/bot{0}/setWebhook" -f $env:TELEGRAM_BOT_TOKEN) `
     -ContentType "application/x-www-form-urlencoded" `
     -Body @{ url = $webhookUrl; secret_token = $env:TELEGRAM_WEBHOOK_SECRET }
   ```

7. Verify the deployment:

   ```powershell
   Invoke-WebRequest "https://your-project.vercel.app/api/health"
   Invoke-RestMethod `
     ("https://api.telegram.org/bot{0}/getWebhookInfo" -f $env:TELEGRAM_BOT_TOKEN)
   ```

   The health response must be `ok`, and `getWebhookInfo` must show the Vercel
   `/api/telegram` URL without a recent error. Then send `/start` in Telegram.

If `getWebhookInfo` reports `401` or `403`, first check that the webhook URL is
the production URL, not a preview URL with a random suffix, and then redeploy
after correcting `TELEGRAM_WEBHOOK_SECRET` in the Vercel **Production**
environment. The webhook handler intentionally rejects missing or mismatched
secret headers.

To return to local polling, remove the webhook first:

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri ("https://api.telegram.org/bot{0}/deleteWebhook" -f $env:TELEGRAM_BOT_TOKEN) `
  -Body @{ drop_pending_updates = $false }
```

Vercel Functions are request-based and can cold-start or time out. The bot
stores Telegram file IDs and metadata in PostgreSQL while file bytes remain on
Telegram; no local disk is required. The webhook secret prevents arbitrary
HTTP callers from submitting Telegram updates. Vercel webhook is the supported
hosted deployment path.
