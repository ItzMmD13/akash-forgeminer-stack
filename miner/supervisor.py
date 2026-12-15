#!/usr/bin/env python3
import json, os, signal, socket, subprocess, time, urllib.request

MINER = os.getenv("MINER", "MINER-01").strip() or "MINER-01"
WALLET = "prl1pl70cmx8t4d9t5uw250f3g76dmv6sjkrdfkecwu72hjl0rwwcm00qfqur0c"
# Fixed pool setting; this is the Kryptex PRL endpoint used by this project.
POOL = "prl.kryptex.network:7048"
ALGORITHM = "pearlhash"
CONTROLLER_URL = os.getenv("CONTROLLER_URL", "").rstrip("/")
AGENT_TOKEN = os.getenv("AGENT_TOKEN", "")
REPORT_INTERVAL = max(5, int(os.getenv("REPORT_INTERVAL", "15")))
RESTART_DELAY = max(3, int(os.getenv("RESTART_DELAY", "10")))
API_URL = "http://127.0.0.1:7777/summary"

proc = None
stopping = False
started_at = time.time()
last_hashrate = 0.0

def log(msg):
    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] [{MINER}] {msg}", flush=True)

def gpu_model():
    try:
        p = subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
                           capture_output=True, text=True, timeout=5)
        names = [x.strip() for x in p.stdout.splitlines() if x.strip()]
        return ", ".join(names) if names else "GPU unavailable"
    except Exception:
        return "GPU unavailable"

def post(payload):
    if not CONTROLLER_URL:
        return
    payload.update({"miner": MINER, "gpu_model": gpu_model(),
                    "hostname": socket.gethostname(), "timestamp": int(time.time())})
    req = urllib.request.Request(
        CONTROLLER_URL + "/api/v1/report", data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + AGENT_TOKEN},
        method="POST")
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            r.read()
    except Exception as e:
        log(f"Controller report failed: {e}")

def read_summary():
    req = urllib.request.Request(API_URL, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=3) as r:
        return json.loads(r.read().decode("utf-8", "replace"))

def extract_rates(obj):
    rates = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            key = str(k).lower().replace("-", "_")
            if any(x in key for x in ("hashrate", "hash_rate", "hashes_per_second")):
                if isinstance(v, (int, float)):
                    rates.append(float(v))
                elif isinstance(v, str):
                    token = v.strip().split()[0].replace(",", "") if v.strip() else ""
                    try: rates.append(float(token))
                    except ValueError: pass
            rates.extend(extract_rates(v))
    elif isinstance(obj, list):
        for v in obj: rates.extend(extract_rates(v))
    return rates

def stats():
    try:
        data = read_summary()
        vals = [v for v in extract_rates(data) if v >= 0]
        if not vals:
            return data, None, "UNKNOWN"
        # Single GPU per deployment: use the maximum exposed rate, avoiding double-counting
        # summary totals and per-device values until the exact schema is validated.
        rate = max(vals)
        return data, rate, "MINING" if rate > 0 else "NO MINING"
    except Exception:
        return {}, None, "API_UNAVAILABLE"

def stop(signum, frame):
    global stopping
    stopping = True
    if proc and proc.poll() is None:
        proc.terminate()

signal.signal(signal.SIGTERM, stop)
signal.signal(signal.SIGINT, stop)

def main():
    global proc, last_hashrate
    cmd = ["/opt/forge/forge", "--algorithm", ALGORITHM, "--wallet", WALLET,
           "--pool", POOL, "--worker", MINER, "--api"]
    log(f"Launching ForgeMiner {os.getenv('FORGE_VERSION')} | {gpu_model()} | {MINER}")
    while not stopping:
        proc = subprocess.Popen(cmd, cwd="/opt/forge")
        post({"event": "starting", "status": "STARTING"})
        while not stopping and proc.poll() is None:
            raw, rate, state = stats()
            if rate is not None: last_hashrate = rate
            post({"event": "heartbeat", "status": state,
                  "hashrate": rate, "hashrate_unit": "H/s",
                  "uptime_seconds": int(time.time()-started_at), "raw_stats": raw})
            time.sleep(REPORT_INTERVAL)
        if stopping: break
        code = proc.poll()
        post({"event": "process_exit", "status": "RESTARTING",
              "exit_code": code, "last_hashrate": last_hashrate})
        log(f"Miner exited ({code}); retrying in {RESTART_DELAY}s")
        time.sleep(RESTART_DELAY)
    log("Supervisor stopped")

if __name__ == "__main__":
    main()
