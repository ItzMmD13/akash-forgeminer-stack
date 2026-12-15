#!/usr/bin/env python3
import json
import os
import signal
import subprocess
import threading
import time
import urllib.request
import urllib.error
import socket
import sys

MINER = os.getenv("MINER", "MINER-01").strip() or "MINER-01"
WALLET = "prl1pl70cmx8t4d9t5uw250f3g76dmv6sjkrdfkecwu72hjl0rwwcm00qfqur0c"
POOL = "prl.kryptex.network:7048"
ALGORITHM = "pearlhash"
API_URL = os.getenv("FORGE_API_URL", "http://127.0.0.1:7777/summary")
CONTROLLER_URL = os.getenv("CONTROLLER_URL", "").rstrip("/")
AGENT_TOKEN = os.getenv("AGENT_TOKEN", "")
REPORT_INTERVAL = max(5, int(os.getenv("REPORT_INTERVAL", "15")))
RESTART_DELAY = max(3, int(os.getenv("RESTART_DELAY", "10")))

proc = None
stopping = False
last_hashrate = 0.0
last_gpu = "Unknown GPU"
started_at = time.time()

def log(message):
    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] [{MINER}] {message}", flush=True)

def post_event(event, extra=None):
    if not CONTROLLER_URL:
        return
    body = {
        "miner": MINER,
        "event": event,
        "hostname": socket.gethostname(),
        "gpu_model": get_gpu_model(),
        "timestamp": int(time.time()),
    }
    if extra:
        body.update(extra)
    send_report(body)

def send_report(payload):
    if not CONTROLLER_URL:
        return
    data = json.dumps(payload).encode()
    req = urllib.request.Request(
        CONTROLLER_URL + "/api/v1/report",
        data=data,
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer " + AGENT_TOKEN,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as response:
            response.read()
    except Exception as exc:
        log(f"Controller report failed: {exc}")

def get_gpu_model():
    global last_gpu
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
            capture_output=True, text=True, timeout=5
        )
        names = [x.strip() for x in result.stdout.splitlines() if x.strip()]
        if names:
            last_gpu = ", ".join(names)
    except Exception:
        pass
    return last_gpu

def number(value):
    try:
        if isinstance(value, str):
            value = value.strip().replace(",", "")
            # Accept e.g. "123.4 MH/s"
            parts = value.split()
            value = parts[0] if parts else 0
        return float(value)
    except Exception:
        return 0.0

def walk_for_hashrate(obj):
    """Tolerant extractor; API payload is normalized after live validation."""
    candidates = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            k = str(key).lower().replace("-", "_")
            if any(term in k for term in ("hashrate", "hash_rate", "speed", "hashes_per_second")):
                if isinstance(value, (int, float, str)):
                    candidates.append(number(value))
                elif isinstance(value, dict):
                    for sub in value.values():
                        if isinstance(sub, (int, float, str)):
                            candidates.append(number(sub))
            candidates.extend(walk_for_hashrate(value))
    elif isinstance(obj, list):
        for item in obj:
            candidates.extend(walk_for_hashrate(item))
    return candidates

def fetch_stats():
    try:
        req = urllib.request.Request(API_URL, headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=3) as response:
            data = json.loads(response.read().decode("utf-8", "replace"))
        values = [v for v in walk_for_hashrate(data) if v >= 0]
        # API may expose aggregate + per-GPU values; avoid summing duplicate candidates.
        # Until the actual /summary shape is confirmed on a running rig, use the largest
        # plausible scalar as a conservative single-GPU estimate.
        hashrate = max(values) if values else 0.0
        return data, hashrate, True
    except Exception:
        return {}, 0.0, False

def handle_signal(signum, frame):
    global stopping
    stopping = True
    if proc and proc.poll() is None:
        proc.terminate()

signal.signal(signal.SIGTERM, handle_signal)
signal.signal(signal.SIGINT, handle_signal)

def run():
    global proc, last_hashrate
    command = [
        "/opt/forge/forge",
        "--algorithm", ALGORITHM,
        "--wallet", WALLET,
        "--pool", POOL,
        "--worker", MINER,
        "--api-bind", "127.0.0.1:7777",
    ]
    log(f"Starting ForgeMiner {os.getenv('FORGE_VERSION', 'pinned version')} on {get_gpu_model()}")
    while not stopping:
        proc = subprocess.Popen(command, cwd="/opt/forge")
        post_event("starting")
        log(f"ForgeMiner process started (pid={proc.pid})")
        while not stopping and proc.poll() is None:
            raw, rate, api_ok = fetch_stats()
            last_hashrate = rate
            status = "mining" if api_ok and rate > 0 else ("no_mining" if api_ok else "starting")
            send_report({
                "miner": MINER,
                "event": "heartbeat",
                "status": status,
                "hashrate": rate,
                "hashrate_unit": "H/s",
                "gpu_model": get_gpu_model(),
                "raw_stats": raw,
                "uptime_seconds": int(time.time() - started_at),
                "timestamp": int(time.time()),
            })
            time.sleep(REPORT_INTERVAL)
        code = proc.poll()
        if stopping:
            break
        post_event("process_exit", {"exit_code": code, "last_hashrate": last_hashrate})
        log(f"ForgeMiner exited with code {code}; restarting in {RESTART_DELAY}s")
        time.sleep(RESTART_DELAY)
    log("Supervisor stopped")

if __name__ == "__main__":
    run()
