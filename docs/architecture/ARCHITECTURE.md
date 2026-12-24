---
title: Architecture
status: accepted
owner: Shahbaz
version: 1.6.0
last_updated: 2026-12-24
applies_to: v0.4.0
---

# Architecture

DeLoRA-Shield is a **firewall for LoRA model updates**. Each round, every participant submits
an adapter delta; the firewall returns one verdict per participant:

| Verdict | Meaning | Consequence | Available |
|---|---|---|---|
| ALLOW | passes every stage | merged into the global adapter | 40% |
| QUARANTINE | suspicious (spectral evidence), not confirmed | excluded this round, kept under watch | 40% |
| BLOCK | confirmed: spike AND persistent direction | excluded and slashed on-chain | M4/M5 |
| REJECT | failed Stage 0 validation | never reaches the math; logged with reason codes | 40% |

## Four tiers

| Tier | Component | Package / folder | 40% status |
|---|---|---|---|
| 1 Edge | LoRA clients, attacks, round simulator | `delora-client` (`delora_client`) | built |
| 2 Defense | Firewall stages, aggregation, audit log, evaluation | `delora-engine` (`delora_engine`) | Stage 0, Stage 1 built; Stage 2 stub |
| 3 Settlement | Token, staking, commit-reveal, slashing; the bridge that carries verdicts to them ([ADR-020](adr/ADR-020-bridge-and-contract-changes.md)) | `delora-contracts`; `delora-bridge` (`delora_bridge`) | contracts built and tested ([CONTRACTS](CONTRACTS.md)); bridge built, run on local chains only ([BRIDGE_RUNBOOK](../ops/BRIDGE_RUNBOOK.md)) |
| 4 Presentation | Read API (run artifacts to the console, [API.md](API.md)); job queue and worker ([ADR-013](adr/ADR-013-db-job-queue.md)); operations console | `delora-api` (`delora_api`, `delora_api.db`); `delora-worker` (`delora_worker`); `delora-dashboard` | API: I-13 built (read only over run artifacts, loopback); queue and worker: I-27; console: I-16 onward |

Shared types live in `delora-common` (`delora_common`); experiment orchestration in
`delora-lab` (`delora_lab`, ADR-011). Dependency direction: `common <- engine`,
`common <- client`, `{client, engine} <- lab`, `{common, engine} <- api`, `{engine, api} <- bridge`. The bridge
uses the API's database tables and never its web server. The engine never imports
the client; the API imports the client only inside the Detection Lab job runner (I-15).

## Firewall rule chain

```mermaid
flowchart LR
  F[submitted files] --> S0{Stage 0<br/>validation}
  S0 -- fail --> R[REJECT + reason codes]
  S0 -- pass --> S1{Stage 1<br/>spectral}
  CR[(coordinator class<br/>references, ADR-012)] -.-> S1
  S1 -- projected peer low --> AL[ALLOW]
  S1 -- projected peer high --> Q[QUARANTINE]
  Q --> S2{Stage 2<br/>temporal, M4}
  S2 -- persistent direction --> B[BLOCK]
  S2 -- otherwise --> Q
  AL --> AGG[trimmed-mean merge]
  R & AL & Q & B --> LOG[(audit.jsonl)]
```

### Stage 0 (I-10)

Structural checks driven by the policy file; see the rule table in
[stage0_validate.py](../../delora-engine/src/delora_engine/firewall/stage0_validate.py).

