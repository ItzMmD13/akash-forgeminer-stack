# Akash ForgeMiner Stack

A pinned Linux ForgeMiner image for one-GPU Akash deployments.

## Configuration
- ForgeMiner: 2.1.5
- Algorithm: Pearl / pearlhash
- Pool: Kryptex Pearl, `prl.kryptex.network:7048`
- Wallet: project PRL wallet, configured in `miner/supervisor.py`
- Worker name: set per deployment with `MINER`
- Automatic miner process restart: 10 seconds after an unexpected exit

No Telegram bot, monitoring server, controller URL, or reporting token is used.

## Build and publish
1. Open the repository's **Actions** tab.
2. Select **Build and publish Docker image**.
3. Click **Run workflow** and keep version `2.1.5`.
4. The image is published as `ghcr.io/itzmmd13/akash-forgeminer-stack:2.1.5`.

Use a fixed image tag in Akash; do not use `latest`.

## Deploy on Akash
Use `akash/deploy.yml` as the starting SDL. Change only `MINER` for each deployment (for example, `MINER-01`, `MINER-02`). Each deployment should request one NVIDIA GPU. Review provider pricing and GPU availability before accepting a lease.

The container restarts ForgeMiner if the miner process exits. Akash/provider restart behavior is controlled by the deployment platform.
