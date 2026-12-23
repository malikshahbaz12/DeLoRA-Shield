# A local Anvil chain with the DeLoRA-Shield contracts on it (compose profile "chain", ADR-024).
# For development and for the Chain page: its accounts are public, it holds nothing of value.

FROM ghcr.io/foundry-rs/foundry:v1.8.5@sha256:32c8ea9ef052a440cb1620175987a3f49eff8b068a0c6a3d09ebf7f5f9a0e043
USER root
# Security updates since the base image was made.
RUN apt-get update -qq && apt-get upgrade -qq --yes && rm -rf /var/lib/apt/lists/*
WORKDIR /srv/contracts
COPY --chown=foundry:foundry delora-contracts/ ./
COPY deploy/docker/chain.sh /usr/local/bin/delora-chain
# The volume on /srv/chain is shared with the API, whose user is another one.
RUN mkdir -p deployments /srv/chain && chown foundry:foundry . deployments && chmod 1777 /srv/chain
USER foundry
# Downloads the compiler now, so that the container needs no network when it runs.
RUN forge build --skip test
EXPOSE 8545
HEALTHCHECK --interval=5s --timeout=5s --start-period=30s --retries=6 \
    CMD ["sh", "-c", "test -s /srv/chain/31337.json && cast block-number --rpc-url http://127.0.0.1:8545"]
ENTRYPOINT ["delora-chain"]
