# Windows VPS controller + Telegram bot

This service receives outbound HTTPS heartbeats from Akash deployments and provides an admin-only Telegram bot. It does not expose a restart command. Miner credentials are stored as SHA-256 hashes in SQLite; the plaintext token is printed once by the registration script.

## 1) Install on the Windows Server VPS

Install Python 3.11+ and open PowerShell in this folder:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env
```

Set `TELEGRAM_BOT_TOKEN` from BotFather and `TELEGRAM_ADMIN_IDS` to your numeric Telegram user ID. Keep the real `.env` private. Do not upload it to GitHub.

## 2) Register each Akash deployment

Run once per miner name:

```powershell
python manage.py add-miner --name MINER-01
```

Copy the one-time `AGENT_TOKEN` output. In that deployment's Akash environment set:
- `MINER=MINER-01`
- `AGENT_TOKEN=<the generated token>`
- `CONTROLLER_URL=https://YOUR_PUBLIC_HTTPS_HOST`

Repeat with a different name and token for each deployment. Duplicate names are rejected.

## 3) Run the controller

```powershell
python app.py
```

Test locally at `http://127.0.0.1:8080/health`. Configure a reverse proxy or secure tunnel to expose this service over HTTPS (port 443) to Akash. Do not expose the SQLite file or the management script. The API endpoint is `POST /api/v1/report`.

For persistent operation, use Windows Task Scheduler (At startup, run `.venv\\Scripts\\python.exe app.py`, start in this directory) or a Windows service wrapper. Keep the VPS running.

## Telegram commands

`/hs`, `/status`, `/list`, `/info MINER-01`, `/offline`, `/online`, `/uptime`, `/help`.

Only Telegram IDs listed in `TELEGRAM_ADMIN_IDS` can use commands or receive alerts. No remote restart command is implemented.

## Status rules

- `MINING`: API returns a positive hash rate.
- `NO MINING`: API was read successfully and hash rate is exactly zero.
- `API_UNAVAILABLE` / `UNKNOWN`: cannot infer zero hash rate.
- `OFFLINE`: heartbeat absent for the configured timeout (default 75 seconds).

A heartbeat is expected every 15 seconds. Adjust `OFFLINE_AFTER_SECONDS` only if the network is unstable.
