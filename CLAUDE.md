# CLAUDE.md: Docs Tools (helpers for Paperless-ngx)

Guidance for Claude (or any AI/code assistant) working in this repo.

## What this is
Small FastAPI companion for the Family Docs archive: quick phone upload (photos to one PDF), emergency sheets, reminders and email sharing.

## Stack and layout
Python 3.13, FastAPI + Uvicorn, Pillow, img2pdf, PyJWT, requests. Docker image built from `src/Dockerfile`.
- `compose.yaml` runs it (port 8305, bound to 127.0.0.1). `src/` holds the code. `docs/` holds guides (PDFs, plans).
- `.env.example` lists every setting; the real `.env` is git-ignored.

## Commands
- Run: `docker compose up -d --build`
- Health: `http://127.0.0.1:8305/health`
- Tests: Manual: upload two photos on the Quick upload page and check one PDF appears in Paperless.
- Install: `pip install fastapi 'uvicorn[standard]' python-multipart requests pillow img2pdf 'pyjwt[crypto]'` (Docker does it for you).

## Data and database
No database of its own: documents and tags live in Paperless-ngx (via its REST API). Small JSON state files under `/data`. No migrations.

## Rules (this repo is public or may become public)
1. Never commit secrets, tokens, `.env`, databases, dumps, media, personal documents, real emails or phone numbers. Use `example.com` placeholders.
2. Secrets are injected at runtime from a vault or the shell; never echo, log or hard-code them.
3. Keep ports bound to `127.0.0.1`; public access goes through a tunnel with a login (Cloudflare Access).
4. Docker bind mounts use the real drive path via `${VOL1}`.
5. When you change behaviour, update this file, `README.md`, `docs/SETUP.md` and `.env.example` in the same change.
6. Run a secret scan (for example `gitleaks git --staged`) before every commit.

