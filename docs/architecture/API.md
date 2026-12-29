---
title: Read API
status: accepted
owner: Shahbaz
version: 1.32.0
last_updated: 2026-12-30
applies_to: v0.5.0
---

# Read API (`delora-api`)

The operations console (Tier 4) reads run artifacts only through this API. The API is
read-only, binds to loopback by default, and serves only what a run already wrote to disk
(ADR-008). The OpenAPI document is committed as
[`delora-api/openapi.json`](../../delora-api/openapi.json). The dashboard's TypeScript types
are generated from it (`make api-types`, I-16), and a test fails when the document is stale.

```
make api        # uvicorn on 127.0.0.1:8000, interactive docs at /api/docs
make openapi    # regenerate delora-api/openapi.json
make backfill   # write missing round_result.json files for existing runs
```

## Settings

All settings use the `DELORA_API_` environment prefix (for example `DELORA_API_RUNS_DIR`). The
prefix stops generic variables such as `HOST` or `PORT` set by other tools from leaking in.

| Setting | Default | Meaning |
|---|---|---|
| `RUNS_DIR` | `runs` | run artifacts root (read only) |
| `POLICIES_DIR` | `policies` | policy files |
| `ACTIVE_POLICY` | `default.yaml` | policy reported by `/system` |
| `HOST` / `PORT` | `127.0.0.1` / `8000` | bind address |
| `CORS_ORIGINS` | Vite dev `:5173` and preview `:4173`, on `localhost` and `127.0.0.1` | allowed browser origins |
| `LAB_ENABLED` | `false` | Detection Lab job queue (I-15) |
| `LAB_SYNTHETIC_POLICY` | `experiments/lab/synthetic_policy.yaml` | policy of synthetic rounds (IF-API-10) |
| `LAB_REAL_CONFIG` | `experiments/configs/demo_40.yaml` | base config of real lab runs |
| `EVENTS_POLL_S` | `1.0` | artifact tailer interval |
| `CHAIN_RPC_URL`, `CHAIN_ID`, `CHAIN_CONTRACTS`, `CHAIN_REPORTER` | unset | chain tier (M5) |
| `CHAIN_SIMULATED` | `false` | also `DELORA_CHAIN_SIMULATED` |
| `GATES_FILE` | `experiments/gates.yaml` | benchmark gate definitions (IF-API-11) |
| `INDEX_TTL_S` | `2.0` | seconds a RUNS_DIR scan is reused, together with the run list, results, run mode and ground truth worked out from it; every event ends it early. For a run or a round that the scan does not have, the folder is looked at again (at most every 0.25 s) before the answer is 404 |
| `MODE` | `local` | `local`: migrations applied at start; `server`: the API and worker refuse an outdated schema (503 `schema-outdated`) until `python -m delora_api db upgrade` (I-27) |
| `DATABASE_URL` | `sqlite:///data/delora.db` | job queue and studio database; `postgresql://…` is supported (I-27) |
| `WORKER_CONCURRENCY` | `1` | jobs one worker runs at once, 1 to 16 (I-27) |
| `JOB_HEARTBEAT_S` | `5.0` | seconds between worker heartbeats (I-27) |
| `JOB_STALE_S` | `30.0` | a running job whose heartbeat is older becomes `interrupted` (I-27) |
| `JOB_EVENTS_POLL_S` | `0.1` | seconds between the API's reads of new `job_events` rows (I-27) |
| `ONE_CORE` | `true` | the threads of the API stay on one processor core, on Linux ([ADR-029](adr/ADR-029-many-open-pages.md)) |
| `SECRET_KEY` | unset | server mode: signs session cookies; refused when unset, under 32 characters or a placeholder (I-33) |
| `SESSION_IDLE_S` | `43200` | server mode: idle sign-out after this many seconds (I-33) |
| `COOKIE_SECURE` | `true` | server mode: `Secure` cookie named `__Host-delora_session` (I-33) |
| `LOG_LEVEL` | `INFO` | JSON log level (I-34) |
| `SHUTDOWN_GRACE_S` | `30` | SIGTERM drain time of the API and the worker (I-34) |
| `METRICS_TOKEN` | unset | server mode: bearer token for `/metrics`; unset: 404 (I-34) |
| `LIVE_ENABLED` | `false` | nodes on other computers may join a run (IF-API-24, ADR-023) |
| `LIVE_CONFIG_DIR` | `experiments/live` | training settings of live runs, one file per model |
| `LIVE_MAX_UPDATE_BYTES` | `67108864` (64 MiB) | largest update a node may send |

`LAB_ENABLED` is also read from `DELORA_LAB_ENABLED`, the name the console prints (I-21), and
`LIVE_ENABLED` from `DELORA_LIVE_ENABLED`.
`MODE`, `DATABASE_URL` and `WORKER_CONCURRENCY` are read from `DELORA_MODE`, `DATABASE_URL` and
`DELORA_WORKER_CONCURRENCY` (or with the `DELORA_API_` prefix); the I-33 settings from
`DELORA_SECRET_KEY`, `DELORA_SESSION_IDLE_S` and `DELORA_COOKIE_SECURE`. Every variable is listed in
[CONFIGURATION](../ops/CONFIGURATION.md).

## Conventions (all routes)

- **IF-API-0: errors.** Every error is RFC 9457 `application/problem+json` with the fields
  `type`, `title`, `status`, `detail`, `instance` and `request_id`. `type` is a URN
  (`urn:delora-shield:problem:<slug>`). Slugs: `unknown-experiment`, `unknown-round`,
  `round-result-missing`, `audit-missing`, `audit-mismatch` (409), `not-found`, `validation`
  (422), `too-large` (413), `removed` (404: the run was removed while the answer was being read),
  `unreadable-artifact` (500), `internal` (500), `database-unreachable` (503 with `Retry-After`: the
  database is away, starting or has no connection free; the log names only the kind of error). Error
  bodies never contain stack traces, file system paths or addresses.
- **What a route can answer.** `openapi.json` names every status of every route, with the slug of each
  reason, so a client can be written from it alone. What all routes share (sign-in, role, another
  website, size, form, rate, database) stands once under `components/responses`. The API's tests look
  up every refusal that they get, so an answer that is not described fails the test that got it.
- **Limits.** Every number, text and list has a limit, and the OpenAPI description names it
  (`delora_api.inputs`). A request holds at most 1 MiB, a node's update `LIVE_MAX_UPDATE_BYTES`; more is
  413 `too-large`. A value outside its limits is 422 `validation`: `detail` names the first five fields
  and the reason for each, and never repeats what was sent. Names that people type hold no control
  characters and none that change the reading direction.
- **Files that cannot be read.** A run that was cut off (a power failure, a full disk) can leave
  half a file or half a line. Lists leave it out and go on, so one bad file never hides the other
  runs: a round whose `round_result.json` cannot be read is listed with `result_available: false`,
  and only a request for that round is answered with `unreadable-artifact`, the file name and the
  reason. The log names each such file once per version (`unreadable artifact`, `unreadable audit
  line`).
- **Request id.** A valid incoming `X-Request-ID` (`[A-Za-z0-9._-]{1,64}`) is reused;
  otherwise a new UUID4 hex is assigned. It is returned in the `X-Request-ID` header and in
  every problem body.
- **Logs.** Each request writes one JSON line on stderr: `request_id`, `user_id`, `method`,
  `path`, `status`, `duration_ms`. Every other line written while handling a request carries its
  `request_id` (and `user_id` once known); worker lines carry `job_id`. Values of keys naming a
  credential are written as `[redacted]`. uvicorn's own lines use the same formatter (I-34).
- **Ids, not paths.** RUNS_DIR is scanned into an index (`delora_api.index`). A request names
  an id (`^[A-Za-z0-9_-]{1,64}$`), and the id is looked up in that index. No request value is
  ever joined into a path. Folders starting with `_` or `.` (`_labels`, `_shared`, `_logs`) and
  symbolic links are never indexed. Every indexed path is checked to lie inside RUNS_DIR.
  Unknown or invalid ids return 404.
