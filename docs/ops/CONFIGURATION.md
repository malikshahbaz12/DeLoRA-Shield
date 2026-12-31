---
title: Configuration
status: living
owner: Shahbaz
version: 1.17.0
last_updated: 2026-12-31
applies_to: v0.5.0
---

# Configuration

Every environment variable that the API (`delora-api`), the job worker (`delora-worker`), the bridge
(`delora-bridge`) and the operations console read. Experiment configs (YAML) are covered in
[CONFIG_REFERENCE](../config/CONFIG_REFERENCE.md).

The processes read the **process environment**. `.env` is not loaded automatically. Copy
[`.env.example`](../../.env.example) to `.env`, edit it, and load it into your shell before
`make dev`, `make api` or `make worker`:

```bash
cp .env.example .env
set -a; . ./.env; set +a
```

The API and the worker share one settings class (`delora_api.settings.Settings`), so both read
the same variables. Each setting is read from `DELORA_API_<NAME>`. Some have other spellings,
listed in the table in the order they are checked: set one spelling only, because when several
are set the first one in that order wins. Generic names such as `HOST`, `PORT` or `MODE` are not
read. The unprefixed exceptions are `DATABASE_URL` (named that way by convention) and the older
aliases `LAB_ENABLED` and `CHAIN_SIMULATED`.

## Deployment and database (I-27)

| Variable | Default | Meaning |
|---|---|---|
| `DELORA_MODE`, `DELORA_API_MODE` | `local` | `local`: one machine; the API and the worker apply database migrations when they start. `server`: shared deployment; run `python -m delora_api db upgrade` yourself, and until then the API answers 503 `schema-outdated` and the worker refuses to start |
| `DATABASE_URL`, `DELORA_DATABASE_URL`, `DELORA_API_DATABASE_URL` | `sqlite:///data/delora.db` | SQLAlchemy URL of the job queue and studio database. SQLite: `sqlite:///relative/path.db` or `sqlite:////absolute/path.db`; the folder is created on first use. PostgreSQL: `postgresql://user:password@host:5432/dbname` (psycopg 3) |
| `DELORA_WORKER_CONCURRENCY`, `DELORA_API_WORKER_CONCURRENCY` | `1` | jobs one worker runs at the same time, 1 to 16. `python -m delora_worker --concurrency N` overrides it. The Detection Lab still runs one job at a time across all workers |
| `DELORA_API_JOB_HEARTBEAT_S` | `5.0` | seconds between worker heartbeats |
| `DELORA_API_JOB_STALE_S` | `30.0` | a running job whose last heartbeat is older than this is marked `interrupted` (retryable); a worker counts as online while it has not stopped and its heartbeat is newer than this (`GET /capabilities` `lab.worker_online`) |
| `DELORA_API_JOB_EVENTS_POLL_S` | `0.1` | seconds between the API's reads of new job events (adds at most this much delay to lab events) |

## Accounts and security (I-33)

Server mode only; local mode has no sign-in and refuses to listen on anything but loopback
(`DELORA_API_HOST` must be `127.0.0.1`, `::1` or `localhost`).

| Variable | Default | Meaning |
|---|---|---|
| `DELORA_SECRET_KEY`, `DELORA_API_SECRET_KEY` | unset | signs session cookies (the database keeps only an HMAC of each cookie). Server mode refuses to start when it is unset, shorter than 32 characters, or a placeholder (`CHANGE_ME`, `changeme`, `secret`, `example`, ...). Make one with `python -c 'import secrets; print(secrets.token_urlsafe(48))'`. Changing it signs everyone out |
| `DELORA_SESSION_IDLE_S`, `DELORA_API_SESSION_IDLE_S` | `43200` (12 h) | a session unused this long is signed out (60 s to 7 days). Its row is deleted at the next start or within an hour |
| `DELORA_COOKIE_SECURE`, `DELORA_API_COOKIE_SECURE` | `true` | the session cookie is `Secure` and named `__Host-delora_session`. Set `0` only for a plain-HTTP test on loopback (the cookie is then `delora_session`) |
| `DELORA_REQUIRE_SECOND_FACTOR`, `DELORA_API_REQUIRE_SECOND_FACTOR` | `none` | who must use a second factor at sign-in: `none`, `admin` or `all`. Whoever must and has none can only set it up. `make server-env` writes `admin` for new servers |

