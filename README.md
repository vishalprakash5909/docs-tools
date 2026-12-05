# Docs Tools (helpers for Paperless-ngx)

Small FastAPI companion for the Family Docs archive: quick phone upload (photos to one PDF), emergency sheets, reminders and email sharing.

- **Port:** 8305 (localhost only) &nbsp; **Health:** `http://127.0.0.1:8305/health`
- **Stack:** Python 3.13, FastAPI + Uvicorn, Pillow, img2pdf, PyJWT, requests. Docker image built from `src/Dockerfile`.

## Quick start

```bash
git clone https://github.com/vishalprakash5909/docs-tools.git <DRIVE>/apps/8305-docs-tools
cd <DRIVE>/apps/8305-docs-tools
cp .env.example .env      # fill the placeholders (no secrets in this file)
docker compose up -d --build
```

Full steps, dependencies and database setup: [docs/SETUP.md](docs/SETUP.md).

## Configuration

PAPERLESS_URL, DOCS_PUBLIC_URL, SMTP_USER, TZ; secrets ADMIN_BOOT_PASSWORD, SMTP_PASSWORD, TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_ID (injected, never in `.env`).

Secrets are never stored in this repository. Inject them at start time from a vault or your shell environment.

## Database

No database of its own: documents and tags live in Paperless-ngx (via its REST API). Small JSON state files under `/data`. No migrations.

## Tests

Manual: upload two photos on the Quick upload page and check one PDF appears in Paperless.

## Using this repo with Claude

Open the folder in Claude Code. [CLAUDE.md](CLAUDE.md) tells it how the app is built, how to run and test it, and what it must never commit.

Detailed guide PDF(s) are in [`docs/`](docs/).