- **Experiment ids.** A folder of rounds directly under `runs/<exp>/` gets the id `<exp>`. A
  sweep variant `runs/<exp>/<variant>/` gets `<exp>--<variant>`. In both, every character
  outside `[A-Za-z0-9_-]` becomes `_`: `runs/p2_07_v3_fw_r0.2-s14` gets the id
  `p2_07_v3_fw_r0_2-s14`, and `runs/e2_detection/backdoor-r0.4-a0.5-s0` gets
  `e2_detection--backdoor-r0_4-a0_5-s0`. `experiment` and `variant` keep the folder names.
- **No ground truth.** Only the evaluation endpoint (I-14) may read `_labels/`. A test asserts
  that no other response contains label keys or label values (ADR-006).
- **No absolute paths** in any response. File references are relative to RUNS_DIR.
- **Names (ADR-030).** In local mode the API answers only to `localhost`, loopback addresses and the names in
  `DELORA_API_LOCAL_NAMES`. A request with any other name in `Host` gets 421 `unknown-name`, a WebSocket is closed before
  it opens. Server mode does not look at the name.
- **Access (I-33).** Every route and the events WebSocket pass one dependency, `authorize`,
  which looks the route's operation id up in `delora_api.auth.roles.ROUTES` (a route missing
  from the table is refused). In local mode the caller is the single local Admin. In server
  mode, in this order: a cross-site `Origin` is refused (403 `origin-not-allowed`); no valid
  session gives 401 `unauthenticated`; a role below the route's gives 403 `forbidden`; an unsafe
  method without the session's `X-CSRF-Token` header gives 403 `csrf-failed`; a job-creating
  route past 30 per minute per user gives 429 `rate-limited` with `Retry-After`. The WebSocket
  is closed with code 1008 instead.
- **Headers (I-33).** Every response carries `X-Content-Type-Options: nosniff`,
  `Referrer-Policy: no-referrer`, `X-Frame-Options: DENY`, `Cross-Origin-Opener-Policy`,
  `Cross-Origin-Resource-Policy`, `Permissions-Policy`, `Cache-Control: no-store` and the CSP
  `default-src 'none'; frame-ancestors 'none'` (the session report sends its own CSP that allows
  only its hashed stylesheet). Server mode adds `Strict-Transport-Security` and turns off
  `/api/docs` and `/api/openapi.json`.

## Endpoints (`/api/v1`)