Server mode also refuses a `DATABASE_URL` that still holds the `CHANGE_ME` password of
`.env.example`. The first Admin is created on the server:

```bash
delora-admin create-user --username alice --role admin       # prompts for the password twice
delora-admin reset-password --username alice                 # also: unlock, list-users
delora-admin reset-second-factor --username alice            # the phone and the recovery codes are lost
delora-admin add-validator --name ada --address 0x...        # also: list-validators, remove-validator
```

Fixed limits (not configurable): sign-in 10 attempts per minute per client address; 30
job-creating requests (quick runs, Studio sessions and rounds, comparisons) per minute per user;
10 wrong passwords in a row lock an account for 15 minutes; passwords 12 to 128 characters, not
the username, not in the bundled breached-password list.

Database commands:

```bash
python -m delora_api db upgrade        # apply all migrations (make db-upgrade)
python -m delora_api db current        # applied revision and head (make db-current)
python -m delora_api db downgrade REV  # e.g. base
```

## Operations (I-34)

| Variable | Default | Meaning |
|---|---|---|
| `DELORA_LOG_LEVEL`, `DELORA_API_LOG_LEVEL` | `INFO` | level of the JSON logs of the API, the worker and `delora-admin`: `DEBUG`, `INFO`, `WARNING` or `ERROR` |
| `DELORA_SHUTDOWN_GRACE_S`, `DELORA_API_SHUTDOWN_GRACE_S` | `30` | on SIGTERM, seconds the API waits for open requests and the worker waits for its running rounds; jobs still running then are marked interrupted (resumable) |
| `DELORA_METRICS_TOKEN`, `DELORA_API_METRICS_TOKEN` | unset | server mode: the bearer token Prometheus sends to scrape `/metrics` (32 or more characters). Unset: `/metrics` answers 404 in server mode. Local mode needs none |
| `FORWARDED_ALLOW_IPS` | `127.0.0.1` | read by uvicorn: addresses trusted to set `X-Forwarded-For` (the reverse proxy), so logs, rate limits and the user action audit see the real client address |

Log lines never contain the values of keys that name a credential (password, passphrase, secret, token,
JWT, private key, mnemonic, cookie, authorization, csrf): they are written as `[redacted]`.

## API

| Variable | Default | Meaning |
|---|---|---|
| `DELORA_API_HOST` | `127.0.0.1` | bind address; loopback only by default |
| `DELORA_API_PORT` | `8000` | port |
| `DELORA_API_LOCAL_NAMES` | `[]` | local mode: further names of this computer the API answers to, a JSON list such as `["console.test"]`. `localhost` and loopback addresses need no entry; a request by any other name gets 421 ([ADR-030](../architecture/adr/ADR-030-own-names.md)). Not used in server mode |
| `DELORA_API_CORS_ORIGINS` | the Vite dev server (5173) and preview (4173), on `localhost` and `127.0.0.1` | allowed browser origins, a JSON list |
| `DELORA_API_RUNS_DIR` | `runs` | root of run artifacts (read only; lab jobs write under `runs/lab` and `runs/_lab_jobs`) |
| `DELORA_API_POLICIES_DIR` | `policies` | firewall policy files |
| `DELORA_API_ACTIVE_POLICY` | `default.yaml` | file in `POLICIES_DIR`: it judges real quick runs, real Studio sessions and live runs (for a model it is made for), and the console calls it active. Give the API and the worker the same value |
| `DELORA_API_GATES_FILE` | `experiments/gates.yaml` | benchmark gate definitions |
| `DELORA_API_INDEX_TTL_S` | `2.0` | seconds a `RUNS_DIR` scan is reused, together with the answers worked out from it; every event ends it early, and so does a question about a run that is not in it |
| `DELORA_API_EVENTS_POLL_S` | `1.0` | artifact tailer interval for the events WebSocket; longer by itself when one look takes more than a quarter of it (ADR-029) |
| `DELORA_API_ONE_CORE` | `true` | the threads of the API stay on one processor core (Linux). Python runs one at a time, and changing between cores costs more than it brings ([ADR-029](../architecture/adr/ADR-029-many-open-pages.md)). `0` lets them run on every core |

## Detection Lab

