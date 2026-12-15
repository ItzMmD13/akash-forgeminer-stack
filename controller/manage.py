#!/usr/bin/env python3
"""Register deployment credentials locally on the controller VPS."""
import argparse
import hashlib
import secrets
import sqlite3
from pathlib import Path
from dotenv import load_dotenv
import os

load_dotenv()
DB = Path(os.getenv("DATABASE_PATH", "./data/miners.sqlite3"))
DB.parent.mkdir(parents=True, exist_ok=True)

def init_db(conn):
    conn.execute("""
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
    )""")
    conn.commit()

p = argparse.ArgumentParser()
sub = p.add_subparsers(dest="command", required=True)
add = sub.add_parser("add-miner", help="Create a unique deployment token")
add.add_argument("--name", required=True, help="Unique worker name, e.g. MINER-01")
args = p.parse_args()

if args.command == "add-miner":
    name = args.name.strip()
    if not name or len(name) > 64:
        raise SystemExit("Name must contain 1-64 characters.")
    token = secrets.token_urlsafe(32)
    digest = hashlib.sha256(token.encode()).hexdigest()
    with sqlite3.connect(DB) as conn:
        init_db(conn)
        try:
            conn.execute("INSERT INTO miners(name, token_hash, status) VALUES (?, ?, 'OFFLINE')", (name, digest))
            conn.commit()
        except sqlite3.IntegrityError:
            raise SystemExit(f"{name} already exists. Names must be unique.")
    print("\nMiner registered successfully.")
    print(f"MINER={name}")
    print(f"AGENT_TOKEN={token}")
    print("\nCopy AGENT_TOKEN into this deployment's Akash environment. This token is shown only once; store it securely.\n")