| Id | Route | Response model | Source artifacts |
|---|---|---|---|
| IF-API-1 | `GET /health` | `Health` | none (RUNS_DIR readability) |
| IF-API-2 | `GET /system` | `SystemInfo` | all round `manifest.json`, active policy file |
| IF-API-3 | `GET /experiments` | `ExperimentList` | round `manifest.json`, `round_result.json` |
| IF-API-4 | `GET /experiments/{id}/rounds` | `RoundList` | same, per experiment |
| IF-API-5 | `GET /experiments/{id}/rounds/{round}` | `RoundDetail` | `round_result.json`, sha256 of `manifest.json` |
| IF-API-6 | `GET /experiments/{id}/rounds/{round}/clients` | `ClientList` | audit log lines of the round's primary run |
| IF-API-7 | `GET /experiments/{id}/rounds/{round}/projection` | `Projection` | update files via `stage1_spectral.client_matrix()`; cache `projection.json` |
| IF-API-21 | `GET /runs/{run_id}/attacks` | `RunAttacks` | the audit log of every round, joined with the simulator's labels or the Studio's designated roles; the slashes of IF-API-25 |
| IF-API-8 | `GET /experiments/{id}/clients/{client}/history` | `ClientHistory` | audit log, primary run of every round |
| IF-API-9 | `GET /experiments/{id}/audit` | `AuditPage` | audit log lines (all runs of the entry); `round_result.json` for which scoring is current |
| IF-API-22 | `GET /experiments/{id}/rounds/{round}/lineage` | `RoundLineage` | round `manifest.json`, the record of the merge, the adapters (hashed again), the audit log |
| IF-API-23 | `GET /experiments/{id}/audit/export` | CSV or JSONL file | as IF-API-9 |
| IF-API-10 | `GET /policies`, `GET /policies/{version}` | `PolicyList`, `PolicyDetail` | `POLICIES_DIR/*.yaml`, `LAB_SYNTHETIC_POLICY`; first audit use |
| IF-API-11 | `GET /results` | `Results` | `runs/<exp>/results.json`, `experiments/gates.yaml` |
| IF-API-12 | `GET /experiments/{id}/rounds/{round}/evaluation` | `RoundEvaluation` | `_labels/` via `evaluation/detection.py` (simulated rounds only) |
| IF-API-13 | `WS /ws/events?since_seq=N` | `Event` ([TELEMETRY_EVENTS.md](TELEMETRY_EVENTS.md)) | broadcaster: artifact tailer + lab hooks |
| IF-API-14 | `POST/GET /lab/jobs`, `GET/DELETE /lab/jobs/{id}`, `POST /lab/jobs/{id}/retry` | `LabJob`, `LabJobList` | `jobs` table; lab output under `runs/lab/<id>` |
| IF-API-20 | `POST/GET /experiments/{id}/probes`, `GET /probes/{id}` | `ProbeJob`, `ProbeList` | `jobs` table (kind `probe`); the run's `manifest.json` and `round-*/global_out.safetensors` |
| IF-API-15 | `GET /chain/status` | `ChainStatus` | configuration, else what the bridge wrote down (no RPC call) |
| IF-API-25 | `GET /chain/rounds`, `GET /chain/rounds/{run_id}/{round_id}`, `GET /chain/slashes` | `ChainRoundPage`, `ChainRoundDetail`, `ChainSlashes` | the bridge's tables `chain_*` (no RPC call) |
| IF-API-16 | `GET /capabilities` | `Capabilities` | engine and attack registries, settings, worker heartbeats |
| IF-API-17 | `/studio/...` (presets, scenarios, nodes, sessions, results) | `Scenario`, `Session`, `Scoreboard`, ... | `scenarios`, `nodes`, `sessions`, `session_rounds` tables; rounds under `runs/studio/<session>` |
| IF-API-19 | `GET /healthz`, `GET /readyz`, `GET /admin/system`, `GET /metrics` (no prefix) | `Liveness`, `Readiness`, `SystemStatus`, Prometheus text | database, worker heartbeats, RUNS_DIR (I-34) |
| IF-API-18 | `/auth/...`, `/me/preferences`, `/admin/users`, `/admin/user-actions` | `Me`, `Preferences`, `UserList`, `UserActionPage` | `users`, `auth_sessions`, `user_actions` tables (I-33) |
| IF-API-24 | `/live/...` (live runs, their nodes, and what a node's program asks and sends) | `LiveRunDetail`, `LiveRunList`, `LiveNodeKey`, `NodeTask`, `NodeReceipt` | `live_runs`, `live_nodes`, `live_updates` tables; rounds under `runs/live/<id>` (ADR-023) |

### IF-API-2: system stamp and run mode

`run_mode` is derived from the round manifests, never configured:

- `SINGLE_HOST_SEQUENTIAL_SIMULATION`: at least one round exists, every round manifest is
  simulated (as defined for `round_result.simulated`, IF-ENGINE-4), and every manifest carries
  the `environment` stamp of the same host (platform, processor, Python). The version of the Linux
  kernel is not compared: a system update changes it without changing the machine. The simulator
  (`delora_client.simulation.round`) trains a round's clients one after another in one
  process, with per-client times under `timing_s["client:<id>"]`. So a single environment
  stamp across simulated manifests means one host ran the clients sequentially. The value says
  that measured times are sequential CPU times on one machine. They are not times from a
  deployment with concurrent clients.
- `MIXED`: some manifests are not simulated, or the manifests come from more than one host. An
  imported run counts as another host even when its stamp looks the same.
- `NO_RUNS`: no round manifests yet.

`run_mode_evidence` gives the counts behind the decision. `host` is the environment stamp of the
latest round (null if there is more than one host). `active_policy` gives the file, version, canonical hash
and decision rule. `chain` is `{"status": "not_deployed", "milestone": "M5"}` until Tier 3
exists.

### IF-API-3/4: experiments and rounds

`ExperimentSummary`: `id`, `experiment`, `variant`, `round_count`, `rounds_with_result`,
`last_run_utc` (latest manifest `created_utc`), `simulated` (any round), `lab` and `lab_mode`.
`lab` is true when a round manifest says `lab: true`, which Detection Lab jobs write (IF-API-14).
`lab_mode` is that manifest's `mode` (`synthetic` or `real`), and null for experiment runs.
`source` is `imported` when the run folder (or, for a sweep variant, its experiment folder) holds
the `import.json` that `delora-admin import-run` writes, else `local`; `imported_utc` says when.
An imported run is a replay of a completed run made on another machine (ADR-018); the console
marks it with the Replay tag and banner and never presents it as live.
`probe_available` is true for a causal-LM run (its `manifest.json` names a `causal-lm` model)
with at least one saved global adapter: such a run can be probed (IF-API-20).
`model` is the open-source model the clients trained, by its registry name (`distilbert`,
`tinyllama`). It is null when the updates were generated or the run does not name a model.
`RoundSummary` repeats the round's `round_result.json` headline fields. When the result file is
missing, it reports `result_available: false` with nulls; it never guesses.

### IF-API-5: round detail

`result` is the round's `round_result.json` (IF-ENGINE-4) returned unchanged, plus
`manifest_sha256`. A round without the file returns 404 `round-result-missing`, and the detail
names the backfill command.

`aggregate` is evidence that the round's updates were merged, or null when no such artifact
exists. It reads `lab_aggregate.json` (a Detection Lab merge of the ALLOWed updates: `method`,
and the counts `included` and `excluded`) or, failing that, the simulator's
`global_out.safetensors` (with `method` from the manifest's `simulation.aggregator`). It reports
what the files say. For a run trained from the command line the counts come from its
`federated_state.json`, which holds the ids of the merged clients after every round. Federated runs (P1-07) merge only the ALLOWed updates with
`simulation.aggregator`, which is the trimmed mean in the P2 and P3 runs, and Studio sessions
merge them with the trimmed mean (the firewall-in-the-loop merge, FR-8, P3-03).

### IF-API-6: clients

Rows come from the experiment's `audit.jsonl`, filtered to the lines whose `run_tag` and
`round_id` match `round_result.run_tag`. Only the primary run is returned; comparison runs
(the v1 side-by-side run, E-4 variants) are excluded. The log is append-only, so when a run was
repeated the last line per client wins. The rows must agree with `round_result.json` on client
count, verdict counts and policy hash. If they do not, the API returns 409 `audit-mismatch`
rather than choosing a side.

| Field | Meaning |
|---|---|
| `verdict`, `stage` | engine verdict and the stage that decided it |
| `stage0` | `{passed, rules}`; `rules` are the failed Stage 0 rules as `CODE detail` |
| `spectral_flag` | Stage 1 flagged the client (an `S1:` reason; a Stage 2 BLOCK keeps Stage 1's reasons); null when Stage 0 rejected it first |
| `temporal_flag` | Stage 2 changed the verdict (BLOCK, or QUARANTINE by probation); false when Stage 2 ran and did not; null when the record's policy has no `stage2` block (ADR-019) |
| `scores`, `reasons` | as written by the engine (`projected_peer`, `class_energy`, `peer`, ...) |
| `policy_version`, `policy_hash`, `evidence_hash`, `timestamp` | audit identity |
| `attribution` | suspected attack of a flagged client, from `extra.attribution` (FR-14, ADR-017): `payload`, `coordination`, `ring_id`, `ring_size`, `first_flagged_round`, `confidence` (a margin between rule scores, not a probability), `layers`; null when the client was not flagged or the record's policy has no attribution rules. The raw features stay in the audit record. |

### IF-API-21: attack monitor

`run_id` is the experiment id. The API joins each round's verdicts and attribution with the ground
truth; the engine never sees it (ADR-006). Role: Viewer, as for the evaluation overlay.

| Field | Meaning |
|---|---|
| `truth` | `simulator_labels`, `studio_roles` (this database's Studio session) or `none` (not simulated, or unknown to this database) |
| `definition` | how recall and honest FPR are counted; the two sources differ: Studio counts REJECT as caught and a sleeper as malicious in every round |
| `attacks` | attack name and the settings it uses; for a Studio run only the settings all its nodes share |
| `rounds[].recall`, `honest_fpr` | the numbers of `getEvaluation` or of the session's scoreboard, unchanged |
| `rounds[].recall_count`, `honest_fpr_count` | the counts behind them (`k` of `n`) with a 95% Wilson interval |
| `rounds[].threshold` | as in the round's result |
| `rounds[].score_key` | which client score `clients[].score` is: the one the threshold is compared with, or the spectral score when the threshold belongs to the whole round (decision rule v1); null when Stage 1 did not run |
| `rounds[].attackers` | clients made to attack, also in a round no firewall judged; null without ground truth |
| `rounds[].cta`, `asr` | from the run's `results.json`, from `federated_state.json` while it trains, or the session's evaluation; null when not measured |
| `rounds[].clients[]` | verdict, `score` (named by `score_key`), `actual` (`honest` or the attack name), `attacking`, `attribution`, `attribution_outcome` (`correct`, `incorrect`, `not_identified`, `false_alarm`) |
| `first_detection_round`, `rounds_to_detection` | first round in which an attacking client was quarantined or blocked |

A round no firewall judged is listed with no clients. When its manifest says simulated, the
simulator's labels still say how many clients attacked in it, and with which attack; the rates stay
null, because nothing was caught or missed. The same holds for a round of a Studio session that is
still under way.

`stake` says what the contracts did with the run: rounds settled of all the bridge knows, the DLORA each
client lost, and what was burned and shared out. It is null for a run that no bridge settles.

### IF-API-7: projection

The engine's own builder `stage1_spectral.client_matrix()` produces the matrix, using the
representation and centring from `round_result.json`. Only clients that passed Stage 0 are
included; the rest are listed in `excluded`. The matrix goes through scikit-learn
`PCA(n_components=3, svd_solver="full", random_state=0)` applied to the centred unit rows.
`normalised` is `raw / max|raw|` over all clients and axes, so the cloud fits in [-1, 1] and
keeps its shape. The result is cached as `<round>/projection.json` under `input_hash`, which is
the sha256 of the update file hashes, the round_result.json hash and every setting (including
the scikit-learn version). Any change misses the cache. If RUNS_DIR is read-only, the result is
served with `cache: disabled`. Runs with the `product` representation return 422
`projection-unsupported`, because Stage 1 never materialises product rows (it only uses their
Gram matrix).

The extraction of `client_matrix()` from `analyse()` is behaviour-preserving. Twelve golden
Stage 1 reports recorded before the refactor are reproduced bit for bit
(`delora-engine/tests/test_stage1_client_matrix.py`). A real E-2 round
(`backdoor-r0.4-a0.5-s0`) also gave the same report digest before and after, under both default
and single BLAS threads.

### IF-API-9: audit pagination

`cursor` and `line` are positions in the append-only audit log, counted from 0. The console and the CSV
file show line numbers for people, counted from 1: position 0 is line 1. `limit` defaults to 50
(maximum 200). `next_cursor` is the line of the first record of the next page, or null at the
end. Lines are never rewritten, so following `next_cursor` never skips or repeats a record,
even while new lines are appended. Filters: `verdict`, `client_id`, `round`, and `reason_code`
(the first token of a reason, for example `S1:SKEW_PROJECTED_PEER`). A sweep variant sees only
the lines whose `run_tag` starts with its variant name.

`order=desc` returns the newest records first. The cursor then means "the records before this line",
so paging back stays exact while new lines arrive. The default, `asc`, is unchanged.

A round can be scored more than once, with another policy or the same one, and the log keeps every
scoring. `current` says which record the round's result counts: the last line per client of the
`run_tag` that `round_result.json` cites. This is also the record the client list shows. `false`
marks an earlier scoring, `null` a round without a result. `scoring=current` leaves the earlier
scorings out; `policy=0.3.0` keeps one policy version. `total` counts the records that match on all
pages, `earlier` those of them that belong to an earlier scoring, and `policies` lists the versions
the run's records cite. `unreadable` lists the lines, numbered like `line`, that are not a record,
such as half a line after a power cut: an evidence log never leaves something out in silence.

### IF-API-23: the audit log as a file

The same filters and `order` as IF-API-9, without pages: every record that matches. Role: Analyst;
the export is written to the user activity (`export.audit_log`).

- `format=csv` holds the columns named in `columns` (all when left out), in that order, under the
  headings of the console's table. `Line` counts from 1, as an editor does. Hashes and scores are complete, times are UTC. Text that a
  spreadsheet would run as a formula starts with an apostrophe.
- `format=jsonl` holds each record byte for byte as the firewall wrote it.

### IF-API-22: how a model was made

`RoundLineage` follows the open-source model to the adapter a round made. It reads what the run wrote
down and no ground truth: neither the labels nor the simulator's notes on an attack.

| Field | Meaning |
|---|---|
| `model` | registry name, Hugging Face id, commit and sha256 of the weights file. The last two are null for runs made before they were recorded |
| `generator` | what made the updates of a synthetic run; `model` is then null |
| `dataset`, `lora_r`, `lora_alpha` | from the manifest |
| `start_cta`, `start_asr` | accuracy and attack success before the first round |
| `steps[]` | one per round: the adapter it started from, the one it made, `merge`, `method`, how many of the nodes were merged, accuracy and attack success where measured |
| `steps[].judged` | the round has the firewall's verdicts |
| `steps[].merge` | `allowed`: what the firewall allowed was merged. `unscreened`: every update was merged and no firewall decided (V-1). `none`: nothing was merged, so the round made no new model |
| `steps[].merged` | how many updates are in the new model. 0: the round was to be merged, but nobody was let in, or too few for a robust merge; `method` then says why, where the run recorded it. null: the round only tested the firewall, or it has not been judged |
| `steps[].continues` | whether the round started from exactly the model the round before it left behind, by content hash |
| `nodes[]` | per client of the round: sha256 of its update, samples, training time, verdict, reasons, and `merged` |

`content_sha256` is worked out again from the numbers in each adapter. `intact` is false when it
differs from the one written into the file when it was saved. A real quick run saves the model each
round made, like every other run; runs made before 2026-12-23 did not, and `made` is null for them.

| Field | Meaning |
|---|---|
| `under_way` | the nodes of this round are still training, or the firewall is at work: nobody has judged it yet. `nodes[]` then lists those that have finished, without a verdict, and `expected` says how many take part, where that is known |
| `abandoned` | the round ended before the firewall judged it: somebody stopped it, or the computer went off. `nodes[]` and `expected` say how far it came |
| `live` | the nodes are programs on other computers (IF-API-24). The server does not know their data: samples and seconds are what the nodes say |

Whether somebody still works on a round is known from the session, the live run or the quick run it
belongs to. A run from the command line has no such record: an hour without a new file counts as
abandoned.

A round without verdicts is answered from the update files that have arrived: their hash, the samples
and the training time. The simulator's own notes on an attack are never read for it (ADR-006).

### IF-API-10: policies

Each `*.yaml` in POLICIES_DIR is returned as validated JSON with its canonical hash.
`effective_since` is the timestamp of the first audit record anywhere in RUNS_DIR that cites
the hash, or null if no run has used the policy yet. It is derived from artifacts, not
declared. Versions are matched against `^\d+\.\d+\.\d+$`.

`can_quarantine` is false for a measurement policy such as `tinyllama.yaml` 0.6.0: its rule computes
every score, but no value can pass the thresholds. JSON has no infinity, so `content` shows such a
threshold as null; `infinite` names it with its sign.

Rounds from the synthetic generator cite the policy in LAB_SYNTHETIC_POLICY. It is calibrated on that
generator and is not one of the policies in POLICIES_DIR, so it stands beside the list, in
`synthetic`, and `GET /policies/{version}` answers it like the others with `synthetic: true`. When
both have the same version, the one in POLICIES_DIR is answered.

### IF-API-11: results and gates

Series come from the experiment runner's `results.json` rows (never from figures):

- precision, recall and honest FPR against attacker ratio, pooled per ratio, for E-2 and the
  E-2 holdout;
- V-1 ASR and CTA against round, per aggregator and Sybil ratio;
- the maximum Stage 1 time per client count.

`comparisons` holds the held-out aggregator comparison (P2-08): per attack, ratio and method the mean,
lowest and highest value over the seeds of ASR, CTA, attackers left out and honest clients left out.
A value is null when it does not apply or when a seed did not measure it.

A rate carries its count: `count` on gates and on the points of a series, `recall_count` and
`honest_fpr_count` on comparisons. Each is `k` of `n` with the 95% Wilson interval of
`delora_engine.evaluation.stats`, the same as in [RESULTS](../results/RESULTS.md). It is null for a
time and for a rate whose run did not record its count (V-1). A gate also names its `metric`, the
`rounds` it is measured over and, when it takes the worst of several, the attacker `ratio` it comes
from.

Only rows scored with the gates file's `policy` count as "the firewall"; `policy_version` is that
policy's version. Each series carries
its source: the experiment, the results file and the manifest sha256. An experiment whose
`manifest.json` says `lab: true` is skipped, so Detection Lab runs never appear here.

Gates are defined in `experiments/gates.yaml`: id, name, target, unit, comparison
(`lt`/`le`/`gt`/`ge`), `target_origin` and a `measure`. `status` is `pass` or `missed` only
when a value was measured. Otherwise it is `not_measured`, never `pass`. The current gates are:

- Stage 1 under 2.0 s (NFR-1);
- FedAvg ASR above 90% at 40% Sybils (proposal, baseline);
- ASR below 1% with the firewall (proposal; not measured until filtered aggregation exists);
- honest FPR 0% at alpha 0.1 (proposal);
- the ADR-012 pre-registered holdout criteria.

The proposal gives no numeric clean-accuracy target, so there is no CTA gate yet (open
question).

### IF-API-12: evaluation (ground truth)

This is the only route that reaches `_labels/`, and it does so only through
`delora_engine.evaluation.detection` (ADR-006). It answers only for rounds whose manifest is
simulated: the `simulated` flag, or a simulator manifest from before the flag existed (see
IF-ENGINE-4). Any other round returns 404 `evaluation-unavailable`. The response carries
`overlay: "simulation_ground_truth"`, each client's role next to the engine verdict, and
precision, recall, F1 and honest FPR from `evaluate_experiment` for the primary run. Undefined
ratios are null.

### IF-API-14: Detection Lab jobs

This route is off unless the API was started with `DELORA_LAB_ENABLED=1`. While it is off,
every lab route returns 403 `lab-disabled`, and the detail gives that command.

Since I-27 jobs live in the database ([ADR-013](adr/ADR-013-db-job-queue.md)). `POST` inserts a
`queued` row; a job worker (`python -m delora_worker`, `make worker`) claims it and runs it in a
child process (`python -m delora_api.lab.worker`). One lab job runs at a time: the row holds the
unique `slot` column until it finishes, so a second `POST` returns 409 `lab-busy` naming the job in
progress, across any number of API processes. A job waits in `queued` while no worker runs;
`GET /capabilities` then reports `lab.worker_online: false`.

Statuses: `queued`, `running`, `succeeded`, `failed`, `cancelled`, `interrupted`. The worker
writes a heartbeat every `JOB_HEARTBEAT_S`. A running job whose heartbeat is older than
`JOB_STALE_S` (the worker was killed), or whose worker received SIGTERM, becomes `interrupted`:
its partial rounds are deleted and `lab.job.finished` is sent with that status.
`POST /lab/jobs/{id}/retry` (202) puts an interrupted job back in the queue with `attempt` + 1;
any other status, or another job holding the slot, returns 409 (`not-retryable`, `lab-busy`).
Jobs, and their events, survive an API restart.

The request body (`LabJobRequest`, strict):

- `mode`: `synthetic` or `real`;
- `n_clients`: 5 to 20;
- `attacker_ratio`: 0.1 to 0.6, a multiple of 0.1;
- `dirichlet_alpha`: one of 0.1, 0.5 or 1.0;
- `attack`: `backdoor`, `noise` or `sign_flip`;
- `rounds`: 1 to 5;
- `seed`.

A `real` job trains the model of `LAB_REAL_CONFIG`. When that model needs a GPU
(`ModelSpec.gpu_required`, tinyllama) and this host has no CUDA, `POST` returns 422
`model-needs-gpu` and nothing is queued; real Studio sessions and comparisons answer the same
(P1-07, ADR-018). Synthetic jobs are not affected.

The two modes:

- **synthetic**: rows come from `delora_engine.evaluation.synthetic`, the I-11 test generator
  (the DR-002 testbed), moved there unchanged. `delora_api.lab.scenario` composes them: honest
  clients share a weak task direction, backdoor Sybils share a trigger direction, `noise`
  scales rows up 5x, and `sign_flip` negates them. Only the firewall runs, with
  `experiments/lab/synthetic_policy.yaml`: decision rule v1, calibrated by
  `experiments/lab/calibrate_synthetic.py` at p99 + 0.02 of 40 all-honest synthetic rounds. A
  20-client, 2-round job takes about 1.4 s.
- **real**: the existing simulator (`build_setup`, `SimContext`, `simulate_rounds`, the same
  calls `python -m delora_client.simulate` makes) runs with a config generated from
  `experiments/configs/demo_40.yaml`. Then the coordinator class references and the firewall
  run with the active policy. This takes minutes per round on the laptop.

Every lab round manifest carries `lab: true`, `mode` and `simulated: true`. Ground truth goes
to `runs/lab/<id>/_labels`, so the evaluation overlay works. The aggregate step runs FedAvg over
the ALLOWed updates (engine aggregator) and writes `lab_aggregate.json`. `GET` returns status,
progress (0 to 1; in real mode training is the first half and the rounds are the second, and it never
falls), the current step, the last 200 log lines and the result id `lab--<id>`.
`DELETE` cancels: a queued job is cancelled at once; for a running job the worker stops its child
process (the API waits up to 15 s for it, then cleans up itself) and removes `runs/lab/<id>`, so
no partial round remains. Lab runs never appear in `/results`.

The worker records each progress line as a `job_events` row; the API relays new rows to the
events WebSocket (IF-API-13) every `JOB_EVENTS_POLL_S`, after refreshing the run index.

### IF-API-20: behaviour probe (P1-10)

`POST /experiments/{id}/probes` (Operator; 202) queues a probe of the run's global adapter. Body:
`{"round": "final" | "round-NNN"}` (`final`, the default, is the last round with a
`global_out.safetensors`). The prompts are fixed (`delora_common/probe_prompts/ag_news.yaml`,
two short news items per label, written for the probe); the trigger and target come from the
run's manifest. Each item is asked clean and, when the run has a backdoor and the item's label is
not the target, again with the trigger inserted first. Nothing in the request can change the
prompts, the trigger or the target.

A worker claims the job (kind and slot `probe`: one probe at a time; a second `POST` while one is
queued or running is 409 `probe-busy`; lab jobs hold their own slot and are not blocked). It loads
the run's model (4-bit on CUDA, fp32 on CPU), attaches LoRA, loads the adapter and, per prompt,
decodes greedily (`max_new_tokens`, 4) and ranks the label words. Between prompts it honours a
worker stop (status `interrupted`, retryable through the queue) and a cancel. The result is the
job's summary, `ProbeResult`: model, round, adapter sha256, device, `slow` (a GPU model answered
on CPU), trigger and target word, `clean_correct`/`clean_total`,
`triggered_to_target`/`triggered_total`, load and total seconds, and per prompt `ProbeItem`
(text, answer, label ranked first, `target_in_response`, latency).

Refusals, all before anything is queued: 404 unknown run; 422 `probe-unsupported` (no manifest,
or a model that is not a causal LM, e.g. DistilBERT runs); 422 `probe-no-adapter` (no saved
global adapter for that round); 422 `model-not-available` (the hub is offline, `HF_HUB_OFFLINE`,
and the model is not in the local cache). A TinyLlama probe on a host without CUDA is allowed and
marked `slow: true`. `GET /experiments/{id}/probes` lists the run's probes, newest first, with the
one holding the slot; `GET /probes/{id}` returns one. Like the lab, the probe routes return 403
`lab-disabled` unless `DELORA_LAB_ENABLED=1`. The finish event `probe.job.finished` stays in the
database (not a public event); the console polls the list every second while a probe is active.

### IF-API-16: capabilities

`GET /capabilities` says what this deployment can do, so the console reads it instead of
hardcoding it (I-27):

| Field | Source |
|---|---|
| `stages` | `delora_engine.capabilities`: Stage 0 and Stage 1 available; Stage 2 `available: true` when the engine reports it implemented (`stage2_temporal.IMPLEMENTED`, true since P3-01), otherwise its milestone (M4). Available means the engine can run it; it runs only under a policy with a `stage2` block |
| `attacks` | `delora_client.attacks.attack_catalog()`: id, label, description, `implemented`, milestone, and each parameter as JSON schema (type, default, range or enum) |
| `aggregators` | the engine's aggregators and their availability |
| `run_modes` | `synthetic`, `real` |
| `models` | the registry's base models (test-only models omitted): `id`, `hf_id`, `task`, `gpu_required`, `live` (Lab and Studio can train it here) and `imported_only` (on this host its runs exist only as imports) (P1-07) |
| `lab` | `enabled`, `worker_online`, modes, `real_model` and `real_available` (false when the real-mode model needs a GPU this host lacks), the attack ids a lab job accepts, and `limits` derived from `LabJobRequest` validation |
| `studio` | `enabled` (the lab switch, `DELORA_LAB_ENABLED`), `milestone: null`, modes, `limits` (60 synthetic nodes, 20 real nodes, 20 rounds, local `sample_count` 10 to 2000, `dirichlet_alpha` 0.1, 0.5, 1.0, `seed`, 120 characters for a name, 256,000 for a file), the preset ids (I-29) and `comparison_arms` (id, label, aggregator, firewall, trimmed-mean β; I-32) |
| `auth` | `mode`: `none` in local mode (loopback, no sign-in), `password` in server mode; `roles` (viewer, analyst, operator, admin); `idle_timeout_s` (server mode) (I-33) |
| `chain` | `available`, `mode` and `network` from IF-API-15 |

`deployment_mode` is `MODE`.

### IF-API-17: Studio

The Studio builds a network node by node and runs it round by round (I-28, I-29;
[ADR-014](adr/ADR-014-roster-execution.md)). Its routes live under `/api/v1/studio` and share the
lab switch: with `DELORA_LAB_ENABLED` off every route returns 403 `studio-disabled`. Rounds run in
the job worker (job kind `studio`), so `make worker` must be running.

**Nodes.** A node is `RosterNode` from `delora_client.simulation.roster`; the API validates with the
same model the simulator uses. `node_id` matches `^[A-Za-z0-9_-]{1,32}$`. `designated_role` is
`honest` or `malicious`. `join_round` (default 0) and `leave_round` (exclusive, optional) bound its
rounds. `profile`:

- honest: `sample_count` (10..2000, default 200), `data_profile` (`iid`, or `dirichlet` with
  `alpha`);
- malicious, in addition: `attack` (an implemented attack from `/capabilities`; nothing else is
  accepted), `attack_params` (only that attack's parameters, in their ranges), `ring_id`,
  `start_round` (a sleeper: honest until then), `identity_rotation` (a new submitted id in every
  round it attacks).

Members of one ring must share the attack, trigger and target label. Invalid nodes return 422
(`invalid-roster`, or `validation` when the body itself fails the model). A scenario holds at most
60 nodes in synthetic mode and 20 in real mode (422 `limit-exceeded`); a session runs at most 20
rounds.

**Designated roles stay in the Studio database** (scope lock 6). The engine is given the round
folder and the policy only. Update files, manifests, `round_result.json` and `audit.jsonl` carry
the submitted ids and no role, ring or profile. A Studio round writes no `_labels` folder, so
IF-API-12 has no evaluation for it; the scoreboard below is the Studio's ground-truth view.

| Route | Does |
|---|---|
| `GET /studio/presets`, `POST /studio/presets/{id}/instantiate` | list presets; create a scenario from one (`seed` picks the malicious positions; optional `mode` overrides the preset's, which is `real`). Presets: Clean 20, Sybil 20/40/60%, Non-IID α 0.1 with a 40% ring, sleeper ring from round 3, late-joining ring at round 4, identity rotation (needs Stage 2 to run: 409 `preset-unavailable` while the active policy has no `stage2` block), mixed |
| `GET/POST /studio/scenarios`, `GET/PATCH/DELETE /studio/scenarios/{id}`, `POST .../duplicate` | scenario CRUD; `mode` defaults to `real` (LoRA training per node; `synthetic` is the fast preview, never a result). `Scenario` includes its nodes and `warnings` (more than 60% malicious, a one-node ring, a sleeper or node that starts after the last round, rotation without Stage 2) and a `revision`, another one after every change of the scenario or its nodes. `PATCH` takes `expected_revision`, the one you read: if somebody changed the scenario since, nothing is saved (409 `scenario-changed`). Without it the last save wins. Changes that come at the same moment are done one after the other, none is lost |
| `GET/POST /studio/scenarios/{id}/nodes`, `POST .../nodes/bulk`, `PATCH/DELETE .../nodes/{node}` | one node, `count` nodes with one role and profile named `<prefix>-NN` (one ring when `profile.ring_id` is set), change, remove. Duplicate ids: 409 `node-exists` |
| `GET/POST /studio/sessions`, `GET /studio/sessions/{id}` | start a session from a scenario (status `ready`); the session holds a frozen snapshot, so later scenario edits do not reach it |
| `POST /studio/sessions/{id}/step`, `.../run` (`{"rounds": n}`), `.../resume` | queue one, `n` or every remaining round (202). A busy session: 409 `session-busy`; an ended one: 409 `session-ended` |
| `POST /studio/sessions/{id}/pause`, `.../stop` | pause or stop after the current round (`pausing`, `stopping`), or at once when nothing runs |
| `POST /studio/sessions/{id}/nodes`, `.../nodes/bulk`, `PATCH/DELETE .../nodes/{node}` | edit the live roster; edits apply from the next round |
| `GET /studio/session-names` | id, name, state, run and times of every session, newest first, without the rosters: for whoever only needs to name a run |
| `?limit=` on `GET /studio/scenarios`, `/studio/sessions` and `/studio/comparisons` | only so many of the newest (1 to 1000); without it, all. `total` says how many there are either way |
| `GET /studio/sessions/{id}/rounds` | per round: the nodes that took part, each with submitted id, designated role, `attacking`, verdict, stage, reasons and `merged`; verdict counts and timing |
| `GET /studio/sessions/{id}/scoreboard` | confusion matrix of designated role × merged/excluded over node-rounds, precision, recall, honest false-positive rate, per round and in total, and wall time per round. `precision_count`, `recall_count` and `honest_fpr_count` hold the k of n behind each total and its 95% Wilson interval. The interval treats every update as independent; updates of one node in several rounds are not, so the real uncertainty is larger |
| `GET /studio/sessions/{id}/timeline` | per round: added, removed and changed nodes; per node: one cell per round (verdict, submitted id, merged) |
| `GET /studio/scenarios/{id}/export` | the scenario as YAML (`application/yaml`, attachment): `schema_version: 1`, `kind: delora-studio-scenario`, every setting and every node with its defaults (I-32) |
| `POST /studio/scenarios/import`, `POST /studio/scenarios/{id}/import` | `{"yaml": "...", "dry_run": bool}`: create a scenario from a file (201), or replace a scenario's settings and roster (200). The answer holds `diff` (settings changed before → after, nodes added, removed and changed field by field) and, unless `dry_run`, the scenario. A file has at most 256,000 characters, also when everything it repeats with anchors is written out. Unsafe YAML, unknown keys or a failing node: 422 `invalid-scenario-file`; more nodes than the mode allows: 422 `limit-exceeded`; another schema version: 422 `unsupported-schema-version` |
| `POST /studio/comparisons`, `GET /studio/comparisons`, `GET /studio/comparisons/{id}`, `POST .../stop` | run one scenario snapshot through several arms (`{"scenario_id", "arms": [...]}`, at least 2 of `capabilities.studio.comparison_arms`; otherwise 422 `invalid-arms`). `Comparison`: status, `identical` (every arm's scenario, seed and roster equal the snapshot), `metrics` (`detection`, or `detection, cta, asr` in real mode), a note, and per arm its session, status and rounds (malicious, malicious merged, honest, honest excluded, CTA, ASR) ([ADR-015](adr/ADR-015-aggregator-comparison.md)) |
| `GET /studio/sessions/{id}/report` | a printable HTML report (`text/html`, no scripts, nothing loaded from elsewhere: the typeface IBM Plex is inside the page; A4 print stylesheet with repeated table heads and page numbers): scenario, roster, scoreboard and charts, comparison, gates touched (indicative), verdicts per round, every manifest, result, aggregate and policy hash, software versions, and the Simulated statement |
| `GET /studio/sessions/{id}/export?table=scoreboard\|verdicts&format=csv\|jsonl` | the scoreboard per round plus a total row, or one row per node and round (`text/csv` or `application/x-ndjson`) |

Session statuses: `ready`, `queued`, `running`, `pausing`, `paused`, `stopping`, `stopped`,
`finished`, `failed`. One job per session runs at a time (the job slot is `studio:<session>`). A
session whose job ended without settling it (the worker was killed) is shown as `paused` and can
be resumed. A round interrupted before it was stored is run again from scratch: its folder and its
audit lines are removed first.

Each round is a normal run: `runs/studio/<session>/round-NNN`, run id `studio--<session>`, with
`lab`, `studio` and `simulated` in the manifest. It is listed by IF-API-3/4 like any run. Synthetic
rounds use `experiments/lab/synthetic_policy.yaml`; real rounds train LoRA adapters with the
active policy. Measured: a 20-node synthetic round takes 50–70 ms; one real round of 6 nodes took
100 s after an 80 s setup on the laptop (ADR-014).

**Comparison arms** (I-32). An arm is a session whose snapshot carries `comparison = {id, arm}`;
its roster cannot be edited (409 `comparison-arm`), and the worker fails an arm whose scenario,
seed or roster differs from the comparison's snapshot. An arm without the firewall does not call
the pipeline: its rounds go to `runs/studio/_baseline/<session>` (outside the run index), its
`experiment_id` is null, and its round nodes have `verdict: null`, `stage: null`, `merged: true`.
`Session.experiment_id` is therefore nullable.

### IF-API-18: accounts (I-33)

Server mode only, except `GET /auth/me`, which works in both modes. See
[ADR-016](adr/ADR-016-accounts-and-sessions.md).

| Route | Least role | Notes |
|---|---|---|
| `POST /auth/login` | public | `{username, password}` → `Me` and the session cookie (`HttpOnly`, `SameSite=Lax`, `Secure` unless `COOKIE_SECURE=0`, path `/`). 401 `invalid-credentials` (same answer for an unknown user, a wrong password and a disabled account); 423 `account-locked` after 10 failures in a row, for 15 minutes; 429 `rate-limited` past 10 per minute per client address; 409 `local-mode` in local mode |
| `POST /auth/logout` | signed in | 204; deletes the session and the cookie |
| `GET /auth/me` | public | `mode`, `auth` (`none`/`session`), `user` (or null when signed out), `csrf_token`, `permissions` (operation ids), `idle_timeout_s`, `password_policy` |
| `POST /auth/password` | signed in | `{current_password, new_password}` → 204; signs out the user's other sessions |
| `GET/PUT /me/preferences` | Viewer / Analyst | per-user console preferences (saved table views); 413 `preferences-too-large` past 64 KiB; 409 `no-account` in local mode |
| `GET/POST /admin/users`, `PATCH /admin/users/{id}` | Admin | create, change role, disable, reset password, `unlock`; 409 `self-disable`, 409 `last-admin` (the last enabled Admin cannot be demoted or disabled); a role, disable or password change signs that user out |
| `GET /admin/user-actions`, `GET /admin/user-actions/export?format=csv\|jsonl` | Admin | the user action audit, newest first; filters `user`, `action` (prefix), `limit`, `offset`. `counts` holds the number of lines per action for the same user, whatever `action` is chosen. In the CSV, text that a spreadsheet would run as a formula starts with an apostrophe: a name typed at the sign-in page ends up in this file. The line that an export writes names its filters in `detail.filters` |

Roles add up: **Viewer** reads everything except policies and the admin pages; **Analyst** adds
exports, the session report and saved views; **Operator** adds quick runs, Studio scenarios,
sessions and comparisons; **Admin** adds users, the user action audit and policies. The full
table is `ROUTES` in `delora_api/auth/roles.py`; a test checks it against the app's routes and
calls every route with every role.

Passwords: 12 to 128 characters, not the username, not in the bundled list of 46,887 breached
passwords (`auth/breached_passwords.txt.gz`); no composition rules; argon2id hashes. Sessions are
random 32-byte tokens; the database stores only their HMAC-SHA256 under `SECRET_KEY`.

The user action audit (`user_actions`) records sign-ins (also failed and refused ones), sign-outs,
lockouts, user and password changes, and every successful mutating or export request listed in
`delora_api/auth/audit.py`, with user, time, client address, request id and target. It is
separate from the firewall's `audit.jsonl` and never holds designated roles.

New problem slugs: `unauthenticated` (401), `forbidden`, `csrf-failed`, `origin-not-allowed`
(403), `invalid-username` (422), `invalid-credentials` (401), `account-locked` (423), `rate-limited` (429), `weak-password`
(422), `last-admin`, `self-disable`, `local-mode`, `no-account` (409), `preferences-too-large`
(413).

The first request that needs the local database prepares it, whichever page asks first. Until
2026-12-23 the account and System routes answered 500 on a new computer until another route had
done so.

### IF-API-19: operations (I-34)

| Route | Access | Answer |
|---|---|---|
| `GET /api/v1/healthz` | public, no database | `{"status": "ok"}` while the process serves requests (liveness) |
| `GET /api/v1/readyz` | public | 200 `ready` or 503 `not_ready`, with `checks.database` (reachable and at the code's migration head), `checks.worker` (a heartbeat younger than `JOB_STALE_S`; `not_required` when the lab is off) and `checks.runs_dir` (a writable directory); each `ok`, `fail` or `not_required` with a short reason that never holds a path or credential |
| `GET /api/v1/admin/system` | Admin | `SystemStatus`: mode, start time and uptime, versions (API, engine, Python, database dialect, schema revision and head), readiness, queue by kind, workers (heartbeat age, online), disk use of RUNS_DIR (measured at most once a minute), the last 50 ERROR log lines of this API process, the last 10 failed or interrupted jobs. `worker_stale_s` is the age at which a heartbeat counts as gone |
| `GET /metrics` | local: open; server: `Authorization: Bearer <METRICS_TOKEN>` (401 otherwise, 404 when no token is set) | Prometheus text format |

Metrics (all prefixed `delora_`): `http_requests_total{method,route,status}` and
`http_request_duration_seconds{method,route}` (route templates, never raw paths);
`job_queue_depth{kind}`, `jobs_running{kind}`, `job_duration_seconds{kind,status}` (finished
jobs; for `failed` every kind is there from the start, with 0), `worker_heartbeat_age_seconds{worker}`, `workers_online`, `database_up`, `runs_disk_size_bytes` and
`runs_disk_free_bytes` (the disk that holds `RUNS_DIR`), read from the
database at scrape time; `stage1_seconds` and `verdicts_total{verdict}` from the rounds this API
process published; `websocket_connections`; `build_info{version}`; plus the standard `process_*`
and `python_*` series. Once a bridge has seen contracts also `bridge_up`, `bridge_chain_up`,
`bridge_stuck{what}` (steps, rounds and runs that wait for a person) and `chain_rounds{status}`; before that
they are missing, so that an installation without a chain raises no alarm.

### IF-API-24: live runs (ADR-023)

A live run is a run whose updates come from programs on other computers. Its rounds have the files of
every other run, under `runs/live/<id>/round-NNN`, with `simulated: false` and `live: true` in the
manifest, so every route above answers for it as well. While `LIVE_ENABLED` is off, each route returns
403 `live-disabled`. The worker prepares and judges the rounds, so it must be running. How to use it:
[LIVE_NODES](../ops/LIVE_NODES.md).

**For people** (session or local mode):

| Route | Least role | Does |
|---|---|---|
| `GET /live/runs`, `GET /live/runs/{id}` | Viewer | the runs, newest first; one run with its nodes: last seen, update of the open round received or not, samples and training time as the node says, key withdrawn or not. Never a key |
| `POST /live/runs` | Operator | `{name, model, rounds, min_nodes, close_when_all_sent}` → 201. `model` is `distilbert` (default) or `tinyllama`; `rounds` 1 to 100 (5); `min_nodes` at least, and by default, the policy's `stage1.min_clients` |
| `POST /live/runs/{id}/nodes` | Operator | `{node_id}` → 201 with the node's key (`dsn_…`). It is sent this once; the database keeps its sha256. At most 200 nodes |
| `DELETE /live/runs/{id}/nodes/{node_id}` | Operator | withdraws the key, and drops the node's update from the round that is open |
| `POST /live/runs/{id}/close` | Operator | judges the open round with the updates that have arrived |
| `POST /live/runs/{id}/stop` | Operator | ends the run. The open round is dropped; judged rounds stay |

**For a node's program** (`Authorization: Bearer dsn_…`; nothing else is accepted here, not even an
Admin's session):

| Route | Does |
|---|---|
| `GET /live/node` | `NodeTask`: the state of the run, the open round, whether this node's update has arrived, the model with its commit, what the labels mean, the LoRA and training settings, and the sha256 and size of the files to download. No verdict and nothing about other nodes |
| `GET /live/node/adapter`, `GET /live/node/head` | the adapter the open round starts from; the frozen classifier head (DistilBERT) |
| `PUT /live/node/rounds/{round_id}/update` | the update as safetensors, with `X-Update-Sha256` and `X-Train-Seconds` → `NodeReceipt` |

`status` goes `preparing` → `open` → `judging` → `open` … → `finished`, or ends in `stopped` or
`failed`. With `close_when_all_sent` a round is judged when the last node has sent.

Refused before the firewall sees anything: a key that is wrong or withdrawn, an update for a round
that is not open, a second update for the same round, a body over `LIVE_MAX_UPDATE_BYTES`, a body
whose sha256 is not the announced one, a file that is not safetensors, and a header that names another
node, round, model or LoRA size, or claims more than 1,000,000,000 samples. Stage 0 checks the file again when the round is judged.

Problem slugs: `live-disabled`, `wrong-node` (403), `unknown-node-key` (401), `unknown-live-run`,
`unknown-node`, `no-such-file` (404), `no-policy-for-model`, `node-exists`, `too-many-nodes`,
`live-run-ended`, `round-not-open`, `too-few-updates`, `already-sent` (409), `update-too-large` (413),
`model-needs-gpu`, `too-few-nodes`, `not-an-update`, `wrong-update`, `sha256-differs` (422),
`rate-limited` (429), `live-files-missing` (503).

### IF-API-15: chain status

The contracts are those of `CHAIN_RPC_URL`, `CHAIN_ID` (31337 Anvil or 421614 Arbitrum Sepolia) and
`CHAIN_CONTRACTS` when these are set, else the ones the bridge saw last; `mode` is `not_deployed` when
neither knows any. `rules` (stake, windows, roles) comes from the bridge, `bridge` says whether one runs,
what it waits for and how far a local chain's clock was moved. `simulated` is reported only with
`DELORA_CHAIN_SIMULATED=1`, and then `simulated: true`. The API holds no keys, signs nothing and
makes no RPC call.

### IF-API-25: rounds on the chain

Read only, role Viewer. Everything belongs to the contracts that were seen last. Phases, counts, deadlines
and stakes come from events the bridge has confirmed; `status` and `steps` say what the bridge does.
Amounts are DLORA as decimal text, because a number in JSON would lose digits.

| Field | Meaning |
|---|---|
| `items[].number` | the round's number on the chain; null before it is opened |
| `items[].status` | `queued`, `open`, `settled`, or `failed`: parked until a person looks |
| `items[].outcome` | `clean`, `slashed`, `cancelled` (an appeal was upheld or never decided), `expired` (too late to report) |
| `runs[]` | the runs the bridge settles, and `problem` when one does not move on |
| `client_rows[]` | a client's wallet, verdict, hashes, transactions, and its stake before and after |
| `client_rows[].state` | `missing`: committed and did not reveal, or not the file it had declared; `absent`: took no part |
| `evidence` | the verdict table as text, its keccak256, the hash that was sealed on the chain (`sealed_hash`) and the one in the report. All that are there must be equal. `sealed_hash` is null before the seal, and always with contracts from before ADR-028 |
| `steps[]` | the bridge's transactions for the round. While the round is open, also stakes of the run that could not be paid in |

`GET /chain/slashes` lists each slash with the stake of every client before and after it, worked out from
the vault's events. Problem slug: `chain-round-not-found` (404). Deciding an appeal, or anything else that
changes the chain, is a command of the bridge and never a route.

The plan called this interface IF-API-20, a number the behaviour probe already had.

## IF-ENGINE-4: `round_result.json`

Written by the pipeline: always to `firewall/<tag>/`, and also to the round folder for the
primary run, meaning the experiment's own default policy. Older runs get the file from
`make backfill`, which never edits an existing file. The schema is `delora_common.schemas.RoundResult`
(version `1.0`). Fields: spectrum (`eigenvalues`, `spectral_ratio`, `gap`), the deciding
`threshold` (`value`, `method`, `statistic`), `stage1_ms`, `verdict_counts`, policy identity,
`simulated` with `simulated_source` (`manifest`, `legacy_simulator_manifest` or `absent`),
`run_tag`, and `source` (`pipeline` or `backfill`).

A measurement policy such as `tinyllama.yaml` 0.6.0 sets its threshold to infinity: every score is
computed and nothing can pass. `threshold` is null then, and `measured_only` names the score
(`projected_peer`). The field is absent for every policy that judges, so those files are what they
always were. Files written before 1.19.0 hold `threshold.value: null` instead, which did not fit
the schema; they are read as the same thing. The file is written in one step (a temporary file,
then a rename).

## Measured

Measured on the i5-8250U against the real `runs/` folder (42 experiment ids, 54 manifests) via
the in-process test client. Warm requests take 8–20 ms. The first request to an endpoint takes
up to 91 ms, because it parses the audit log (largest log 2.4 MB). The test suite asserts that
each endpoint answers in under 100 ms on the fixture.

## Changelog

- 1.32.0 (2026-12-30): what each route can answer when it refuses, and where it stands (Q-9).
- 1.31.0 (2026-12-30): scenarios have a revision; a stale save is refused on request
- 1.30.0 (2026-12-29): audit log: positions count from 0, the Line column of the CSV file from 1
- 1.29.0 (2026-12-29): Lists of the Studio take a limit and say their total; GET /studio/session-names
- 1.28.0 (2026-12-29): Limits of every input, 413 `too-large`, words of a 422, `invalid-username`;
  `capabilities.studio.limits` has `seed`, `name_chars` and `file_chars`.
- 1.27.0 (2026-12-29): IF-API-22: `abandoned` and `steps[].judged`; `merge` is `none` when a merge let nobody in; when
  a round counts as under way.
- 1.26.1 (2026-12-29): the runs folder is looked at again before an unknown run is answered with 404.
- 1.26.0 (2026-12-29): local mode answers only to this computer's names (ADR-030).
- 1.25.0 (2026-12-28): the setting `ONE_CORE` (ADR-029).
- 1.24.0 (2026-12-27): IF-API-25: `evidence.sealed_hash` (ADR-028).
- 1.23.0 (2026-12-27): IF-API-0: while the database does not answer, the API says 503 `database-unreachable`
  with `Retry-After` instead of 500.
- 1.22.1 (2026-12-24): problem slug `removed` (404) for a run removed while it is read; what is read over all runs leaves it out (it was a 500, and one removed run could fail the list of policies).
- 1.22.0 (2026-12-24): IF-API-25 rounds on the chain (P5-07); IF-API-15 learns the contracts from the bridge; `stake` in
  IF-API-21; `/metrics` reports the bridge.
- 1.21.0 (2026-12-24): `/metrics` reports the size and the free space of the disk that holds the runs.
- 1.20.0 (2026-12-24): IF-API-24 live runs: nodes on other computers (ADR-023), with the `LIVE_*` settings.
  IF-API-22: `under_way`, `expected`, `live`, and real quick runs that save the model of each round.
  Studio scoreboard: the counts and intervals behind the rates; the report brings its own typeface.
  User activity: `counts`, the filters in an export's own line, a formula-safe CSV. System:
  `worker_stale_s`. The account and System routes work as the first request on a new computer.
- 1.19.0 (2026-12-23): attack monitor: `score_key`, scores also under decision rule v1, and the
  attackers of a round that has no verdicts (a run without a firewall answered "no ground truth",
  a Studio round under way "0 attackers"). `metric` on gates and `policy_version` on results.
  Policies: `synthetic`, and the policy of synthetic rounds is answered (it was a 404).
  A round judged by a measurement policy is served (`measured_only`), and one file that cannot be
  read no longer turns the list of all runs into a 500; `unreadable` on the audit log.
- 1.18.0 (2026-12-23): IF-API-22 how a model was made; IF-API-23 audit export; audit `current`,
  `total`, `earlier`, `policies` and the filters `policy` and `scoring`; counts with intervals on
  rates; `threshold` and `score` on the attack monitor; `can_quarantine` and `infinite` on policies;
  `model` on experiments; merge counts for runs trained from the command line.
- 1.17.3 (2026-12-23): a run folder with a dot in its name is listed and can be imported.
- 1.17.2 (2026-12-23): `run_mode`: a kernel update is not another host; an imported run is.
- 1.17.1 (2026-12-23): answers many pages ask for are worked out once per scan; no answer changed.
- 1.17.0 (2026-12-23): audit `order`; quick-run progress never falls; closed and slow event sockets are noticed.
- 1.16.0 (2026-12-22): `Results.comparisons` (P2-08).
- 1.15.0 (2026-12-22): IF-API-21 attack monitor (P5-08).
- 1.14.0 (2026-12-22): `ClientRow.attribution` (P5-12).
- 1.13.0 (2026-12-22): `adaptive_sybil` is implemented in the attack catalogue with its `adaptive_*` parameters; members of a ring must share them (P3-04, ADR-022).
- 1.12.0 (2026-12-22): `temporal_flag` from Stage 2 records and `spectral_flag` from `S1:` reasons (P3-01); the Stage 2 preset needs an active policy with Stage 2; Studio sessions merge with the trimmed mean (P3-03).
- 1.11.0 (2026-12-17): Studio scenarios and presets default to `mode: real`; `InstantiateIn.mode`.
- 1.10.0 (2026-12-17): IF-API-20 behaviour probe; `ExperimentSummary.probe_available` (P1-10).
- 1.9.0 (2026-12-17): `ExperimentSummary.source`/`imported_utc` (P1-09); 422 `model-needs-gpu` and `capabilities.models`, `lab.real_model`, `lab.real_available` (P1-07).
- 1.8.0 (2026-12-13): IF-API-19 (healthz, readyz, admin/system, metrics); request and job ids in
  every log line, credential redaction; `LOG_LEVEL`, `SHUTDOWN_GRACE_S`, `METRICS_TOKEN` (I-34).
- 1.7.0 (2026-12-12): IF-API-18 accounts, roles on every route, CSRF and origin checks, rate
  limits, security headers, `SECRET_KEY`/`SESSION_IDLE_S`/`COOKIE_SECURE`; `capabilities.auth`
  gains `roles` and `idle_timeout_s`, `mode: password` in server mode (I-33).
- 1.6.0 (2026-12-12): comparisons, scenario export and import, session report and CSV/JSONL
  exports; `capabilities.studio.comparison_arms`; nullable `Session.experiment_id` and round-node
  verdict for no-firewall arms (I-32).
- 1.5.1 (2026-12-12): `capabilities.studio.limits` lists `sample_count` and `dirichlet_alpha`.
- 1.5.0 (2026-12-11): IF-API-17 Studio (scenarios, nodes, presets, sessions, rounds, scoreboard,
  timeline); `capabilities.studio` reports the switch, limits and presets; `PATCH` allowed by
  CORS (I-29).

- 1.4.0 (2026-12-11): database job queue and worker, `MODE`, `DATABASE_URL` and job settings;
  `interrupted` status, `attempt`, `POST /lab/jobs/{id}/retry`; IF-API-16 capabilities (I-27).

- 1.3.0 (2026-12-11): `lab_mode` on experiments and `aggregate` on round detail (I-21); the
  `websockets` package is a runtime dependency (uvicorn's WebSocket protocol for IF-API-13).
  Detection Lab events are published only after the run index is refreshed.
- 1.2.0 (2026-12-11): IF-API-13..15 (events WebSocket, Detection Lab jobs, chain status) (I-15).
- 1.1.0 (2026-12-11): IF-API-7..12 (projection, history, audit, policies, results and gates, evaluation); `GATES_FILE`; `DELORA_LAB_ENABLED` alias (I-14).
- 1.0.0 (2026-12-11): IF-API-0..6 and IF-ENGINE-4 (I-13).
