# Changelog

All notable changes to this project are documented here. Format:
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow the milestone tags
(v0.1.0 = M1, v0.2.0 = M2, v0.4.0 = 40% submission).

## [Unreleased]

### Added
- I-01: uv workspace (`delora-common`, `delora-client`, `delora-engine`, `delora-lab`), Python 3.11,
  `uv.lock` with CPU-only torch, Makefile, pre-commit, GitHub Actions CI.
- I-02: documentation set (requirements, threat model, architecture, interfaces, ADR-000..011,
  audit findings register, roadmap, contributing, related work, master context).
- I-03: typed experiment config, versioned firewall policy with hashing, model registry
  (DistilBERT `q_lin/v_lin`, TinyLlama `q_proj/v_proj`), safetensors artifact schema,
  generated CONFIG_REFERENCE with a drift test.
- I-04: coordinator-trained frozen head (ADR-009), CPU LoRA trainer, `delora_client.train` CLI.
- I-05: Colab QLoRA notebook for TinyLlama and `training/causal_lm.py`.
- I-06: Dirichlet partitioner with skew report and heatmaps.
- I-07: attack library: backdoor, Gaussian noise, sign-flip, adaptive-Sybil stub; CTA/ASR metrics.
- I-08: round simulator with isolated ground truth, manifests and resume.
- I-09: FedAvg, coordinate median, trimmed mean; Krum and FoolsGold stubs; global CTA/ASR evaluation.
- I-10: Stage 0 validator (12 rules with reason codes), verdict records with evidence hashes,
  append-only audit log, firewall CLI.
- I-11: Stage 1 spectral engine (factors/product, none/mean/median centring, per-client
  spectral/peer/combined scores, decision v1), Stage 2 stub.
- I-12: experiment runner, null calibration, detection metrics, figures, RESULTS generator, demo script.
- Threshold-free AUROC of the Stage 1 scores in every detection table (`evaluation.detection.auroc`).
- Post-hoc (not adopted) round-relative peer z-score analysis, `docs/results/posthoc_peer_z.py`.
- Stage 1 decision rule v2 (ADR-012): coordinator class references
  (`delora_client.training.reference`, CLI and cache), label-skew projection and
  `projected_peer` / `class_energy` scores, projected-space PCA, `reference_dir` in the
  pipeline and firewall CLI, `tau_projected_peer` calibration.
- Pre-registered held-out experiments `e1_null_holdout`, `e2_holdout`, `e3_holdout`
  (`make holdout`) and their RESULTS section, which checks the ADR-012 criteria.
- `policy=<path>` engine variants, so v1 and v2 are scored side by side on the same rounds.
- Demo: coordinator reference step, scree and projected scatter figures; E-2 client profile.
- I-13: `delora-api` package (FastAPI, read only): `create_app(settings)`, `DELORA_API_*` settings,
  request ids, JSON request logs, RFC 9457 problem+json errors; `/api/v1` health, system (derived
  run mode), experiments, rounds, round detail and clients over an index of run ids; committed
  `delora-api/openapi.json`; `make api`, `make openapi`, `make backfill` (docs/architecture/API.md).
- I-13: `round_result.json` (IF-ENGINE-4), written by the pipeline for every firewall run and at
  round level for the primary run only; backfill for existing runs; simulator manifests carry
  `simulated: true`.
- I-14: read API endpoints for projection (3-D PCA via the engine's `client_matrix()`, cached
  per input hash), client history, cursor-paginated audit log, policies with first-use time,
  results with benchmark gates (`experiments/gates.yaml`), and the simulation ground-truth
  overlay (simulated rounds only, through `evaluation/detection.py`).
- `stage1_spectral.client_matrix()`: Stage 1's normalisation and centring as a public function;
  `analyse()` calls it. Bit-identical to the previous engine (golden test).
- I-15: event broadcaster (500-event replay buffer, resync) with an artifact tailer and
  `WS /api/v1/ws/events` (docs/architecture/TELEMETRY_EVENTS.md); Detection Lab job queue
  (one worker process; synthetic and real modes; 409 when busy; cancel removes partial output;
  403 unless `DELORA_LAB_ENABLED=1`); `GET /chain/status` (configuration only).
