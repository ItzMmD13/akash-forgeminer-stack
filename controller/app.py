from __future__ import annotations
import asyncio
import hashlib
import json
import logging
import os
import sqlite3
import time
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException, Request
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("miner-controller")

DB_PATH = Path(os.getenv("DATABASE_PATH", "./data/miners.sqlite3"))
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
OFFLINE_AFTER = max(30, int(os.getenv("OFFLINE_AFTER_SECONDS", "75")))
MONITOR_INTERVAL = max(5, int(os.getenv("MONITOR_INTERVAL_SECONDS", "15")))
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
ADMIN_IDS = {int(x.strip()) for x in os.getenv("TELEGRAM_ADMIN_IDS", "").split(",") if x.strip().isdigit()}

SCHEMA = """
CREATE TABLE IF NOT EXISTS miners (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 name TEXT NOT NULL UNIQUE,
 token_hash TEXT NOT NULL UNIQUE,
 gpu_model TEXT,
 hostname TEXT,
 status TEXT NOT NULL DEFAULT 'OFFLINE',
 hashrate REAL,
 hashrate_unit TEXT DEFAULT 'H/s',
 uptime_seconds INTEGER,
 last_seen REAL,
 first_seen REAL,
 last_event TEXT
)
"""

@contextmanager
def db():
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute(SCHEMA)
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def get_miners(where="", params=()):
    with db() as c:
        return [dict(r) for r in c.execute("SELECT * FROM miners " + where + " ORDER BY name", params).fetchall()]

def fmt_rate(rate, unit="H/s"):
    if rate is None:
        return "نامشخص"
    n = float(rate)
    for suffix in ("H/s", "kH/s", "MH/s", "GH/s", "TH/s"):
        if n < 1000 or suffix == "TH/s":
            return f"{n:.2f} {suffix}"
        n /= 1000
    return f"{n:.2f} {unit}"

def fmt_age(seconds):
    if seconds is None:
        return "نامشخص"
    s = max(0, int(seconds))
    d, s = divmod(s, 86400)
    h, s = divmod(s, 3600)
    m, _ = divmod(s, 60)
    return f"{d}d {h}h {m}m" if d else f"{h}h {m}m"

def safe_text(v, limit=120):
    return str(v or "نامشخص").replace("<", "").replace(">", "")[:limit]

async def notify(text: str):
    bot = app.state.bot
    if not bot or not ADMIN_IDS:
        return
    for uid in ADMIN_IDS:
        try:
            await bot.send_message(chat_id=uid, text=text)
        except Exception:
            log.exception("Telegram notification failed for admin %s", uid)

def summary_text(rows):
    if not rows:
        return "هنوز هیچ ماینری ثبت نشده است."
    now = time.time()
    online = [r for r in rows if r["last_seen"] and now-r["last_seen"] <= OFFLINE_AFTER]
    offline = [r for r in rows if r not in online]
    mining = [r for r in online if r["status"] == "MINING" and (r["hashrate"] or 0) > 0]
    no_mining = [r for r in online if r["status"] == "NO MINING"]
    lines = [f"کل: {len(rows)} | آنلاین: {len(online)} | در حال استخراج: {len(mining)} | بدون استخراج: {len(no_mining)} | آفلاین: {len(offline)}"]
    total = sum(float(r["hashrate"] or 0) for r in mining)
    lines.append(f"مجموع نرخ گزارش‌شده: {fmt_rate(total)}")
    for r in rows:
        is_online = r["last_seen"] and now-r["last_seen"] <= OFFLINE_AFTER
        if not is_online:
            state = "🔴 OFFLINE"
        elif r["status"] == "NO MINING":
            state = "🟠 NO MINING"
        elif r["status"] == "MINING" and (r["hashrate"] or 0) > 0:
            state = "🟢 MINING"
        else:
            state = "🟡 " + safe_text(r["status"])
        rate = fmt_rate(r["hashrate"], r["hashrate_unit"]) if is_online else "—"
        lines.append(f"\n{r['name']} | {state}\nGPU: {safe_text(r['gpu_model'])}\nHashrate: {rate}")
    return "\n".join(lines)

