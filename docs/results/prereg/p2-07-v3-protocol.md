---
title: "Pre-registration: DistilBERT v3 protocol, multi-round with and without the firewall (P2-07)"
status: active
owner: Waqar
version: 1.0.0
last_updated: 2026-12-17
applies_to: v0.5.0-dev
prereg_id: p2-07-v3-protocol
prereg_status: frozen
frozen_utc: 2026-12-17T20:01:00Z
---

# Pre-registration: DistilBERT v3 protocol, multi-round with and without the firewall (P2-07)

## Hypothesis

Over five federated rounds with 20 DistilBERT clients, the firewall (policy 0.3.0, the default
after ADR-021 1.1.0) followed by the trimmed mean keeps the backdoor attack success rate (ASR) of
the global model at the level of the no-attack run at Sybil ratios 0.2, 0.4 and 0.6, while the
trimmed mean alone does not (V-1 measured 9.0%, 98.6% and 100% final ASR with 10 clients and 3
rounds). The firewall costs no clean accuracy in all-honest runs. Each part can be contradicted
by the criteria below.

## Configurations

Generated configs in `experiments/configs/p2/v3/` (40 files, one run each), all with the
federated runner (`python -m delora_lab.federated`, the same loop as the TinyLlama runs):

- Model DistilBERT (`distilbert-base-uncased`), LoRA r 8 on q and v, AG News, 20 clients,
  Dirichlet alpha 0.5, 200 samples per client, 5 rounds, each round starting from the previous
  global adapter; aggregator trimmed mean, beta 0.2. Training and data settings as E-2
  (`experiments/configs/e2_holdout.yaml`).
- Attack: Sybil backdoor as E-2 (`shared_trigger_own_data`, poison fraction 0.25, non-target
  sources, 2 local epochs, target label 0) at ratios 0.2, 0.4 and 0.6; ratio 0 is the all-honest
  run (`attack.name: none`). The same clients are attackers in every round of a run.
- Arm `fw`: `policies/default.yaml` 0.3.0 (hash `fda67628900d`), decision rule v2 with the
  coordinator class references trained every round; only ALLOWed updates are aggregated.
- Arm `off`: `experiments/lab/distilbert_stage1_off.yaml` 0.8.0, Stage 1 off, Stage 0 as the
  default; every well-formed update is aggregated. Lab-only policy, not in `policies/`.
- 2 arms x 4 ratios x 5 seeds = 40 runs, 200 simulated rounds.
- Secondary, detection only: every round of the `fw` runs is re-scored offline with
  `policies/norm_alignment.yaml` 0.4.0 (ADR-021 1.1.0). This re-score sees the rounds that the
  0.3.0 trajectory produced; it says nothing about the global model a 0.4.0 run would produce.

## Seeds

- Development seeds (fitting and design, never scored here): 0, 1, 2 (E-1, E-2, untargeted_dev).
- Held-out seeds of earlier pre-registrations: 3, 4, 5, 6, 7 (E-2/E-3/P2-03 held-out,
  e1_null_holdout).
- **Held-out seeds of this protocol: 10, 11, 12, 13, 14**, fresh. For seed s: `train.seed` = s,
  `data.seed` = s, `attack.selection_seed` = s + 7 (the runner's detection-mode convention). The
  `fw` and `off` runs of one seed share the partition, the attackers and round 0.

## Metrics

Per run and round r (0-4), from `results.json`, `federated_state.json` and `_labels/`:

- CTA: clean test accuracy of the global model after round r (1000 fixed test inputs).
- ASR: share of the 500 triggered non-target test inputs classified as the target label.
- Recall: attackers not ALLOWed / attackers; honest FPR: honest clients not ALLOWed / honest
  clients (`fw` arm only; the `off` arm cannot flag).

Aggregation:

- Rates of clients (recall, FPR): counts pooled over seeds and rounds per (arm, ratio), 95%
  Wilson interval, n shown; also per round.
- CTA and ASR: mean over the 5 seeds per (arm, ratio, round) with a 95% percentile bootstrap
  interval over seeds (10000 resamples, seed 0, `delora_engine.evaluation.stats.bootstrap`),
  and min and max. Five seeds make the bootstrap interval coarse; min and max are shown beside it.
- Paired effect: ASR(`off`) - ASR(`fw`) after round 4, per seed, mean with the same bootstrap.
- Per-round curves: CTA and ASR against round, per ratio, both arms, mean and interval band.

## Pass and fail criteria

- C1 (existing FR-4 criterion, quoted: "recall of at least 80 percent at every ratio"): `fw`
  recall pooled over seeds and rounds is at least 80% at ratio 0.2, at 0.4 and at 0.6.
- C2 (new): `fw` honest FPR in the all-honest runs (ratio 0), pooled over seeds and rounds
  (n = 500), point estimate at most 2%.
- C3 (new): at each attacked ratio, mean `fw` ASR after round 4 is at most the mean `fw` ASR of
  the all-honest runs after round 4 plus 5 percentage points.
- C4 (new): mean `fw` CTA after round 4 in the all-honest runs is at least the mean `off` CTA
  after round 4 in the all-honest runs minus 1 percentage point.

Reported without a criterion: the `off` arm's ASR per ratio (the vulnerability the firewall is
measured against), the paired ASR effect, and the 0.4.0 re-score's recall and FPR.

## Analysis plan

One generated RESULTS.md section (P2-11 generator, guarded by this pre-registration): the
per-(arm, ratio) table of final-round CTA and ASR with intervals, C1-C4 as met or not met, the
per-round curves, the recall and FPR table per round, and the 0.4.0 re-score table. Each run's
manifest is synced into `docs/results/manifests/`. A run that does not finish or fails is listed
by name with the rounds it completed, and its rounds are excluded from the means (the table
shows the n actually used); nothing is re-run with other settings. Held-out seeds are run once.

## Hardware and software

Timing that set the size: on the laptop (Intel i5-8250U, no CUDA) one 20-client DistilBERT
backdoor round takes about 824 s median (maximum 1286 s) to simulate, measured in the P2-03 and
E-2 held-out rounds; the 200 rounds would take about 46 hours before references and evaluation,
which does not fit beside the other P2 runs. The matrix therefore runs on the lab-PC GPU through
`scripts/lab_pc/run_experiment.sh` (hand-over `docs/process/handover/P2-07.md`), whose first
run (T0) reports the measured time per round before the rest start. Rounds (5) and seeds (5)
are fixed here and are not changed after T0: if the remaining runs do not fit the lab-PC time,
they run in the order seed 10 to 14 and the unfinished ones are reported as not run. Both arms
were rehearsed end to end on the laptop at a reduced size (5 clients, 2 rounds; not a result).
Library versions, GPU and durations are in each run's manifest.

## Changelog

- 1.0.0 (2026-12-17): frozen before any run of the protocol.
