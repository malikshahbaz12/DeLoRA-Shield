---
title: Read API
status: accepted
owner: Shahbaz
version: 1.3.0
last_updated: 2026-12-11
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
| `LAB_SYNTHETIC_POLICY` | `experiments/lab/synthetic_policy.yaml` | synthetic lab policy |
| `LAB_REAL_CONFIG` | `experiments/configs/demo_40.yaml` | base config of real lab runs |
| `EVENTS_POLL_S` | `1.0` | artifact tailer interval |
| `CHAIN_RPC_URL`, `CHAIN_ID`, `CHAIN_CONTRACTS`, `CHAIN_REPORTER` | unset | chain tier (M5) |
| `CHAIN_SIMULATED` | `false` | also `DELORA_CHAIN_SIMULATED` |
| `GATES_FILE` | `experiments/gates.yaml` | benchmark gate definitions (IF-API-11) |
| `INDEX_TTL_S` | `2.0` | seconds a RUNS_DIR scan is reused |

`LAB_ENABLED` is also read from `DELORA_LAB_ENABLED`, the name the console prints (I-21).

## Conventions (all routes)

- **IF-API-0: errors.** Every error is RFC 9457 `application/problem+json` with the fields
  `type`, `title`, `status`, `detail`, `instance` and `request_id`. `type` is a URN
  (`urn:delora-shield:problem:<slug>`). Slugs: `unknown-experiment`, `unknown-round`,
  `round-result-missing`, `audit-missing`, `audit-mismatch` (409), `not-found`, `validation`
  (422), `internal` (500). Error bodies never contain stack traces or file system paths.
- **Request id.** A valid incoming `X-Request-ID` (`[A-Za-z0-9._-]{1,64}`) is reused;
  otherwise a new UUID4 hex is assigned. It is returned in the `X-Request-ID` header and in
  every problem body.
- **Logs.** Each request writes one JSON line on stderr: `request_id`, `method`, `path`,
  `status`, `duration_ms`. uvicorn's own lines use the same formatter.
- **Ids, not paths.** RUNS_DIR is scanned into an index (`delora_api.index`). A request names
  an id (`^[A-Za-z0-9_-]{1,64}$`), and the id is looked up in that index. No request value is
  ever joined into a path. Folders starting with `_` or `.` (`_labels`, `_shared`, `_logs`) and
  symbolic links are never indexed. Every indexed path is checked to lie inside RUNS_DIR.
  Unknown or invalid ids return 404.
- **Experiment ids.** A folder of rounds directly under `runs/<exp>/` gets the id `<exp>`. A
  sweep variant `runs/<exp>/<variant>/` gets `<exp>--<variant>`, with every character outside
  `[A-Za-z0-9_-]` replaced by `_`. For example, `runs/e2_detection/backdoor-r0.4-a0.5-s0`
  becomes `e2_detection--backdoor-r0_4-a0_5-s0`.
- **No ground truth.** Only the evaluation endpoint (I-14) may read `_labels/`. A test asserts
  that no other response contains label keys or label values (ADR-006).
- **No absolute paths** in any response. File references are relative to RUNS_DIR.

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
| IF-API-8 | `GET /experiments/{id}/clients/{client}/history` | `ClientHistory` | audit log, primary run of every round |
| IF-API-9 | `GET /experiments/{id}/audit` | `AuditPage` | audit log lines (all runs of the entry) |
| IF-API-10 | `GET /policies`, `GET /policies/{version}` | `PolicyList`, `PolicyDetail` | `POLICIES_DIR/*.yaml`; first audit use |
| IF-API-11 | `GET /results` | `Results` | `runs/<exp>/results.json`, `experiments/gates.yaml` |
| IF-API-12 | `GET /experiments/{id}/rounds/{round}/evaluation` | `RoundEvaluation` | `_labels/` via `evaluation/detection.py` (simulated rounds only) |
| IF-API-13 | `WS /ws/events?since_seq=N` | `Event` ([TELEMETRY_EVENTS.md](TELEMETRY_EVENTS.md)) | broadcaster: artifact tailer + lab hooks |
| IF-API-14 | `POST/GET /lab/jobs`, `GET/DELETE /lab/jobs/{id}` | `LabJob`, `LabJobList` | lab worker output under `runs/lab/<id>` |
| IF-API-15 | `GET /chain/status` | `ChainStatus` | configuration only (no RPC call) |

### IF-API-2: system stamp and run mode

`run_mode` is derived from the round manifests, never configured:

- `SINGLE_HOST_SEQUENTIAL_SIMULATION`: at least one round exists, every round manifest is
  simulated (as defined for `round_result.simulated`, IF-ENGINE-4), and every manifest carries
  the same `environment` stamp (platform, processor, Python). The simulator
  (`delora_client.simulation.round`) trains a round's clients one after another in one
  process, with per-client times under `timing_s["client:<id>"]`. So a single environment
  stamp across simulated manifests means one host ran the clients sequentially. The value says
  that measured times are sequential CPU times on one machine. They are not times from a
  deployment with concurrent clients.
- `MIXED`: some manifests are not simulated, or the manifests come from more than one host.
- `NO_RUNS`: no round manifests yet.

`run_mode_evidence` gives the counts behind the decision. `host` is the shared environment
stamp (null if there is more than one). `active_policy` gives the file, version, canonical hash
and decision rule. `chain` is `{"status": "not_deployed", "milestone": "M5"}` until Tier 3
exists.

