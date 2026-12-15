# Akash ForgeMiner Stack

This repository builds a pinned Linux ForgeMiner image for Akash GPU deployments.

## Current image configuration
- ForgeMiner release: 2.1.5
- Algorithm: Pearl / pearlhash
- Wallet: project PRL wallet (configured in miner/supervisor.py)
- Worker name: set per deployment with MINER
- Internal process restart delay: 10 seconds
- Miner API: local read-only endpoint on 127.0.0.1:7777

Pool: Kryptex Pearl, `prl.kryptex.network:7048` (TCP). The endpoint is listed in Kryptex's official Pearl pool guide.

## Build image
1. Open Actions.
2. Select "Build and publish Docker image".
3. Click Run workflow and keep version 2.1.5.
4. Image will be published to ghcr.io/itzmmd13/akash-forgeminer-stack:2.1.5.

Use a fixed version tag in Akash; do not use latest.

## Security
The Telegram bot token belongs only on the Windows controller. Never commit it to this repository or include it in the miner image. Each deployment should receive a unique AGENT_TOKEN when the controller is implemented.

## Central monitoring
The Windows VPS controller and Telegram bot are in [`controller/`](controller/README.md). Each deployment must be registered on the controller first and receive its own unique `AGENT_TOKEN`. The bot token and deployment tokens must never be committed to GitHub. See the controller README for installation, HTTPS exposure, and Telegram commands.

The agent sends periodic heartbeats and reads ForgeMiner's local `/summary` endpoint. API-unavailable is not treated as zero hashrate. The controller marks a miner OFFLINE after missed heartbeats.
