# The Python programs of DeLoRA-Shield: the API, the job worker, the bridge to the contracts,
# delora-admin and the database commands (ADR-024). One image; compose.yml chooses the command.
#
#   docker build -f deploy/docker/api.Dockerfile -t delora-shield-api .
#
# CPU build of torch, from uv.lock. TinyLlama needs CUDA: see docs/process/COLAB.md.

FROM ghcr.io/astral-sh/uv:0.13.13@sha256:b22461f453ec935bce4a4c3f81f6a0b108868936a28d19ba268187a561bb27af AS uv

FROM python:3.11.18-slim-trixie@sha256:d53230baf257e695b3d3096b8bfe47bb24ebde171eb74b9d3c5164cf017849cf AS build
COPY --from=uv /uv /usr/local/bin/uv
# The root file system is read-only when the image runs, so the bytecode is made here.
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never \
    UV_PYTHON=/usr/local/bin/python UV_PROJECT_ENVIRONMENT=/opt/delora
WORKDIR /src
# First what changes rarely: the libraries of the lock file.
COPY pyproject.toml uv.lock ./
COPY delora-common/pyproject.toml delora-common/
COPY delora-engine/pyproject.toml delora-engine/
COPY delora-client/pyproject.toml delora-client/
COPY delora-lab/pyproject.toml delora-lab/
COPY delora-api/pyproject.toml delora-api/
COPY delora-worker/pyproject.toml delora-worker/
COPY delora-bridge/pyproject.toml delora-bridge/
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-workspace --package delora-worker --package delora-bridge
# Then our own packages.
COPY delora-common/src delora-common/src
COPY delora-engine/src delora-engine/src
COPY delora-client/src delora-client/src
COPY delora-lab/src delora-lab/src
COPY delora-api/src delora-api/src
COPY delora-worker/src delora-worker/src
COPY delora-bridge/src delora-bridge/src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-editable --package delora-worker --package delora-bridge

FROM python:3.11.18-slim-trixie@sha256:d53230baf257e695b3d3096b8bfe47bb24ebde171eb74b9d3c5164cf017849cf
# Security updates since the base image was made; and no installers in a program that installs nothing.
RUN apt-get update -qq && apt-get upgrade -qq --yes && rm -rf /var/lib/apt/lists/* \
 && python -m pip uninstall --quiet --yes --root-user-action ignore setuptools wheel pip
# Group 0 owns the folders that are written to: a person who wants the files of a run to belong to
# them may run the container with their own user number (DELORA_UID in compose.yml).
RUN useradd --uid 10001 --gid 0 --no-create-home --home-dir /srv/delora --shell /usr/sbin/nologin delora \
 && mkdir -p /srv/delora/runs /srv/delora/data /srv/delora/hf-cache /srv/delora/backups /srv/delora/chain \
 && chown -R 10001:0 /srv/delora && chmod -R g=u /srv/delora && chmod 1777 /srv/delora/chain
COPY --from=build /opt/delora /opt/delora
WORKDIR /srv/delora
COPY policies policies
COPY experiments experiments
COPY deploy/docker/api-entrypoint.sh /usr/local/bin/delora-entrypoint
COPY deploy/docker/first_scenario.py first_scenario.py
ARG GIT_COMMIT=""
ARG GIT_DIRTY=""
ENV PATH=/opt/delora/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    HF_HOME=/srv/delora/hf-cache \
    DATABASE_URL=sqlite:////srv/delora/data/delora.db \
    DELORA_BUILD_COMMIT=$GIT_COMMIT DELORA_BUILD_DIRTY=$GIT_DIRTY
LABEL org.opencontainers.image.title="DeLoRA-Shield API, worker and bridge" \
      org.opencontainers.image.revision=$GIT_COMMIT
USER 10001:0
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=60s --retries=4 \
    CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/api/v1/healthz', timeout=4)"]
ENTRYPOINT ["delora-entrypoint"]
CMD ["python", "-m", "delora_api"]
