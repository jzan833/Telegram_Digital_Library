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

## Deploy to Render

The repository includes `render.yaml` for one Render Web Service on the free
plan. The service keeps the current Telegram long-polling transport and also
opens a private-data-free HTTP liveness endpoint at `/healthz` for Render
health checks. `PORT` is supplied by Render; `HEALTH_HOST=0.0.0.0` is set by
the Blueprint so the service can receive the health check.

Before deploying:

1. Push the repository to GitHub and create a Render Blueprint from it, or
   create a Python Web Service using the commands in `render.yaml`.
2. Set `TELEGRAM_BOT_TOKEN` and `DATABASE_URL` as secret environment values in
   Render. Do not put either value in `render.yaml`, Git, or chat messages.
3. Apply the SQL migrations in
   `src/telegram_library/infrastructure/database/migrations/` to the Neon
   database before starting the bot.
4. Stop any local process polling the same bot token. Telegram allows only one
   active long-polling process for a token.
5. Deploy, open `https://<your-service>.onrender.com/healthz`, and confirm it
   returns `ok`. Then send `/start` to the bot.

The health endpoint is a liveness check only: it does not query PostgreSQL,
return Telegram data, or reveal configuration. UptimeRobot setup is deferred
to Task 9.2 and must use `/healthz` without committing monitoring credentials.

Free hosting may restart or sleep the service, has limited CPU/memory, and
does not provide durable local file storage. The bot stores files on Telegram,
so the service must not write library files to disk. Keep one Render instance
for long polling; multiple instances cause Telegram update conflicts. If the
free plan is insufficient, first reduce MVP workload/scope or use the local
polling fallback before considering paid hosting.
