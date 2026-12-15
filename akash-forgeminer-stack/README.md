# Akash ForgeMiner Stack

This repository builds a pinned ForgeMiner container and contains the miner-side reporting agent. The central Windows controller/bot is the next stage.

## Current pinned miner
- ForgeMiner: `2.1.5`
- Algorithm: `pearlhash`
- Pool: `prl.kryptex.network:7048`
- Wallet is configured in `miner/supervisor.py`.
- `MINER` is the only worker-name setting exposed for Akash.

## Important integration settings
`CONTROLLER_URL` and `AGENT_TOKEN` are required for Telegram monitoring. They are security/connection credentials, not pool or miner tuning options. `AGENT_TOKEN` must be unique per deployment. The Telegram bot token belongs only on the Windows controller and must never be placed in this image or Akash SDL.

## Build
1. Create a GitHub repository and upload these files.
2. Open **Actions** → **Build and publish ForgeMiner image** → **Run workflow**.
3. Keep version `2.1.5` for the first build.
4. The image is published as `ghcr.io/OWNER/REPOSITORY:2.1.5`.
5. Use the exact version tag in Akash. Do not use `latest`.

A future release can be built manually by selecting its version in the workflow, or by pushing a tag named `image-vX.Y.Z`.

## Akash
Copy `akash/deploy.yml`, replace the GHCR image name, controller URL and unique agent token, and set a unique `MINER` for every deployment.

## Restart behavior
The supervisor restarts ForgeMiner itself after an unexpected process exit, waiting 10 seconds by default. Akash should also be configured to restart the container if the container process exits.

## Monitoring
The agent polls ForgeMiner's local read-only `/summary` endpoint and sends heartbeats to the controller. The exact JSON field mapping must be validated against a live 2.1.5 instance before relying on reported hashrate. The starter parser is deliberately conservative; the controller must treat missing API data as `STARTING/UNKNOWN`, not as proof of zero hashrate.