### IF-API-3/4: experiments and rounds

`ExperimentSummary`: `id`, `experiment`, `variant`, `round_count`, `rounds_with_result`,
`last_run_utc` (latest manifest `created_utc`), `simulated` (any round), `lab` and `lab_mode`.
`lab` is true when a round manifest says `lab: true`, which Detection Lab jobs write (IF-API-14).
`lab_mode` is that manifest's `mode` (`synthetic` or `real`), and null for experiment runs.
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
what the files say; the firewall-in-the-loop merge for experiment runs arrives in M4.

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
| `spectral_flag` | Stage 1 did not allow the client; null when Stage 0 rejected it first |
| `temporal_flag` | always null: Stage 2 is not available before M4 |
| `scores`, `reasons` | as written by the engine (`projected_peer`, `class_energy`, `peer`, ...) |
| `policy_version`, `policy_hash`, `evidence_hash`, `timestamp` | audit identity |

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

`cursor` is a 0-based line offset into the append-only audit log. `limit` defaults to 50
(maximum 200). `next_cursor` is the line of the first record of the next page, or null at the
end. Lines are never rewritten, so following `next_cursor` never skips or repeats a record,
even while new lines are appended. Filters: `verdict`, `client_id`, `round`, and `reason_code`
(the first token of a reason, for example `S1:SKEW_PROJECTED_PEER`). A sweep variant sees only
the lines whose `run_tag` starts with its variant name.

### IF-API-10: policies

Each `*.yaml` in POLICIES_DIR is returned as validated JSON with its canonical hash.
`effective_since` is the timestamp of the first audit record anywhere in RUNS_DIR that cites
the hash, or null if no run has used the policy yet. It is derived from artifacts, not
declared. Versions are matched against `^\d+\.\d+\.\d+$`.

### IF-API-11: results and gates

Series come from the experiment runner's `results.json` rows (never from figures):

- precision, recall and honest FPR against attacker ratio, pooled per ratio, for E-2 and the
  E-2 holdout;
- V-1 ASR and CTA against round, per aggregator and Sybil ratio;
- the maximum Stage 1 time per client count.

Only rows scored with the gates file's `policy` count as "the firewall". Each series carries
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
every lab route returns 403 `lab-disabled`, and the detail gives that command. One job runs at a
time, in its own worker process (`python -m delora_api.lab.worker`): this is the lab's process
pool of size 1, and it makes a cancel immediate. A second `POST` while a job runs returns 409
`lab-busy`, and the detail names the running job. The slot is taken without an `await`, so two
concurrent requests can never both start.

The request body (`LabJobRequest`, strict):

- `mode`: `synthetic` or `real`;
- `n_clients`: 5 to 20;
- `attacker_ratio`: 0.1 to 0.6, a multiple of 0.1;
- `dirichlet_alpha`: one of 0.1, 0.5 or 1.0;
- `attack`: `backdoor`, `noise` or `sign_flip`;
- `rounds`: 1 to 5;
- `seed`.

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
progress (0 to 1), the current step, the last 200 log lines and the result id `lab--<id>`.
`DELETE` stops the worker and removes `runs/lab/<id>`, so no partial round remains. Lab runs
never appear in `/results`.

### IF-API-15: chain status

`mode` is `not_deployed` unless `CHAIN_RPC_URL`, `CHAIN_ID` (31337 Anvil or 421614 Arbitrum
Sepolia) and `CHAIN_CONTRACTS` are configured (M5). `simulated` is reported only with
`DELORA_CHAIN_SIMULATED=1`, and then `simulated: true`. The API holds no keys, signs nothing and
makes no RPC call.

## IF-ENGINE-4: `round_result.json`

Written by the pipeline: always to `firewall/<tag>/`, and also to the round folder for the
primary run, meaning the experiment's own default policy. Older runs get the file from
`make backfill`, which never edits an existing file. The schema is `delora_common.schemas.RoundResult`
(version `1.0`). Fields: spectrum (`eigenvalues`, `spectral_ratio`, `gap`), the deciding
`threshold` (`value`, `method`, `statistic`), `stage1_ms`, `verdict_counts`, policy identity,
`simulated` with `simulated_source` (`manifest`, `legacy_simulator_manifest` or `absent`),
`run_tag`, and `source` (`pipeline` or `backfill`).

## Measured

Measured on the i5-8250U against the real `runs/` folder (42 experiment ids, 54 manifests) via
the in-process test client. Warm requests take 8–20 ms. The first request to an endpoint takes
up to 91 ms, because it parses the audit log (largest log 2.4 MB). The test suite asserts that
each endpoint answers in under 100 ms on the fixture.

## Changelog

- 1.3.0 (2026-12-11): `lab_mode` on experiments and `aggregate` on round detail (I-21); the
  `websockets` package is a runtime dependency (uvicorn's WebSocket protocol for IF-API-13).
  Detection Lab events are published only after the run index is refreshed.
- 1.2.0 (2026-12-11): IF-API-13..15 (events WebSocket, Detection Lab jobs, chain status) (I-15).
- 1.1.0 (2026-12-11): IF-API-7..12 (projection, history, audit, policies, results and gates, evaluation); `GATES_FILE`; `DELORA_LAB_ENABLED` alias (I-14).
- 1.0.0 (2026-12-11): IF-API-0..6 and IF-ENGINE-4 (I-13).
