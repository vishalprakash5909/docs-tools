# Setup guide: Docs Tools (helpers for Paperless-ngx)

## 1. Prerequisites
- Docker with Compose v2 (OrbStack on macOS recommended, or Docker Desktop), git.
- A data drive or folder; this guide calls it `<DRIVE>` (set `VOL1=<DRIVE>` in `.env`).
- On macOS use the real path (for example `/Volumes/Expansion`) in bind mounts, not a symlink alias that exists only on the host.

## Home-server layout

These apps are designed for a single always-on home server (Docker via OrbStack or Docker Desktop, Cloudflare tunnel in front). Each app lives at `<DRIVE>/apps/<port>-<name>/` and all its persistent data is bind-mounted from the drive (`${VOL1}` in `.env`). Ports bind to `127.0.0.1` only; the tunnel is the way in.

## 2. Get the code
```bash
git clone https://github.com/vishalprakash5909/docs-tools.git <DRIVE>/apps/8305-docs-tools
cd <DRIVE>/apps/8305-docs-tools
```

## 3. Install dependencies
`pip install fastapi 'uvicorn[standard]' python-multipart requests pillow img2pdf 'pyjwt[crypto]'` (Docker does it for you).

## 4. Configure
```bash
cp .env.example .env
```
Edit `.env` (it is git-ignored). Settings: PAPERLESS_URL, DOCS_PUBLIC_URL, SMTP_USER, TZ; secrets ADMIN_BOOT_PASSWORD, SMTP_PASSWORD, TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_ID (injected, never in `.env`).

## 5. Database / state
No database of its own: documents and tags live in Paperless-ngx (via its REST API). Small JSON state files under `/data`. No migrations.

Setup: Needs a running Paperless-ngx (see the family-docs repo) and its API URL in `PAPERLESS_URL`.

## 6. Run
```bash
docker compose up -d --build
docker compose ps
curl -s http://127.0.0.1:8305/health
```

## 7. Test
Manual: upload two photos on the Quick upload page and check one PDF appears in Paperless.

## 8. Put it on the internet (optional)
Bind stays on `127.0.0.1:8305`. Add a Cloudflare tunnel route to `http://localhost:8305` and protect it with Cloudflare Access (login) before sharing. Never publish a private app without a login in front.

## Troubleshooting
- `docker compose logs -f` for the app's output.
- Container restarts on a blank `.env` value: compare with `.env.example`.
- Port already in use: pick another port and update `PORT` plus the compose folder name.