| Variable | Default | Meaning |
|---|---|---|
| `LAB_ENABLED`, `DELORA_LAB_ENABLED`, `DELORA_API_LAB_ENABLED` | `false` | `1` enables the lab routes; jobs also need a running worker (`make worker`) |
| `DELORA_API_LAB_SYNTHETIC_POLICY` | `experiments/lab/synthetic_policy.yaml` | policy of synthetic lab runs |
| `DELORA_API_LAB_REAL_CONFIG` | `experiments/configs/demo_40.yaml` | base config of real lab runs and real Studio sessions. Its `model` decides what they train; a model that needs a GPU (`tinyllama`) is refused with 422 `model-needs-gpu` on a host without CUDA (ADR-018, P1-07) |

## Live nodes (ADR-023)

Nodes on other computers that train on their own data and send their updates here. How to run one:
[LIVE_NODES](LIVE_NODES.md).

| Variable | Default | Meaning |
|---|---|---|
| `LIVE_ENABLED`, `DELORA_LIVE_ENABLED`, `DELORA_API_LIVE_ENABLED` | `false` | `1` opens the `/live` routes. The rounds are prepared and judged by the worker |
| `DELORA_API_LIVE_CONFIG_DIR` | `experiments/live` | training settings of live runs, one file per model (`distilbert.yaml`, `tinyllama.yaml`) |
| `DELORA_API_LIVE_MAX_UPDATE_BYTES` | `67108864` (64 MiB) | largest update a node may send. A reverse proxy in front needs at least the same limit |
| `DELORA_NODE_KEY` | unset | read by the node program (`python -m delora_client.node`) on the node's own computer; the key is shown once in the console. Never put it on a command line |
| `DELORA_NODE_RPC_URL` | unset | address of the chain for a node, wallet or validator (instead of `--rpc`) |
| `DELORA_WALLET_PASSPHRASE_FILE`, `DELORA_WALLET_PASSPHRASE` | unset | passphrase of the key file of a node or validator; asked for when unset |
| `DELORA_VALIDATOR_KEY_FILE`, `DELORA_VALIDATOR_KEY` | unset | the key of a validator (`python -m delora_worker.validator`), made with `delora-admin add-validator` |

## Run import (P1-09)

`delora-admin import-run BUNDLE.zip` adds a run made on a GPU machine (see [ADR-018](../architecture/adr/ADR-018-causal-lm-federated-lab.md) and the GPU workflow in [COLAB.md](../process/COLAB.md)). These limits bound what a bundle may unpack to:

| Variable | Default | Meaning |
|---|---|---|
| `DELORA_API_IMPORT_MAX_FILES` | `50000` | most members in a bundle |
| `DELORA_API_IMPORT_MAX_BYTES` | `8589934592` (8 GiB) | most uncompressed bytes in a bundle |
| `DELORA_API_IMPORT_MAX_FILE_BYTES` | `268435456` (256 MiB) | largest single file |

A member that expands more than 200 times its compressed size (above 1 MiB) is refused as a likely zip bomb.

## Behaviour probe (P1-10)

No settings of its own. The probe routes follow `DELORA_LAB_ENABLED` and need a worker. The
prompt set is `delora-common/src/delora_common/probe_prompts/<dataset>.yaml` (`version`,
`max_new_tokens`, items); changing it bumps `version`, which every result records. With
`HF_HUB_OFFLINE=1` a run whose model is not in the local Hugging Face cache is refused
(`model-not-available`) instead of failing in the worker.

## Bridge to the contracts (FR-11)

Read by `delora-bridge` ([runbook](BRIDGE_RUNBOOK.md), [ADR-020](../architecture/adr/ADR-020-bridge-and-contract-changes.md)).
It works on the same data as the API, so give it the same `DATABASE_URL` and `DELORA_API_RUNS_DIR`;
`DELORA_MODE` and `DELORA_LOG_LEVEL` count for it too. No setting holds a private key: keys are encrypted files.

