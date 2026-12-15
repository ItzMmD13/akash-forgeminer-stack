# Akash ForgeMiner Stack

This repository builds a pinned Linux ForgeMiner image for Akash GPU deployments.

## Current image configuration
- ForgeMiner release: 2.1.5
- Algorithm: Pearl / pearlhash
- Wallet: project PRL wallet (configured in miner/supervisor.py)
- Worker name: set per deployment with MINER
- Internal process restart delay: 10 seconds
- Miner API: local read-only endpoint on 127.0.0.1:7777

The current pool is configured in the supervisor. Confirm the selected pool endpoint before the first live deployment.

## Build image
1. Open Actions.
2. Select "Build and publish Docker image".
3. Click Run workflow and keep version 2.1.5.
4. Image will be published to ghcr.io/itzmmd13/akash-forgeminer-stack:2.1.5.

Use a fixed version tag in Akash; do not use latest.

## Security
The Telegram bot token belongs only on the Windows controller. Never commit it to this repository or include it in the miner image. Each deployment should receive a unique AGENT_TOKEN when the controller is implemented.

## Monitoring
The agent sends periodic heartbeats and reads ForgeMiner's local /summary endpoint. API-unavailable is reported as UNKNOWN, not as zero hashrate. The controller will decide OFFLINE based on missed heartbeats.
