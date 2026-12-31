---
title: Runbook
status: living
owner: Shahbaz
version: 1.8.2
last_updated: 2026-12-31
applies_to: v1.0.0-rc.1
---

# Runbook

How to start, stop, upgrade, back up and restore a DeLoRA-Shield deployment, and what to do in
the incidents most likely to happen. Settings: [CONFIGURATION](CONFIGURATION.md). Backups:
[BACKUP](BACKUP.md). The bridge to the contracts has a runbook of its own: [BRIDGE_RUNBOOK](BRIDGE_RUNBOOK.md).

## Where to look first

| Signal | Where |
|---|---|
| Is the API up? | `GET /api/v1/healthz` (liveness: 200 while the process answers) |
| Can it work? | `GET /api/v1/readyz`: 200 or 503 with `database`, `worker` and `runs_dir` checks; the console's top bar shows **API** and **Worker** from it |
| Details | the console's **System** page (Admin): versions, uptime, readiness, queue, workers and their heartbeat age, disk use of `RUNS_DIR`, the API's recent errors, recently failed or interrupted jobs |
| Trends | `GET /metrics` (Prometheus; server mode needs `DELORA_METRICS_TOKEN`) and the Grafana dashboard in `deploy/observability/` |
| Alerts | [Alerts](#alerts) below |
| Are the rounds settled on the chain? | the page **Chain and ledger**, or `delora-bridge status` |
| Logs | JSON lines on stderr of the API, the worker and the bridge; every request line has `request_id` and `user_id`, every job line `job_id`. A problem answer in the console shows its request id: search the logs for it |

## In containers

The set-up of [INSTALL](../../INSTALL.md) does the steps of this page by itself: it waits for the database,
migrates, starts in the right order and restarts a program that stops. Where this page says to run a
command, run it in the API's container:

```bash
C="docker compose -f deploy/compose.yml --profile server"
$C ps                              # which container is healthy
$C logs --since 1h api worker      # the JSON logs
$C exec api delora-admin list-users
$C restart worker                  # one program
```

**Logs.** Docker keeps five files of 10 MB per container and throws the oldest away. They are for finding
faults and hold no passwords. What must be kept is elsewhere: the firewall's verdicts in the `audit.jsonl` of
each run, and who did what in the database (page **User activity**); neither is ever deleted by itself. To
keep the logs longer, send them to your own log server with Docker's logging driver.

## Alerts

The rules are in `deploy/observability/alerts.yml`; Prometheus shows them under **Alerts**
(`make up-server WITH=observability`). They are not sent anywhere until you add an Alertmanager or a contact
point in Grafana.

`alerts_test.yml` beside the rules feeds Prometheus' own test tool with a healthy and a broken system: the healthy one
fires nothing, the broken one all ten. CI runs it. `make drill ONLY=alerts` does it on a running server of its own: it
causes each fault, sees the alert come, repairs it and sees it go ([PERFORMANCE](PERFORMANCE.md#failures-on-purpose)).
Neither tests the way a message takes to a person.

| Alert | Fires when | Look at |
|---|---|---|
| `DeloraApiDown` | the API has not answered for 2 minutes | incident 1 |
| `DeloraDatabaseDown` | the API cannot read the database for 1 minute | incident 1 |
| `DeloraNoWorker` | no worker for 5 minutes | incident 2 |
| `DeloraQueueBacklog` | more than 10 jobs have waited for 15 minutes | incident 2 |
| `DeloraJobsFail` | 3 or more jobs failed within an hour | incident 3 |
| `DeloraDiskNearlyFull` | less than 10% of the disk with the runs is free | incident 4 |
| `DeloraErrorRate` | more than 5% of the answers are server errors | the API's log |
| `DeloraBridgeDown` | rounds wait for the chain and no bridge has run for 5 minutes | [bridge, section 2](BRIDGE_RUNBOOK.md#2-start-stop-and-restart) |
| `DeloraChainDown` | the bridge has had no answer from the chain for 5 minutes | [bridge, section 5](BRIDGE_RUNBOOK.md#5-the-chain-does-not-answer) |
| `DeloraBridgeStuck` | the bridge gave up a step, a round or a run and waits for a person | [bridge, section 3](BRIDGE_RUNBOOK.md#3-a-round-is-stuck) |

**Why these limits.** An alert that comes when nobody has to do anything is soon ignored. So each waits longer than the
system needs to help itself, as the drill measured it:

| Alert | What was measured | So |
|---|---|---|
| `DeloraApiDown`, 2 minutes | a killed API answers again after about 4 s; an upgrade gives running rounds up to 60 s to finish | a crash or an upgrade never raises it |
| `DeloraDatabaseDown`, 1 minute | the API answers again in under a second after the database has started, by itself | whoever is needed is needed soon: without it nobody can sign in |
| `DeloraNoWorker`, 5 minutes | Docker starts a killed worker at once; without a sign of life for 30 s it counts as gone | an upgrade never raises it; no work is lost while jobs wait |
| `DeloraQueueBacklog`, 10 jobs for 15 minutes | ten quick runs take under half a minute, also under load; a round with real training of 20 clients takes about 14 minutes | quick runs never raise it. Ten sessions with real training on one worker do, although nothing is wrong: then raise the number in the rule |
| `DeloraJobsFail`, 3 in an hour | on a full disk every run fails, one after the other, within seconds | one failure can be the fault of one run; three are the fault of the server |
| `DeloraDiskNearlyFull`, under 10% for 10 minutes | a round with 20 real updates takes 13 MB, a quick run 0.6 MB | on a disk of 20 GB that leaves room for 150 rounds, more than a day of training |
| `DeloraErrorRate`, 5% for 5 minutes | no wrong answer among more than 12,000 under load | every value above zero deserves a look; at 5% people notice |
| `DeloraBridgeDown` and `DeloraChainDown`, 5 minutes | a round leaves 2 minutes to commit and 2 to reveal, on the test network 5 each | no alert comes in time to save the round that is open; the bridge says that it is lost. Reports and appeals have three days there, so 5 minutes are soon enough |
| `DeloraBridgeStuck`, 1 minute | - | the bridge has tried already and waits for a person: waiting longer helps nobody |

## Start

Local, one user (no sign-in, loopback only):

```bash
make dev          # API on 127.0.0.1:8000, one worker, the console on :5173
```

Server mode (behind an HTTPS reverse proxy that serves the console and forwards `/api`):

```bash
set -a; . /etc/delora/env; set +a         # DELORA_MODE=server, DATABASE_URL, DELORA_SECRET_KEY, ...
python -m delora_api db upgrade           # once per install and after every upgrade
delora-admin create-user --username alice --role admin   # first install only
python -m delora_api                      # the API (one process)
python -m delora_worker                   # one or more workers, on this or other hosts
python -m delora_bridge run               # only with contracts, and only one: see BRIDGE_RUNBOOK
```

Run them under a supervisor (systemd, or the compose file) that restarts them and sends SIGTERM
to stop them. Start order does not matter: the API waits for the schema and the worker waits for
jobs. The deployment is ready when `/api/v1/readyz` answers 200.

## Stop

Send SIGTERM (`systemctl stop`, `docker compose stop`, Ctrl-C):

- **API:** stops accepting connections, lets open requests finish for up to
  `DELORA_SHUTDOWN_GRACE_S` (30 s), closes the event WebSockets (the console reconnects), exits.
- **Worker:** stops claiming jobs. A Studio session finishes the round it is in and pauses; a
  quick run (Detection Lab job) stops its process, removes its partial round and becomes
  `interrupted`. A job still running after `DELORA_SHUTDOWN_GRACE_S` is marked `interrupted`
  before the worker exits. Interrupted jobs are retried (quick runs start again from round 0)
  or resumed (Studio sessions continue from the next round) in the console.
- **Bridge:** stops at once, also in the middle of a round, and goes on where the chain is when it starts
  again. The deadlines of an open round pass meanwhile.

Set the supervisor's stop timeout above `DELORA_SHUTDOWN_GRACE_S` (for example 60 s), so it does
not kill the process before it has finished.

## Upgrade

1. `delora-admin backup --out /var/backups/delora` and back up `RUNS_DIR`.
2. Stop the workers and the bridge, then the API.
3. Install the new version.
4. `python -m delora_api db upgrade` (server mode refuses an outdated schema: `/readyz` and every
   database route answer 503 `schema-outdated` until this runs).
5. Start the API, the workers and the bridge; check `/api/v1/readyz` and the System page (the schema
   revision equals the code's).
6. Read `CHANGELOG.md` for new settings; `.env.example` lists every variable.

To roll back: stop, reinstall the old version, `python -m delora_api db downgrade <revision>`
or restore the backup from step 1, start.

## Back up and restore

See [BACKUP](BACKUP.md): `delora-admin backup`, then `delora-admin restore <archive> --dry-run`
and `--yes` with the API and workers stopped.

## Import a run from a GPU machine

TinyLlama runs are trained on the lab PC or Colab and arrive as a zip bundle (ADR-018).

1. Check the bundle hash against the one the GPU host printed: `sha256sum BUNDLE.zip`.
2. `delora-admin import-run BUNDLE.zip` (with the same `DELORA_API_RUNS_DIR` as the API). It
   prints the run id, file count and sha256, or `bundle refused: <reason>` and changes nothing.
   A run whose folder name has a dot keeps that name and gets an id with `_` in its place.
3. The run appears in the console within `INDEX_TTL_S` with the Replay tag. Running the same
   command again prints `nothing changed`.
4. A refusal names the problem (unsafe path, link, file type, size, hash, name). Do not edit a bundle
   by hand; pack it again on the GPU host with `scripts/lab_pc/pack_bundle.sh`.

A bundle holds one run with its rounds. The folder of a sweep (`runs/e2_holdout`, `runs/_matrix`) is not one and
is refused with "the bundle holds no round folder"; those are carried over as an archive
([hand-over P7-01](../process/handover/P7-01.md)). A bridge that takes new runs by itself leaves an imported run
alone, because its rounds were judged before; `delora-bridge attach --run RUN` settles it.

## Live runs (nodes on other computers)

How to start one and how a node joins: [LIVE_NODES](LIVE_NODES.md). For the operation of the server:

- Live runs need `DELORA_LIVE_ENABLED=1` for the API and the worker, and a running worker. It prepares
  and judges the rounds.
- **Before stopping or upgrading the server:** nodes that are training go on, and try again when they
  cannot reach the server. A round that is being judged when the worker stops is started again from
  the updates that arrived: press **Start this step again** on the page.
- The keys of the nodes are in the database as hashes. After a restore they are as they were at the time
  of the backup: a key withdrawn later is valid again, so withdraw it once more.
- The files of a run are under `runs/live/<id>`: back them up with the rest of `RUNS_DIR`.
- A key that leaked: press **Withdraw key** at once. It drops the node's update from the open round.

## Incidents

### 1. "API not ready": database check failing

*Seen as:* `/readyz` 503 with `database: fail`; the top bar says **API not ready**; requests answer
503 `schema-outdated`, or 503 `database-unreachable` with a `Retry-After` header.

- `detail: schema at X, code needs Y`: the code was upgraded without the migration. Run
  `python -m delora_api db upgrade`. No restart is needed.
- `detail: database unreachable`: check that PostgreSQL is running, `DATABASE_URL` (host, port,
  password), the network, and the database's own logs. For SQLite: the file's folder must be
  writable by the service user and the disk not full. The API needs no restart: in the drill it answered again
  less than a second after the database had started ([PERFORMANCE](PERFORMANCE.md#failures-on-purpose)).

### 2. No worker online: jobs stay queued

*Seen as:* the top bar says **Worker offline**; quick runs and Studio sessions stay queued;
`/readyz` 503 with `worker: fail` (only when the lab is enabled); `delora_workers_online` is 0.

- Start a worker (`python -m delora_worker` or the supervisor's unit) and read its log.
- A worker that runs but shows a growing heartbeat age on the System page cannot reach the
  database, or is stuck: check its log, then restart it. Its jobs become `interrupted` after
  `JOB_STALE_S` (30 s) and can be retried or resumed.
- A worker exits at once with "database schema is not current": run `db upgrade`.

### 3. A job failed or was interrupted

*Seen as:* a job or session shows **Failed** or **Interrupted**; it is listed under "Recently
failed or interrupted jobs" on the System page.

- Interrupted (worker stopped, killed or lost its heartbeat): press **Retry** (quick run) or
  **Resume** (session). Find out why the worker stopped (its log, the kernel's OOM killer for
  real-mode runs, a deploy).
- Failed: the job's error says why. Search the worker log for its `job_id`. A real-mode run that
  fails for memory needs fewer nodes or a larger worker host.
- In containers each program has a most of memory, so that it cannot take the whole computer. What happens when it is
  reached: a quick run is a program of its own, so only this run ends; it fails with "the computer ended this run, most
  likely because memory ran out". Anything else ends with its container, which starts again within seconds; a session stops at
  its last finished round, and **Resume** goes on. `docker events --since 24h --until 0s --filter event=oom`
  lists when it was, `docker stats --no-stream` shows what each uses now. If the work is right and the computer has more,
  raise `DELORA_WORKER_MEMORY` or `DELORA_API_MEMORY` in `deploy/.env` ([Containers](CONFIGURATION.md#containers)) and
  start the containers again.

### 4. Disk full or runs folder not writable

*Seen as:* `/readyz` `runs_dir: fail`; jobs fail writing rounds; the System page shows little
free space.

- Free space: old Detection Lab runs are under `runs/lab/<job>` and `runs/_lab_jobs/<job>`,
  Studio runs under `runs/studio/<session>` and `runs/studio/_baseline/<session>`. Remove only
  what you have backed up and no longer need; reported experiment runs (`runs/e*`) are evidence
  for the published results (ADR-008) and must stay.
- "not writable": the service user must own `RUNS_DIR`.

### 5. Nobody can sign in, or one person cannot

*Seen as:* the sign-in page refuses everyone, or one user.

- One user gets "too many failed sign-ins": wait 15 minutes, or an Admin presses **Lift lockout**
  on the Users page (`delora-admin unlock --username NAME` from the server).
- The only Admin forgot their password: `delora-admin reset-password --username NAME` on the
  server.
- Everyone is signed out at once: `DELORA_SECRET_KEY` changed (every session is signed with it),
  or the database was restored. Sign in again.
- Sign-in "works" but every next request is 401: the console is served over plain HTTP while
  `DELORA_COOKIE_SECURE` is on (the browser drops the cookie), or the console and the API are on
  different sites (the cookie is `SameSite=Lax`): serve both through one HTTPS origin.
- 429 on sign-in: more than 10 attempts per minute from one address. Behind a proxy, set
  `FORWARDED_ALLOW_IPS` to the proxy's address, or every user shares the proxy's address.

### 6. A run was cut off (power failure, crash, full disk)

The rest of the console works as before; only what was being written is missing.

- Start the same command again. A training run goes on at its last finished round, and inside the
  interrupted round only the missing nodes are trained again.
- A round listed as "No verdicts" although the firewall ran, or the error `unreadable-artifact`:
  the API's log line `unreadable artifact` names the file and the reason. For a
  `round_result.json`, delete that one file and write it again from the round's verdicts with
  `uv run python -m delora_engine.firewall.round_result --backfill runs/ --primary-policy
  policies/<the policy of the run>.yaml` (`make backfill` does it for the default policy). It never
  touches a file that is there.
- The audit log says that a line cannot be read: it is half a line from the moment of the
  interruption. Leave it: the log is evidence and is never edited. The records after it are complete.

## Changelog

- 1.8.2 (2026-12-31): what to do when a container reaches its memory limit (Q-17).
- 1.8.1 (2026-12-29): the words "No verdicts" in the list of rounds.
- 1.8.0 (2026-12-28): why the alerts have these limits; each of them on a running server (P6-10).
- 1.7.0 (2026-12-27): what a bundle may hold; what the API answers while the database is away (P6-08).
- 1.6.0 (2026-12-27): a test fires each alert (P6-10).
- 1.5.0 (2026-12-24): the bridge: where to look, start, stop, upgrade and its three alerts (P5-15).
- 1.4.0 (2026-12-24): containers, log retention and the alert rules (P6-10).
- 1.3.0 (2026-12-24): live runs (ADR-023).
- 1.2.0 (2026-12-23): incident 6, a run that was cut off.
- 1.1.1 (2026-12-23): run names with a dot.
- 1.1.0 (2026-12-17): import a run from a GPU machine (P1-09).
- 1.0.0 (2026-12-13): first version (I-34).