| Rule | Check | Reason code |
|---|---|---|
| S0-01 | extension is `.safetensors` (pickle `.bin/.pt/.pth` rejected) | EXT_NOT_ALLOWED |
| S0-02 | file size within `stage0.max_file_bytes` | FILE_TOO_LARGE |
| S0-03 | safetensors header parses | PARSE_ERROR |
| S0-04 | DeLoRA metadata present and schema-valid | METADATA_INVALID |
| S0-05 | metadata client_id/round_id match the submission slot | ID_MISMATCH |
| S0-06 | model spec, rank and kind match the policy | SPEC_MISMATCH |
| S0-07 | tensor names exactly the registry's q/v adapter tensors | TENSOR_NAMES |
| S0-08 | shapes match rank r and model dims | TENSOR_SHAPE |
| S0-09 | dtype in `stage0.allowed_dtypes` | DTYPE_NOT_ALLOWED |
| S0-10 | file sha256 equals the manifest declaration (M5: the on-chain commitment) | HASH_MISMATCH |
| S0-11 | all values finite | NON_FINITE |
| S0-12 | tensor-content digest equals metadata `content_sha256` | CONTENT_MISMATCH |

### Stage 1 (I-11, ADR-003, ADR-010, ADR-012)

Per round, on Stage-0-validated deltas only: build each client's vector (factors `dA||dB`, or
the per-layer product `dW`, computed implicitly through a rank-2r Gram identity), row-normalise,
centre (none/mean/median), re-normalise, eigen-decompose the n x n Gram matrix, and score
each client:

* **spectral** = share of the client's centred direction inside the top-k spike;
* **peer** = mean cosine to its m nearest peers on *uncentred* vectors (majority-independent);
* **combined** = `w_spectral * spectral + w_peer * peer` (ranking and plots only).

**Decision v2 (ADR-012, default policy 0.3.0).** Measured v1 recall was 0: honest clients that
share a dominant class look as alike as a Sybil ring. The coordinator trains one LoRA reference
per class on its own clean root data (`delora_client.training.reference`, the same trust as
ADR-009). Stage 1 projects every unit client vector off the span of those class directions and
computes **projected_peer** (the peer score on the residuals). A client is QUARANTINEd iff
`projected_peer > tau_projected_peer` (E-1 null calibration). No centring is involved, so a
Sybil majority cannot move the reference point. Stage 1 also reports `class_energy`, the share
of an update explained by label skew, and a 2-D map of the projected space.

**Decision v1 (ADR-010, frozen in `policies/v1.yaml`).** Round suspicious if `lambda1 / sum(lambda) > tau_ratio`; inside a
suspicious round, a client is QUARANTINEd only if it is high on **both** scores:
`peer > tau_peer AND spectral > tau_spectral`. Thresholds come from the null calibration
(E-1) and live in `policies/default.yaml`. A threshold on the combined score was rejected:
when a ring dominates the round, mean centring pushes honest clients onto the spike too
(negative side), inflating their spectral score but not their peer score (caught by
`test_stage1.py::test_sybil_ring_flagged_including_60_percent`).

### Stage 2 (M4)

Written and tested (`stage2_temporal`, [ADR-019](adr/ADR-019-stage2-temporal-memory.md)): a memory of each
client's direction over the rounds, keyed by client_id; BLOCK when a flagged client keeps its direction. Its
thresholds need the development runs (P3-05). Until then no policy in use turns it on, and nobody is Blocked.

### Aggregation

`fedavg`, `coordinate_median`, `trimmed_mean(beta)` operate on factor deltas coordinate-wise.
Note: averaging LoRA factors is not the same as averaging their products (`mean(B)mean(A) !=
mean(BA)`); this is the standard FedAvg-on-LoRA practice and is used identically for every
aggregator, so comparisons stay fair.

## A full round (target design; 40% implements the engine part)

```mermaid
sequenceDiagram
  participant C as Client
  participant RC as RoundCoordinator (M5)
  participant E as Firewall engine
  participant A as Aggregator
  participant SE as SlashingEngine (M5)
  participant D as Dashboard (M6)
  C->>C: train q/v LoRA on private data
  C->>RC: commit keccak256(roundId, sender, chainId, artifactHash, salt)
  C->>RC: reveal artifactHash, salt (+ file to storage)
  E->>E: Stage 0 validate (hash = revealed artifactHash)
  E->>E: Stage 1 spectral scores
  E->>E: Stage 2 temporal memory
  E->>A: ALLOWed deltas
  A->>A: trimmed-mean merge -> new global adapter
  E->>SE: slash claim with evidence hash (BLOCK only), challenge window
  E->>D: verdict telemetry events
```