async def admin(update: Update) -> bool:
    uid = update.effective_user.id if update.effective_user else 0
    if uid not in ADMIN_IDS:
        if update.message:
            await update.message.reply_text("اجازه دسترسی نداری.")
        return False
    return True

async def cmd_hs(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if await admin(update):
        await update.message.reply_text(summary_text(get_miners()), disable_web_page_preview=True)

async def cmd_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await admin(update): return
    rows = get_miners()
    now = time.time()
    on = sum(1 for r in rows if r["last_seen"] and now-r["last_seen"] <= OFFLINE_AFTER)
    await update.message.reply_text(f"آنلاین: {on}\nآفلاین: {len(rows)-on}\nکل ثبت‌شده: {len(rows)}")

async def cmd_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if await admin(update):
        rows = get_miners()
        await update.message.reply_text("\n".join(f"{r['name']} — {r['gpu_model'] or 'GPU نامشخص'}" for r in rows) or "لیست خالی است.")

async def cmd_info(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await admin(update): return
    if not context.args:
        await update.message.reply_text("استفاده: /info MINER-01"); return
    rows = get_miners("WHERE name=?", (context.args[0],))
    if not rows:
        await update.message.reply_text("این ماینر ثبت نشده است."); return
    r = rows[0]
    live = bool(r["last_seen"] and time.time()-r["last_seen"] <= OFFLINE_AFTER)
    await update.message.reply_text(
        f"نام: {r['name']}\nوضعیت: {'ONLINE' if live else 'OFFLINE'} / {r['status']}\n"
        f"GPU: {r['gpu_model'] or 'نامشخص'}\nHashrate: {fmt_rate(r['hashrate'], r['hashrate_unit'])}\n"
        f"Uptime: {fmt_age(r['uptime_seconds'])}\nآخرین ارتباط: {fmt_age(time.time()-r['last_seen']) if r['last_seen'] else 'هرگز'} قبل"
    )

async def cmd_filter(update: Update, context: ContextTypes.DEFAULT_TYPE, want_online: bool):
    if not await admin(update): return
    rows = get_miners()
    now = time.time()
    chosen = [r for r in rows if bool(r["last_seen"] and now-r["last_seen"] <= OFFLINE_AFTER) == want_online]
    await update.message.reply_text("\n".join(r["name"] for r in chosen) or ("موردی نیست."))

async def cmd_online(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await cmd_filter(update, context, True)

async def cmd_offline(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await cmd_filter(update, context, False)

async def cmd_uptime(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await admin(update): return
    rows = get_miners()
    await update.message.reply_text("\n".join(f"{r['name']}: {fmt_age(r['uptime_seconds'])} | {'ONLINE' if r['last_seen'] and time.time()-r['last_seen'] <= OFFLINE_AFTER else 'OFFLINE'}" for r in rows) or "لیست خالی است.")

async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if await admin(update):
        await update.message.reply_text(
            "/hs — نرخ هش و وضعیت همه\n/status — خلاصه آنلاین/آفلاین\n/list — فهرست ماینرها\n"
            "/info MINER-01 — جزئیات یک ماینر\n/online — ماینرهای آنلاین\n/offline — ماینرهای آفلاین\n"
            "/uptime — زمان فعالیت\n/help — راهنما"
        )

async def monitor_loop():
    while True:
        try:
            now = time.time()
            rows = get_miners()
            for r in rows:
                was_live = bool(r["last_seen"] and now-r["last_seen"] <= OFFLINE_AFTER)
                if was_live:
                    continue
                if r["status"] != "OFFLINE":
                    with db() as c:
                        c.execute("UPDATE miners SET status='OFFLINE' WHERE id=?", (r["id"],))
                    await notify(f"🔴 {r['name']} آفلاین شد.\nGPU: {safe_text(r['gpu_model'])}")
        except Exception:
            log.exception("Offline monitor failed")
        await asyncio.sleep(MONITOR_INTERVAL)

@asynccontextmanager
async def lifespan(api: FastAPI):
    with db() as c:
        c.execute(SCHEMA)
    bot_app = None
    if BOT_TOKEN:
        bot_app = Application.builder().token(BOT_TOKEN).build()
        for cmd, fn in [
            ("hs", cmd_hs), ("status", cmd_status), ("list", cmd_list), ("info", cmd_info),
            ("online", cmd_online), ("offline", cmd_offline), ("uptime", cmd_uptime), ("help", cmd_help)
        ]:
            bot_app.add_handler(CommandHandler(cmd, fn))
        await bot_app.initialize()
        await bot_app.start()
        if bot_app.updater:
            await bot_app.updater.start_polling(drop_pending_updates=True)
        api.state.bot = bot_app.bot
        log.info("Telegram bot polling started")
    else:
        api.state.bot = None
        log.warning("TELEGRAM_BOT_TOKEN is empty; API works but Telegram bot is disabled")
    task = asyncio.create_task(monitor_loop())
    yield
    task.cancel()
    if bot_app:
        if bot_app.updater:
            await bot_app.updater.stop()
        await bot_app.stop()
        await bot_app.shutdown()

app = FastAPI(title="Akash ForgeMiner Controller", lifespan=lifespan)

@app.get("/health")
async def health():
    return {"ok": True, "service": "miner-controller"}

@app.post("/api/v1/report")
async def report(request: Request, authorization: str | None = Header(default=None)):
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Missing bearer token")
    token = authorization[7:].strip()
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    try:
        payload: dict[str, Any] = await request.json()
    except Exception:
        raise HTTPException(400, "Invalid JSON")
    name = str(payload.get("miner", "")).strip()
    if not name:
        raise HTTPException(400, "Missing miner name")
    with db() as c:
        row = c.execute("SELECT * FROM miners WHERE token_hash=?", (token_hash,)).fetchone()
        if not row:
            raise HTTPException(401, "Invalid deployment token")
        if row["name"] != name:
            raise HTTPException(403, "Token is not registered for this miner name")
        now = time.time()
        event = str(payload.get("event", "heartbeat"))[:40]
        incoming = str(payload.get("status", "UNKNOWN"))[:32]
        old_status = row["status"]
        previous_seen = row["last_seen"]
        was_stale = previous_seen is None or now - previous_seen > OFFLINE_AFTER
        gpu = str(payload.get("gpu_model", ""))[:160] or row["gpu_model"]
        rate = payload.get("hashrate")
        try:
            rate = max(0.0, float(rate)) if rate is not None else None
        except (TypeError, ValueError):
            rate = None
        unit = str(payload.get("hashrate_unit", "H/s"))[:12]
        uptime = payload.get("uptime_seconds")
        try: uptime = max(0, int(uptime)) if uptime is not None else None
        except (TypeError, ValueError): uptime = None
        # Do not call API failures or unknown readings zero-hashrate.
        status = incoming if incoming in {"STARTING", "MINING", "NO MINING", "API_UNAVAILABLE", "UNKNOWN", "RESTARTING"} else "UNKNOWN"
        c.execute("""UPDATE miners SET gpu_model=?, hostname=?, status=?, hashrate=?, hashrate_unit=?,
                     uptime_seconds=?, last_seen=?, first_seen=COALESCE(first_seen,?), last_event=? WHERE id=?""",
                  (gpu, str(payload.get("hostname", ""))[:128], status, rate, unit, uptime, now, now, event, row["id"]))
    # Notify only meaningful transitions; routine heartbeats do not send messages.
    if was_stale and previous_seen is not None and event != "starting":
        await notify(f"🟢 {name} دوباره به کنترلر وصل شد.\\nGPU: {safe_text(gpu)}")
    if event == "starting":
        await notify(f"🔄 {name} به کنترلر وصل شد / ماینر در حال راه‌اندازی است.\nGPU: {safe_text(gpu)}")
    elif event == "process_exit":
        await notify(f"⚠️ ماینر {name} متوقف شد و قرار است مجدداً اجرا شود.\nGPU: {safe_text(gpu)}")
    elif status != old_status and status in {"MINING", "NO MINING", "API_UNAVAILABLE"}:
        label = {"MINING":"استخراج شروع شد", "NO MINING":"ماینر آنلاین است اما هش‌ریت صفر است", "API_UNAVAILABLE":"API ماینر در دسترس نیست"}[status]
        await notify(f"📣 {name}: {label}\nGPU: {safe_text(gpu)}\nHashrate: {fmt_rate(rate, unit)}")
    return {"ok": True}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host=os.getenv("HOST", "0.0.0.0"), port=int(os.getenv("PORT", "8080")), reload=False)
