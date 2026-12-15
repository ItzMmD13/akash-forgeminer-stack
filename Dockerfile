FROM nvidia/cuda:12.4.1-base-ubuntu22.04

ARG FORGE_VERSION=2.1.5
# Built and published through the pinned-version GitHub Actions workflow.
# Default release build: ForgeMiner 2.1.5.
ENV FORGE_VERSION=${FORGE_VERSION} \
    MINER=MINER-01 \
    RESTART_DELAY=10

RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl python3 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/forge
RUN curl -fsSL "https://github.com/0xHashRaptor/ForgeMiner/releases/download/v${FORGE_VERSION}/ForgeMiner-${FORGE_VERSION}-linux.tar.gz" -o /tmp/forge.tar.gz \
    && tar -xzf /tmp/forge.tar.gz -C /opt/forge \
    && rm /tmp/forge.tar.gz \
    && test -x /opt/forge/forge

COPY miner/supervisor.py /opt/forge/supervisor.py
ENTRYPOINT ["python3", "/opt/forge/supervisor.py"]
