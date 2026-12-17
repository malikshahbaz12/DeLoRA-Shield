---
title: Demo runbook
status: living
owner: Shahbaz
version: 1.2.0
last_updated: 2026-12-17
applies_to: v0.5.0
---

# Demo runbook

A 15-minute walk-through of DeLoRA-Shield for a review or evaluation: the firewall on a real
simulated round, then the console. Every number shown comes from a run artifact; nothing is
pre-filled.

## Before the session (once, about 20 minutes)

1. Environment: `make setup` and `make dashboard-install` (see [ENVIRONMENT](ENVIRONMENT.md)).
2. Cache the model and dataset and simulate the demo round: `make demo` (about 15 minutes the
   first time on an i5-8250U; it downloads DistilBERT and AG News and writes `runs/demo_40`).
   Later runs reuse the simulated round and take under a minute. Until this step has run, the
   console has no `demo_40` run to pick.
3. Check the console works: `make dashboard-test`, then `make dashboard-e2e` (optional, about 2
   minutes).

## Start

```bash
DELORA_LAB_ENABLED=1 make dev     # API on :8000 with the Detection Lab, the job worker, console on :5173
```

Open http://127.0.0.1:5173. The top bar should show **Live**. If it says Offline, the API is not
running; the banner shows the command.

## Script

| Minute | Where | Show | Say |
|---|---|---|---|
| before 0 | Studio, Quick run | **Real training** (the default), 10 clients, 40% backdoor, 1 round, Start run | it trains while you talk: measured 323 s on the i5-8250U (2026-12-17; 6 ALLOW, 4 QUARANTINE) |
| 0-2 | terminal | `make demo` again (the round was simulated before the session, so it is quick): 10 clients, 40% backdoor Sybils, plus a pickle and a malformed file | Stage 0 rejects the two bad files before parsing; Stage 1 scores the rest |
| 2-4 | Overview, pick run `demo_40` | tiles, phase stepper, highest-risk clients | Validate and Spectral are done; Temporal is M4 and Commit/Reveal/Settle are M5, shown as such |
| 4-7 | Spectral | scree, per-client projected peer score with its threshold, 3D clusters; turn on "Simulation ground truth" | colours are the engine's verdicts; the rings are the simulator's labels, shown only for simulated runs |
| 7-8 | client drawer (click a quarantined client) | scores with meanings, the reason as a sentence, evidence and policy hashes, audit record | every verdict is explainable and cites its policy by hash |
| 8-11 | Studio, Quick run | the real run started before minute 0: Finished; open it in Overview | every client trained a LoRA adapter of DistilBERT on its own data; the same firewall judged them. "Fast preview (synthetic)" exists for large scenarios and is never a result |
| 11-13 | Benchmarks | gates with Pass, Missed and Not measured; V-1 baseline; E-5 scaling | targets come from the proposal and pre-registered ADRs; a missed gate is shown as missed |
| 13-14 | Audit log, Policy | filter QUARANTINE; compare policy 0.3.0 with 0.2.0 | the log is append-only; policies change only by editing files |
| 14-15 | Chain and ledger | "arrives in M5" | the console is ready to read the contracts once they are deployed |

## Facts to state accurately

Read them from the Benchmarks page on the day; these were measured on 2026-12-11:

- Without the firewall, 40% Sybils reach 99.8% backdoor ASR under FedAvg (V-1).
- Pre-registered held-out evaluation of decision rule v2 (ADR-012): honest FPR 0% (pass), worst
  recall 66.7% at 20% attackers against the 80% target (**missed**).
- Stage 1 takes at most 0.80 s for a 20-client round, against the 2 s budget (NFR-1). E-5: 185 ms
  for one 60-client honest round.
- ASR with the firewall in the loop is **not measured** yet; it needs the M4 aggregation path.
- Noise and sign-flip attacks are not detected by the current rule (sanity check, recall 0).

## If something goes wrong

| Symptom | Fix |
|---|---|
| Top bar says Offline | start the API: `make api` (or `DELORA_LAB_ENABLED=1 make api`) |
| Detection Lab says it is disabled | restart the API with `DELORA_LAB_ENABLED=1` |
| Detection Lab says no worker is running | start one: `make worker` (`make dev` starts it with the API); queued runs then start |
| A lab run shows Interrupted | its worker stopped mid-run; press Retry once a worker runs |
| "A lab run is already in progress" | wait for it, or cancel it from the Run panel |
| 3D view says it is unavailable | the browser has no WebGL; the 2D view shows the same data |
| Port 5173 or 8000 in use | `make dev` reuses a running API; stop the other dashboard process |

## Changelog

- 1.2.0 (2026-12-17): real Detection Lab run (the default) started before minute 0, timing measured; synthetic is only a labelled fast preview.
- 1.1.0 (2026-12-11): `make dev` also starts the job worker; no-worker and interrupted fixes (I-27).
- 1.0.0 (2026-12-11): first version (I-24).
