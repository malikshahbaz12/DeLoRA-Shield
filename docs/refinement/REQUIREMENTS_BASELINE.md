---
title: Requirements baseline (refinement Phase 0)
status: accepted
owner: Waqar
version: 1.0.1
last_updated: 2026-12-27
applies_to: v0.5.0-dev
---

# Requirements baseline

> **This is the state of 2026-12-22**, kept so that later work can be compared with it. The bridge, the containers and more
> were built after it. Today's state: [RELEASE_VERIFICATION](../RELEASE_VERIFICATION.md#requirements).

What each requirement of [REQUIREMENTS](../requirements/REQUIREMENTS.md) rests on today: the code,
the tests and the measurement. The refinement may not make any row worse. Phase 6 repeats this table
with fresh evidence.

**Met**: acceptance criteria met, with evidence. **Partly**: some criteria are met; the gap is named.
**Not met**: the work is still to do.

## Functional requirements

| ID | State | Code | Tests | Evidence and gap |
|---|---|---|---|---|
| FR-1 fine-tuning | Partly | `delora_client/training/lora_trainer.py`, `causal_cls.py` | `test_training_tiny.py`, `test_causal_lm_federated.py` | DistilBERT: 88.9% against 87.4% head only (RESULTS M1). TinyLlama: code tested on llama-tiny, no recorded run (lab PC). |
| FR-2 q/v layers only | Met | `delora_common/registry.py`, `stage0_validate.py` | `test_common.py`, `test_lora_attaches_only_to_q_and_v`, `test_wrong_layer_names` | Any other tensor is REJECTed. |
| FR-3 Non-IID split | Met | `delora_client/data/partition.py` | `test_partition.py` | Heatmaps for alpha 0.1, 0.5 and 1.0 in RESULTS M2. |
| FR-4 attacks to 60% | Met | `delora_client/attacks/`, `simulation/` | `test_attacks.py`, `test_training_tiny.py`, `test_adaptive_p3_04.py`, `test_same_data_ring_trains_on_one_partition` | FedAvg reaches 99.8% attack success at 40% Sybils (RESULTS V-1). |
| FR-5 spectral analysis | Met | `stage1_spectral.py` | `test_stage1.py`, `test_stage1_v2.py`, `test_exact_spectrum_p2_01.py`, `test_golden_verdicts.py` | Spectrum, ratio and per-client scores in every round result. |
| FR-6 measured thresholds | Partly | `delora_lab/calibrate.py`, `policies/*.yaml` | `test_lab.py`, `test_calibrate_norm_alignment.py`, golden policy hashes | Calibrated on E-1. Held-out honest false positives 0%. Held-out recall 66.7% at 20% attackers misses the 80% target; 87.5% and 94.4% at 40% and 60%. |
| FR-7 temporal memory | Partly | `stage2_temporal.py` | `test_stage2_p3_01.py`, `test_stage2_api_p3_01.py`, `test_golden_verdicts.py` | BLOCK works on synthetic rounds. Its values are not fitted yet (P3-05), so no shipped policy turns it on. |
| FR-8 trimmed-mean merge | Met | `aggregation/robust.py`, `delora_lab/federated.py`, `delora_api/studio/` | `test_aggregation_audit_detection.py`, `test_federated.py`, `test_studio_i29.py` | Merges ALLOWed updates only. Compared with six other methods in RESULTS P2-08 (one round). |
| FR-9 stake, commit-reveal | Partly | `StakingVault.sol`, `RoundCoordinator.sol` | `StakingVault.t.sol`, `RoundCoordinator.t.sol` | Written and tested locally. Not deployed; supervisor review P4-01 is open. |
| FR-10 slashing 50/50 | Partly | `SlashingEngine.sol` | `SlashingEngine.t.sol` (fuzz: every unit accounted for), `Invariants.t.sol` | As FR-9. |
| FR-11 bridge | Not met | none | none | Work packages P5-01 to P5-07. |
| FR-12 live dashboard | Partly | `delora-dashboard/`, `delora_api/events/` | dashboard unit and browser tests, `test_api_i15.py` | Clusters are live in 3D and 2D. Slashing events wait for FR-11. |
| FR-13 stress tests | Met | `delora_lab/runner.py`, `report.py` | `test_lab.py`, `test_report_*.py`, `test_prereg.py` | V-1 and E-1 to E-5 with manifests in RESULTS. Multi-round v3 (P2-07) is unfinished. |
| FR-14 attribution | Met | `firewall/attribution.py`, `evaluation/attribution.py` | `test_attribution_p2_04.py` (verdicts byte-identical), `test_attribution_eval_p2_05.py`, `ClientsPage.test.tsx` | Held-out confusion matrix with intervals in RESULTS P2-05. Off in the default policy. |
| FR-15 deployable service | Not met | `deploy/observability/`, `docs/ops/` | `test_ops_i34.py`, CI `security` job | Backup, restore, metrics and scans exist. No images, no `make up`, no INSTALL guide, no outside installation. |

## Non-functional requirements

| ID | State | Code | Tests | Evidence and gap |
|---|---|---|---|---|
| NFR-1 Stage 1 under 2 s | Met | `stage1_spectral.py` | `test_stage1_under_two_seconds_at_distilbert_scale` | Slowest recorded 20-client round 801 ms (Benchmarks page, i5-8250U). |
| NFR-2 raw data stays with the client | Met | `artifacts.py`, `pipeline.py` | `test_repo_rules.py` | Updates carry adapter tensors and metadata only. The simulator runs all clients on one computer, so this is a property of the format, not of a network. |
| NFR-3 no cost | Met | CPU install by default, GPU packages in the `gpu` extra | CI on CPU | No paid service is used. |
| NFR-4 hashes on chain only | Met | `RoundCoordinator.sol`, `delora_common/hashing.py` | `test_CommitmentIsTheSpecifiedHash`, `test_MetricsHashIsUsedOnce` | Contracts store 32-byte hashes; addresses of files appear in events only. |

## Rules that protect the results

| Rule | Test |
|---|---|
| Simulator labels never reach the engine (ADR-006) | `test_only_evaluation_reads_ground_truth`, `test_engine_never_imports_client` |
| Studio roles stay in the Studio database | `test_no_role_in_any_file_the_round_produces`, `test_engine_gets_only_the_round_folder` |
| Same seed and policy, same verdicts | `test_golden_verdicts.py` |
| Shipped policies never change | hashes in `verdicts_golden.json` |
| Numbers on screen come from the API | `npm run check:literals` |
| One light theme, no gradients | `npm run check:theme` |

## Changelog

- 1.0.1 (2026-12-27): a note on top that this is a snapshot; no row changed.
- 1.0.0 (2026-12-22): Phase 0 baseline.
