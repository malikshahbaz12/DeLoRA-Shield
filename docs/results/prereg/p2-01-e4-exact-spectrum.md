---
title: "Pre-registration: E-4 re-run with the exact factor-space spectrum (P2-01)"
status: active
owner: Shahbaz
version: 1.0.0
last_updated: 2026-12-17
applies_to: v0.5.0-dev
prereg_id: p2-01-e4-exact-spectrum
prereg_status: frozen
frozen_utc: 2026-12-17T16:28:10Z
---

# Pre-registration: E-4 re-run with the exact factor-space spectrum (P2-01)

## Hypothesis

1. **Speed (NFR-1).** With the P2-01 Stage 1 code, every E-4 engine variant analyses a 20-client
   DistilBERT round in at most 2 s on the laptop CPU, including product/median, which still has to
   materialise every dW. Before the change the product variants took 4.3 s to 19.3 s per round
   (RESULTS.md E-4 table, manifest created 2026-12-10T19:03:13Z).
2. **No change in what Stage 1 decides.** P2-01 changes how the same quantities are computed, not
   what is computed. For every (variant, ratio, seed) the re-run gives the same `triggered`,
   `rejected`, TP, FP, FN, TN and skewed-honest FP as the baseline, and every AUROC agrees within
   1e-6.

Either part can fail; a failure is reported as such.

## Configurations

`experiments/configs/e4_representation.yaml` unchanged: the nine E-2 development rounds
(backdoor Sybil ring, 20 clients, alpha 0.5, ratios 0.2, 0.4 and 0.6, seeds 0 to 2), DistilBERT,
LoRA r=8, alpha 16; policy `policies/v1.yaml` (0.2.0); six engine variants (factors and
product, each with none, mean and median centring). No retraining: the rounds are re-analysed.

## Seeds

Development seeds 0, 1 and 2 only (the same rounds as the baseline). No threshold, rule or
reference is fitted in this run, so no held-out seed is needed or used.

## Metrics

- Per round: Stage 1 wall time (`stage1_seconds`, `time.perf_counter` around the analysis) and
  peak dense memory (`stage1_memory_bytes`).
- Per variant: the maximum Stage 1 time over its nine rounds, compared with 2 s.
- Per (variant, ratio, seed): the decision fields and AUROCs listed in hypothesis 2, compared with
  the committed baseline `docs/results/e4_before_p2_01.json` (copied from the 2026-12-10 run
  before this file was frozen).

## Pass and fail criteria

- NFR-1 (quoted from REQUIREMENTS.md, not redefined): "Spectral analysis under 2 s on a standard
  CPU for a 20-client round." Met for a variant when its maximum Stage 1 time over nine rounds is
  at most 2 s. Reported per variant as met or not met with the measured time.
- Hypothesis 2 holds when every compared field is equal (AUROC within 1e-6). Any difference is
  listed by (variant, ratio, seed, field).

## Analysis plan

The generator adds one guarded section to RESULTS.md: a per-variant table (rounds, Stage 1 time
max and median, before and after, peak memory, NFR-1 met) and a line stating whether hypothesis 2
held, with any differences listed. The legacy E-4 table re-renders from the new run. If the run
does not finish, that is reported and the section is not generated.

## Hardware and software

Laptop: Intel i5-8250U (4 cores, 8 threads), no CUDA; Python 3.11, NumPy 2.4.6, SciPy 1.17.1.
Code at commit fb3e417 plus the uncommitted P2-01 changes to `stage1_spectral.py` (BLAS Gram;
threaded, bit-identical median for product/median); the manifest records the commit and the
dirty flag. Expected duration from the profile: under 5 minutes.

## Changelog

- 1.0.0 (2026-12-17): frozen before the run.