### Settlement as it is built (FR-11)

The drawing above is the design for clients that hold their own wallets. In the lab every client runs on the
operator's side, so the bridge holds their wallets and does their two steps for them, after the round was
judged. The contracts and the order of the steps are the same.

```mermaid
sequenceDiagram
  participant W as Runs folder and audit log
  participant B as delora-bridge
  participant RC as RoundCoordinator
  participant SE as SlashingEngine
  participant V as StakingVault
  participant DB as Database
  participant API as API and console
  W->>B: round_result.json is there and agrees with the audit lines
  B->>V: stake of each client (once per run)
  B->>RC: open the round, commit each declared hash
  B->>RC: reveal, if the judged file has that hash
  alt somebody was Blocked
    B->>SE: report: hash of the verdict table, Blocked clients, merged model
    Note over SE: dispute window, appeal, arbiter
    B->>SE: execute
    SE->>V: burn one half, share the other half among the clients that revealed
  else nobody was Blocked
    B->>RC: close the round as clean
  end
  RC-->>B: events, read after their confirmations
  B->>DB: rounds, steps, events
  DB->>API: read only, no call to the chain
```

The bridge is the only program with keys. The engine and the API have none and never call a chain
([ADR-020](adr/ADR-020-bridge-and-contract-changes.md)). A crash, a second start or a lost database sends nothing
twice, because the bridge asks the chain what is done before each step
([BRIDGE_RUNBOOK](../ops/BRIDGE_RUNBOOK.md)).

## Data flow

```mermaid
flowchart LR
  subgraph client[Client machine]
    data[(raw text)] --> train[train q/v LoRA]
    train --> delta[adapter delta]
  end
  delta -->|safetensors + metadata| round[runs/exp/round/updates]
  round --> fw[firewall]
  fw --> audit[(audit.jsonl)]
  fw --> agg[aggregate]
  sim[simulator] -->|ground truth| labels[(runs/exp/_labels)]
  labels --> eval[evaluation/detection.py]
  audit --> eval
```

Raw text exists only inside the client's training call (NFR-2). Ground truth is written next to,
not inside, the round folder and is read only by `evaluation/detection.py` (ADR-006).

## Round folder layout

```
runs/<exp>/<round_id>/global_in.safetensors     global adapter at round start
runs/<exp>/<round_id>/reference/class-<c>-s<k>.safetensors   coordinator class references
                                                (optional copy; default cache below, ADR-012)
runs/_shared/reference/<model>-<key>/           class references cached per global adapter
runs/<exp>/<round_id>/updates/<client_id>.safetensors
runs/<exp>/<round_id>/manifest.json             config (no attack info), versions, declared sha256s
runs/<exp>/<round_id>/firewall/<tag>/           verdicts.json, stage1_report.json, round_result.json
runs/<exp>/<round_id>/round_result.json         primary run summary served by the API (IF-ENGINE-4)
runs/<exp>/_labels/<round_id>.json              ground truth (evaluation only)
runs/<exp>/audit.jsonl                          append-only verdict log
```

## Changelog

- 1.6.0 (2026-12-24): settlement as it is built: the bridge (P5); Stage 2 is written and waits for its thresholds.
- 1.5.0 (2026-12-22): settlement contracts (P4).
- 1.4.0 (2026-12-11): tier 4 includes the job queue and worker (I-27, ADR-013).
- 1.3.0 (2026-12-11): read API (`delora-api`) in Tier 4; `round_result.json` in the round layout (I-13).
- 1.2.0 (2026-12-11): Stage 1 decision rule v2, label-skew projection with coordinator class references (ADR-012).
- 1.1.0 (2026-12-10): Stage 1 client rule is peer AND spectral (ADR-010).
- 1.0.0 (2026-12-10): four tiers, rule chain, Stage 0 rule table, Stage 1 summary, round sequence, data flow.