| Variable | Default | Meaning |
|---|---|---|
| `DELORA_BRIDGE_CHAIN_ID` | `31337` | 31337 Anvil, 421614 Arbitrum Sepolia; no other chain is accepted |
| `DELORA_BRIDGE_RPC_URL` | `http://127.0.0.1:8545` | JSON-RPC address of the chain. It may hold a provider's key, so only its host is ever shown |
| `DELORA_BRIDGE_DEPLOYMENT_FILE` | `delora-contracts/deployments/<chain id>.json` | the contracts' addresses, written by the deploy script |
| `DELORA_BRIDGE_OPERATOR_KEYSTORE` | unset | key file of the account that opens and closes rounds and pays gas and stakes. On chain 31337 the public accounts of Anvil are used when no file is named |
| `DELORA_BRIDGE_REPORTER_KEYSTORE` | unset | key file of the account that reports Blocked clients |
| `DELORA_BRIDGE_SEED_KEYSTORE` | unset | encrypted seed that the clients' wallets are derived from. A run keeps the seed it began with |
| `DELORA_BRIDGE_PASSPHRASE_FILE`, `DELORA_BRIDGE_PASSPHRASE` | unset | the passphrase of these three files: in a file, or directly |
| `DELORA_BRIDGE_ARBITER_KEYSTORE` | unset | key file of the arbiter. Only `resolve-appeal` reads it: keep it on the arbiter's own computer |
| `DELORA_BRIDGE_ARBITER_PASSPHRASE_FILE`, `DELORA_BRIDGE_ARBITER_PASSPHRASE` | unset | its passphrase |
| `DELORA_BRIDGE_COMMIT_SECONDS`, `DELORA_BRIDGE_REVEAL_SECONDS` | `120`, `120` | how long the clients may commit, and after that reveal |
| `DELORA_BRIDGE_CONFIRMATIONS` | 1 on 31337, else 10 | blocks before a transaction or an event counts |
| `DELORA_BRIDGE_AUTO_ATTACH` | `off` | runs that are settled without `attach`: `off` none, `live` the live runs, `new` all runs; always only rounds that finish after the bridge first saw these contracts. `make bridge` and the containers use `new` |
| `DELORA_BRIDGE_FAST_FORWARD` | `0` | `1` moves the clock of a local chain instead of waiting for its deadlines; refused on any other chain. `make bridge` and the containers use `1` |
| `DELORA_BRIDGE_FAST_FORWARD_HOLD_S` | `0` | with the moved clock: real seconds a report stays open for an appeal. `make bridge` and the containers use `20` |
| `DELORA_BRIDGE_POLL_S` | `2` | seconds between two looks at the runs and the chain |
| `DELORA_BRIDGE_MAX_ATTEMPTS`, `DELORA_BRIDGE_BACKOFF_S` | `5`, `2` | attempts before a step is parked, and the pause after the first one, which doubles each time (at most 300 seconds) |
| `DELORA_BRIDGE_REPLACE_AFTER_S` | `180` | a transaction that still waits after this is sent again with a higher fee |
| `DELORA_BRIDGE_STORE` | `local` | `pinata` puts revealed updates and merged adapters on public IPFS; `local` publishes only their hash |
| `DELORA_BRIDGE_PINATA_JWT_FILE`, `DELORA_BRIDGE_PINATA_JWT` | unset | the key of the Pinata account, with `pinata` |
| `DELORA_BRIDGE_PINATA_GATEWAY` | `https://gateway.pinata.cloud` | gateway that a stored file is read back from |

