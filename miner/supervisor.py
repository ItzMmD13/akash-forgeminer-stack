#!/usr/bin/env python3
import os
import signal
import subprocess
import time

MINER = os.getenv("MINER", "MINER-01").strip() or "MINER-01"
WALLET = "prl1pl70cmx8t4d9t5uw250f3g76dmv6sjkrdfkecwu72hjl0rwwcm00qfqur0c"
POOL = "prl.kryptex.network:7048"
ALGORITHM = "pearlhash"
RESTART_DELAY = max(3, int(os.getenv("RESTART_DELAY", "10")))

proc = None
stopping = False

def log(message):
    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] [{MINER}] {message}", flush=True)

def stop(signum, frame):
    global stopping
    stopping = True
    if proc and proc.poll() is None:
        proc.terminate()

signal.signal(signal.SIGTERM, stop)
signal.signal(signal.SIGINT, stop)

def main():
    global proc
    command = [
        "/opt/forge/forge",
        "--algorithm", ALGORITHM,
        "--wallet", WALLET,
        "--pool", POOL,
        "--worker", MINER,
    ]
    while not stopping:
        log(f"Starting ForgeMiner | worker={MINER}")
        proc = subprocess.Popen(command, cwd="/opt/forge")
        code = proc.wait()
        if stopping:
            break
        log(f"ForgeMiner exited with code {code}; restarting in {RESTART_DELAY}s")
        time.sleep(RESTART_DELAY)
    log("Supervisor stopped")

if __name__ == "__main__":
    main()