- The I-11 synthetic round generator moved unchanged to `delora_engine.evaluation.synthetic`
  (DR-002 testbed); the synthetic lab policy calibrated on it
  (`experiments/lab/synthetic_policy.yaml`).
- I-16: new `delora-dashboard` (Vite, React 18.3, strict TypeScript, Tailwind v4 via
  `@tailwindcss/vite`), nine lazy routes each with an error boundary, an openapi-fetch client with
  the generated `schema.d.ts` (`make api-types`), one TanStack Query hook per endpoint, problem+json
  parsed into `ApiError` with the request id, fixtures recorded from the real API and served by MSW,
  a rendered-literal check (ADR-008), Playwright, `make dev`, and a CI `dashboard` job
  (docs/ui/README.md).
- I-17: design system: tokens (light and dark), verdict colours with a shape per verdict, Radix
  primitives, app shell with live-connection indicator, provenance tooltips naming the endpoint and artifact behind a number.
- I-18: Overview page: run and round pickers in the URL, stat tiles, round phase stepper (M4/M5
  phases shown as not yet available), highest-risk clients, scree preview, client drawer.
- I-19: Spectral page: scree with the lambda threshold, per-client statistic with its threshold,
  3D cluster view (three.js, instanced, keyboard orbit, lazy) with a 2D fallback and a table view,
  and the "Simulation ground truth" overlay for simulated runs only (ADR-006).
- I-20: Clients page: filters in the URL, compact rows, virtualised table, client history and
  audit records in the drawer.
- I-21: Detection Lab page: form with the API's limits, job progress over the event stream,
  verdict summary, cancel, links into Overview and Spectral; disabled and busy states.
- I-22: Benchmarks (gates as Pass / Missed / Not measured beside their targets, detection and
  E-5 charts, V-1 baseline), Audit log (filters, cursor paging), Policy (versions, parameter
  diff) pages.
- I-23: Chain and ledger page: not deployed, simulated (watermarked) and Anvil/Sepolia modes;
  read-only viem reads of code, round id and events.
- I-24: Playwright suites for routes (axe, both themes), flows, keyboard, visual baselines and
  performance budgets; UI guide, design tokens, accessibility, chain view, performance docs;
  demo runbook; screenshots of real runs.
- E-5 timing-only scaling experiment (`experiments/configs/e5_scaling.yaml`, `make scaling`,
  `delora_lab.scaling`): Stage 1 time at 5, 10, 20, 40 and 60 clients, no attack.
- API: `lab_mode` on experiments, `aggregate` on round detail.
- E-5 section in RESULTS (`delora_lab.report`).

### Fixed
- API: the run index is refreshed before each Detection Lab event, so a client that refetches
  `/experiments` on `lab.job.finished` sees the new run (it was cached for up to 2 s and the
  console's "Open in Overview" could show a run it did not know yet).

### Moved
- The prototype dashboard moved unchanged to `legacy/delora-dashboard-v0/` (I-16).

### Changed
- Policy 0.2.0: thresholds calibrated on E-1 seeds 0-2; client rule is peer AND spectral (ADR-010).
- Policy 0.3.0 (default): decision rule v2, `tau_projected_peer` 0.2849 (E-1 seeds 0-2).
  v1 frozen in `policies/v1.yaml`; the policy hash omits new fields at their legacy defaults, so
  published hashes are unchanged.
- E-4 runs on the v1 policy (v2 requires the factors representation).
- Pre-plan code, data and documents moved to `legacy/` (audit findings A1-A16).

### Known issues
- Decision rule v1 detects no Sybil in E-2/E-3 (recall 0, FPR 0) although the peer score ranks
  attackers above honest clients (AUROC 1.0 in 7/9 E-2 rounds). See ADR-010 Outcome;
  superseded by v2 (ADR-012).
- Stage 1 collusion scores do not catch untargeted noise/sign-flip attackers (by design;
  measured recall 0 under v1 and v2).
- Colab QLoRA notebook not yet executed on a T4.
- Held-out evaluation of decision rule v2 (ADR-012, pre-registered): honest FPR 0 (pass); recall
  0.667 at 20% attackers misses the 0.8 target (0.875 at 40%, 0.944 at 60%).
- Backdoor ASR with the firewall in the loop is not measured yet (needs the M4 aggregation path).