The deploy scripts also read `DELORA_VALIDATORS` (addresses, with commas between them) and `DELORA_THRESHOLD` (more than
half when unset); without them one reporter key decides ([BRIDGE_RUNBOOK](BRIDGE_RUNBOOK.md#10-validators)).

The local chain of `make chain` and of the containers reads `DELORA_CHAIN_DIR` (folder that keeps it),
`DELORA_CHAIN_HOST`, `DELORA_CHAIN_PORT` (`8545`) and `DELORA_CHAIN_ADDRESSES` (a second place for the
addresses); `make` sets them. `make rehearse` takes `ROUNDS` (3).

## Chain view (M5)

The bridge writes down the contracts it works with, and the API reads them there. So with a bridge on the same
database the first four settings are not needed. When they are set, they win.

| Variable | Default | Meaning |
|---|---|---|
| `DELORA_API_CHAIN_RPC_URL` | unset | JSON-RPC endpoint |
| `DELORA_API_CHAIN_ID` | unset | 31337 Anvil, 421614 Arbitrum Sepolia |
| `DELORA_API_CHAIN_CONTRACTS` | `{}` | contract addresses by name, JSON; `jq -c .contracts delora-contracts/deployments/<chainId>.json` |
| `DELORA_API_CHAIN_REPORTER` | unset | authorised reporter address |
| `CHAIN_SIMULATED`, `DELORA_CHAIN_SIMULATED`, `DELORA_API_CHAIN_SIMULATED` | `false` | simulated chain view, watermarked; no chain is contacted |

Read by `script/DeployArbitrumSepolia.s.sol` only. They hold addresses, never keys: the signer comes
from a Foundry keystore ([CONTRACTS](../architecture/CONTRACTS.md)).

| Variable | Default | Meaning |
|---|---|---|
| `DELORA_REPORTER` | required | address of the bridge's reporter key |
| `DELORA_ARBITER` | required | address that decides appeals |
| `DELORA_GOVERNOR` | required | address that proposes and executes timelock operations |
| `DELORA_TIMELOCK_DELAY` | `172800` | delay in seconds, not 0 |

## Console (build time)

| Variable | Default | Meaning |
|---|---|---|
| `VITE_API_URL` | `http://127.0.0.1:8000` | API base URL; also used by the fixture recorder and Playwright. `/` means the console's own origin: server mode needs that (a reverse proxy serving the console and `/api`), because the session cookie is `SameSite=Lax`. It also sets the console's CSP `connect-src` (`config/csp.ts`) |
| `VITE_CHAIN_RPC_URL` | unset; `http://127.0.0.1:8545` when the API reports Anvil | JSON-RPC endpoint the Chain page reads |

## Compute

| Variable | Default | Meaning |
|---|---|---|
| `HF_HOME` | `~/.cache/huggingface` | Hugging Face cache for the model and dataset |
| `OMP_NUM_THREADS` | torch default | CPU threads for torch |

## Experiment targets (P2, P3)

Research runs read their settings from `experiments/configs/*.yaml` and `policies/`, not from
environment variables; the make targets below are the documented entry points. Results appear
in `docs/results/RESULTS.md` only through `make report`, and a section is refused unless its
pre-registration in `docs/results/prereg/` is frozen before its run (ADR-008).

| Target or variable | Default | Meaning |
|---|---|---|
| `make attribution` | - | fit the attack-attribution rules on development seeds 0-2 (`delora_lab.attribution_fit`), then evaluate the already-scored held-out runs (`delora_lab.attribution_eval`); never re-scores held-out data |
| `make p2-05-heldout` | - | pre-registered held-out attribution scoring with `policies/attribution.yaml` (run once) |
| `make p2-08-compare`, `make p2-08-trust`, `make p2-09-product`, `make p2-10-ablation` | - | pre-registered aggregator comparison, product-mean SVD arm and Stage 1 score ablation on the held-out rounds |
| `make p2-07-local` | `SEEDS` (default `10 11 12 13 14`) | P2-07 runs on this computer in the background at the pinned commit of the other P2-07 runs; GPU if present, else CPU; skips runs already in `runs/_incoming/` or imported |
| `make p3-05-dev-local` | `PIN` (default: this commit) | the 12 P3-05 Stage 2 development runs on this computer, as above |
| `make p2-07-rescore` | - | re-score the imported P2-07 firewall-arm rounds with policy 0.4.0 (detection only) |
| `make p3-05-stage2-fit` | - | fit Stage 2 (`beta`, `k`, `tau_persist`) on the imported development runs `p3_05_s2dev_*` by the ADR-019 decision 6 procedure; writes `policies/stage2.yaml` 0.9.0 and `runs/_stage2_fit/` |
| `make p3-05-stage2-heldout` | - | score the P2-07 firewall-arm runs once with the frozen Stage 2 policy (refused while pre-registration `p3-05-stage2` is a draft, or when it was already scored) |
| `make p3-05-adaptive-collect` | - | collect the imported adaptive-attacker runs `p3_05_ad_*` (refused while pre-registration `p3-05-adaptive` is a draft or for a run made before the freeze); then `make report` |
| `make llm-run` | - | one federated run through `scripts/lab_pc/run_experiment.sh` (GPU host; TinyLlama is refused without CUDA; resumes when started again) |
| `LLM_CONFIG` | `experiments/configs/p1/p1_tinyllama_calibration.yaml` | config for `make llm-run` |
| `LLM_OUT` | `runs/<config file name>` | run folder for `make llm-run`; its name becomes the run id |

## Containers

Read by `deploy/compose.yml` ([INSTALL](../../INSTALL.md), [ADR-024](../architecture/adr/ADR-024-packaging.md))
from `deploy/.env` or the shell. `make server-env` writes that file with new random secrets. The settings of
the sections above that a container passes on: `DELORA_LAB_ENABLED` (here `1` by default),
`DELORA_LIVE_ENABLED`, `DELORA_WORKER_CONCURRENCY`, `DELORA_LOG_LEVEL`, `DELORA_SHUTDOWN_GRACE_S`,
`DELORA_SESSION_IDLE_S`, `DELORA_API_ACTIVE_POLICY`, `DELORA_API_LIVE_MAX_UPDATE_BYTES`, `DELORA_API_ONE_CORE`,
`OMP_NUM_THREADS`, `DELORA_SECRET_KEY` and `DELORA_METRICS_TOKEN`. The compose file sets the rest itself.

| Variable | Default | Meaning |
|---|---|---|
| `DELORA_PORT` | `8080` | port of the console on this computer (`make up`) |
| `DELORA_RUNS_PATH` | a volume | folder with the runs. An absolute path shows runs you already have |
| `DELORA_UID` | `10001` | user number of the programs. With `DELORA_RUNS_PATH`, use your own (`id -u`) |
| `DELORA_API_MEMORY` | `3g` | the most memory that the API may take, and the bridge, each by itself. It needed less than 1 GB ([measured](PERFORMANCE.md#memory-over-time)) |
| `DELORA_WORKER_MEMORY` | `6g` | the most memory that the worker may take. Real training needs 1.7 GB for each run at the same time: raise it with `DELORA_WORKER_CONCURRENCY` |
| `DELORA_SITE` | `localhost` | server: the name or address people type |
| `DELORA_TLS` | `internal` | server: `internal` for certificates of the server's own authority, or an e-mail address for public ones from Let's Encrypt |
| `DELORA_HTTP_PORT`, `DELORA_HTTPS_PORT` | `80`, `443` | server: published ports |
| `DELORA_MAX_BODY` | `70MiB` | server: largest request the web server lets through; keep it above `DELORA_API_LIVE_MAX_UPDATE_BYTES` |
| `POSTGRES_PASSWORD` | none | server: password of the database, letters and digits only |
| `GRAFANA_PASSWORD`, `GRAFANA_PORT` | none, `3000` | monitoring: Grafana's admin password and its port on the server itself |
| `PROMETHEUS_RETENTION` | `30d` | monitoring: how long the figures are kept |
| `DELORA_IMAGE_PREFIX`, `DELORA_VERSION`, `DELORA_PULL_POLICY` | `delora-shield`, `local`, `never` | names of the images; with `missing` they are taken from the registry that the prefix names instead of being built here |
| `DELORA_CHAIN_FILE`, `DELORA_CHAIN_ID`, `DELORA_CHAIN_RPC_URL` | unset, `31337`, `http://127.0.0.1:8545` | the local chain; `make` sets the file with `WITH=chain` |
| `DELORA_BRIDGE_FAST_FORWARD_HOLD_S`, `DELORA_BRIDGE_AUTO_ATTACH` | `20`, `new` | the bridge that comes with `WITH=chain`; its other settings are fixed for the local chain |
| `DELORA_BUILD_COMMIT`, `DELORA_BUILD_DIRTY` | set by `make` | the commit an image is built from; manifests of runs made in it name that commit |

`make` variables: `WITH` adds profiles (`chain`, with the bridge to it, and `observability`); `SITE` and `TLS` go to `make server-env`.

## Tests and CI

| Variable | Meaning |
|---|---|
| `DELORA_TEST_BACKEND=postgres` with `DELORA_TEST_POSTGRES_URL` | run the API and worker tests on PostgreSQL: each test gets its own database, created and dropped through that server URL (CI uses PostgreSQL 16) |
| `DELORA_TEST_POSTGRES_URL` alone | also run the PostgreSQL migration and claim tests; the rest stay on SQLite |
| `PAGES`, `ROUNDS`, `EVERY` | `make watch-load`: open pages (10), rounds (10) and seconds between two rounds (2) |
| `DELORA_TEST_NEEDS_ANVIL` | `1`: `delora-bridge/tests/test_bridge_anvil.py` fails without Foundry instead of being skipped (CI sets it) |
| `CI` | Playwright: no reuse of running servers, retries, `forbidOnly` |
| `DELORA_PROXY_API` | `vite preview` forwards `/api` (and the events WebSocket) to this API, so a server-mode API is on the console's origin; Playwright then starts no servers of its own (I-33) |
| `E2E_BASE_URL` | Playwright: address of an installation that is already running, instead of `vite preview` |
| `WITH_CHAIN`, `WITH_OBSERVABILITY`, `CHECK_ADMIN`, `CHECK_PASSWORD` | `scripts/check_containers.sh`: also look at the add-ons; create this Admin and sign in |
| `SBOM_DIR` | `scripts/scan_images.sh`: folder for the lists of what is inside the images |
| `E2E_ADMIN_USER`, `E2E_ADMIN_PASSWORD` | an Admin of that server-mode API, for `e2e/auth.spec.ts` (skipped without them) |
| `DELORA_RECORD_PASSWORD` | the Admin password the fixture recorder signs in with (`--api-server`, `--server-admin`) |

## Changelog

- 1.17.0 (2026-12-31): memory limits of the containers: DELORA_API_MEMORY, DELORA_WORKER_MEMORY (Q-17).
- 1.16.2 (2026-12-30): when the row of an ended session is deleted.
- 1.16.1 (2026-12-29): what a question about an unknown run does to `INDEX_TTL_S`.
- 1.16.0 (2026-12-29): `DELORA_API_LOCAL_NAMES` (ADR-030).
- 1.15.0 (2026-12-28): `DELORA_API_ONE_CORE`, and when `DELORA_API_EVENTS_POLL_S` stretches (ADR-029).
- 1.14.0 (2026-12-27): own wallets, validators and the second factor (ADR-025 to ADR-027).
- 1.13.0 (2026-12-24): the bridge (FR-11): every `DELORA_BRIDGE_` variable, the local chain, and what the API learns from the
  bridge; more names of credentials are kept out of the logs.
- 1.12.0 (2026-12-24): containers (ADR-024): the variables of `deploy/compose.yml`.
- 1.11.0 (2026-12-24): live nodes (ADR-023): `DELORA_LIVE_ENABLED`, its folder and size limit, `DELORA_NODE_KEY`.
- 1.10.0 (2026-12-23): `make watch-load`; what `INDEX_TTL_S` covers.
- 1.9.0 (2026-12-22): `p2-07-local`, `p3-05-dev-local` (runs without Colab).
- 1.8.0 (2026-12-22): contract deployment variables (P4-07).
- 1.7.0 (2026-12-22): `p3-05-adaptive-collect` (P3-05).
- 1.6.0 (2026-12-22): Stage 2 targets `p3-05-stage2-fit` and `p3-05-stage2-heldout` (P3-05).
- 1.5.0 (2026-12-17): experiment targets (P2-11): `attribution`, `llm-run` with `LLM_CONFIG` and
  `LLM_OUT`, and the pre-registered P2 targets.
- 1.4.0 (2026-12-17): behaviour probe section (P1-10).
- 1.3.0 (2026-12-17): `LAB_REAL_CONFIG` model and the GPU host rule (P1-07); run import limits (P1-09).
- 1.2.0 (2026-12-13): operations (I-34): `DELORA_LOG_LEVEL`, `DELORA_SHUTDOWN_GRACE_S`,
  `DELORA_METRICS_TOKEN`, uvicorn's `FORWARDED_ALLOW_IPS`.
- 1.1.0 (2026-12-12): accounts and security (I-33): `DELORA_SECRET_KEY`, `DELORA_SESSION_IDLE_S`,
  `DELORA_COOKIE_SECURE`, the server-mode refusals, `delora-admin`, the fixed limits;
  `VITE_API_URL=/`; `DELORA_PROXY_API`, `E2E_ADMIN_*`, `DELORA_RECORD_PASSWORD`.
- 1.0.0 (2026-12-11): first version: deployment mode, database, worker and job variables (I-27),
  and every existing API, lab, chain, console, compute and test variable.
