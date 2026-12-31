---
title: Progress ledger
status: living
owner: Shahbaz, Waqar
version: 1.31.0
last_updated: 2026-12-31
applies_to: IMPLEMENTATION_PLAN 3.4.0
---

# Progress ledger

One row per work package (WP) of [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md). Every session that runs a phase prompt from [PROMPT_PACK.md](PROMPT_PACK.md) reads this file first, resumes at the first WP that is not `done`, and updates the row after each WP.

Status values: `todo`, `doing`, `done`, `partial`, `blocked`, `waiting-user` (a hand-over file under [handover/](handover/README.md) says what is needed). Evidence is a commit, a test name or a manifest path; never a number without its manifest.

Tier, owner suggestion and person-days (pd) are copied from the plan; the plan wins if they differ.


## P0. Baseline and governance

| WP | Tier | Owner | pd | Status | Date | Evidence |
|---|---|---|---|---|---|---|
| P0-01 | 1 | Shahbaz | 0.5 | done | 2026-12-17 | 8b979a8, 6e9b289, 19bf664, 198f68d, 102aa83, e187279, 02c3280 pushed to origin/feat/production-v1 |
| P0-02 | 1 | Shahbaz | 0.5 | done | 2026-12-17 | Docker Engine 29.10.2, Compose v5.8.1; hello-world runs without sudo after a reboot with Ubuntu's runc AppArmor profile disabled (handover/P0-02.md) |
| P0-03 | 1 | Shahbaz | 1.5 | done | 2026-12-17 | REQUIREMENTS 1.3.0 (FR-14, FR-15); ROADMAP 1.3.0; ADR-017..020 proposed; commit f836cc1 |
| P0-04 | 1 | Waqar | 1 | done | 2026-12-17 | docs/results/prereg/TEMPLATE.md; delora_lab/prereg.py; delora-lab/tests/test_prereg.py (7 tests); ADR-008 1.1.0; commit f2229d2 |

## P1. Real-LLM foundation (M1)

| WP | Tier | Owner | pd | Status | Date | Evidence |
|---|---|---|---|---|---|---|
| P1-01 | 1 | Waqar | 2 | waiting-user | 2026-12-17 | needs a CUDA GPU: handover/P1-01.md (H1, measure_step.py on the lab PC or notebooks/colab_qlora_tinyllama.ipynb); code 6c676e9 |
| P1-02 | 1 | Waqar | 2 | done | 2026-12-17 | textdata prompt builder, label words, LabelTokens; tests test_causal_lm_federated (prompt/label/truncation) |
| P1-03 | 1 | Waqar | 4 | done | 2026-12-17 | training/causal_cls.py, setup/round causal branch; test_simulate_rounds_on_llama_tiny; DistilBERT golden test |
| P1-04 | 1 | Waqar | 2 | done | 2026-12-17 | reference.py class_count + prompt in key; test_class_references_on_llama_tiny |
| P1-05 | 1 | Waqar | 2.5 | done | 2026-12-17 | evaluation_ml.evaluate_causal (cta, asr, ftr, heldout_loss); test_planted_trigger_is_learned_and_measured |
| P1-06 | 1 | Shahbaz | 1 | done | 2026-12-17 | test_attacks.py llama-tiny backdoor/noise/sign-flip cases |
| P1-07 | 1 | Waqar | 1.5 | done | 2026-12-17 | delora_lab/federated.py (resumable, firewall-gated merge); delora_common/hosts.py; 422 model-needs-gpu; capabilities.models; tests test_federated.py, test_host_rule_p1_07.py |
| P1-08 | 1 | Waqar | 1.5 | waiting-user | 2026-12-17 | notebooks/colab_federated_tinyllama.ipynb written (6c676e9); one GPU execution = H2 of handover/P1-11.md (handover/P1-08.md) |
| P1-09 | 1 | Shahbaz | 3 | done | 2026-12-17 | delora_api/ops/import_run.py, delora-admin import-run, delora_lab/bundle.py; ExperimentSummary.source; ReplayTag; 22 security tests test_import_run_p1_09.py; Vitest replay.test.tsx (fixture recorded from a real imported llama-tiny run) |
| P1-10 | 2 | Shahbaz | 3 | partial | 2026-12-17 | worker job `probe`, API IF-API-20 (Operator creates, Viewer reads), console Probe panel; delora-worker/tests/test_probe_p1_10.py (7, end to end on llama-tiny), probe.test.tsx (6, fixtures from a real API), Playwright flow passes; TinyLlama latency waits for the H2 run (measured on this laptop at Ingest H2) |
| P1-11 | 1 | Waqar | 4 | waiting-user | 2026-12-17 | Part A done: experiments/configs/p1 (FILL_FROM_P1_01 guard), calibrate --federated-run, draft prereg docs/results/prereg/p1-tinyllama-backdoor.md; H2/H3 in handover/P1-11.md |
| P1-12 | 1 | Waqar | 1 | done | 2026-12-17 | 6c676e9: scripts/lab_pc (check_env, setup, measure_step, run_experiment, pack_bundle), shellcheck clean; --cpu-smoke flow tested in delora-lab/tests/test_lab_pc_scripts.py (setup on a scratch clone, run, pack, import-run) |

## P2. Detection and attribution

| WP | Tier | Owner | pd | Status | Date | Evidence |
|---|---|---|---|---|---|---|
| P2-01 | 1 | Shahbaz | 1.5 | done | 2026-12-17 | Profile: product_gram 1.89 s of which 1.85 s in a 4-index einsum, product/median 4.6 s in np.median and fresh buffers; BLAS Gram, threaded bit-identical median, product_singular_values (QR core); tests test_exact_spectrum_p2_01.py (ranks 1/4/8/16, 768x768 and 256x2048, seeds, rank-deficient, median bit-identity); prereg p2-01-e4-exact-spectrum frozen before `make e4`; RESULTS P2-01 section: NFR-1 met by all six variants (product/median 1.89 s max, was 19.3 s), decisions and AUROC unchanged |
| P2-02 | 2 | Shahbaz | 3 | done | 2026-12-17 | firewall/sketch.py seeded random sign projection (Achlioptas), policy stage1.sketch_dim/sketch_seed (exact stays default; refused with median centring, product, alignment); JL bound 2eps/(1-eps) derived; TinyLlama-size test (D=1,126,400, n=20): max cosine change 0.087 at k=1024 (bound 0.59), 0.158 at 512, 0.060 at 2048; slower than exact at n=20 (memory/dimension use only); ADR-003 1.2.0 |
| P2-03 | 1 | Shahbaz | 4 | done | 2026-12-18 | ADR-021; Stage 1 norm bound and reference/cohort alignment (QUARANTINE only), policy fields off by default (hashes and reports unchanged), policies/norm_alignment.yaml 0.4.0; `calibrate --norm-alignment` on E-1 seeds 0-2; tests test_norm_alignment_p2_03.py, test_calibrate_norm_alignment.py; prereg p2-03-norm-alignment frozen; held-out run `make p2-03-heldout` queued after the development rounds; held-out done (p2_03_heldout, 36 rows): noise recall 100% at ratio 0.2 and 0.4, 0% at 0.6 (C1 not met); sign-flip 4-8% (C2 not met); C3 met; C4 met at the limit (FPR 3.0% vs 0.0%); ADR-021 1.1.0: default stays 0.3.0, P2-07 scores both |
| P2-04 | 1 | Shahbaz | 7 | done | 2026-12-17 | rules fitted on dev seeds 0-2 (36 rounds, 720 clients) and frozen in policies/attribution.yaml 0.5.0 (hash 443f47095bed): noise = eff rank + |cos ref| (norm z dropped, J 0.49); backdoor = eff rank + projected peer; sign-flip rule fully dropped (no condition reaches J 0.5); ring_cos 0.140; ADR-017 1.1.0 accepted; attribution_fit --write-policy |
| P2-05 | 1 | Waqar | 3 | done | 2026-12-17 | item 1: delora_engine/evaluation/stats.py (Wilson, percentile bootstrap >= 10,000 resamples, fixed seed), test_stats_p2_05.py; item 2: evaluation/attribution.py confusion matrix (unknown kept), per-class precision/recall (Wilson), ring-vs-lone and exact-group accuracy, time to first flag; delora_lab.attribution_eval; item 3: prereg p2-05-attribution frozen (policy 0.5.0), configs p2_05_attr_{backdoor,untargeted}, make p2-05-heldout (frozen and run after the P2-04 fit); held-out scored once (policy 0.5.0, seeds 3-5, 540 client-rounds): backdoor holds (77.8% payload recall, 100% precision), noise holds (100% precision, recall 0 at ratio 0.6), sign-flip fails as predicted (all unknown); no honest client given a payload; ADR-017 1.2.0. p2_05_attr_backdoor manifest marked dirty: docs-only edits (ADR-021, PROGRESS) uncommitted when it finished |
| P2-06 | 1 | Waqar | 3 | waiting-user | 2026-12-17 | Part A done: policies/tinyllama.yaml 0.6.0 measurement policy for the clean run (rule v2 + ADR-021 scores, infinite thresholds); `calibrate --federated-run ... --write-policy --version` writes the calibrated version; configs experiments/configs/p2/p2_tinyllama_{noise,sign_flip}-s101..103; draft prereg p2-tinyllama-untargeted; hand-over handover/P2-06.md (H4, after P1-11 H2); CPU rehearsal test_v2_measurement_run_end_to_end |
| P2-07 | 1 | Waqar | 3 | waiting-user | 2026-12-17 | prereg p2-07-v3-protocol frozen (5 rounds, seeds 10-14, fw 0.3.0 vs Stage 1 off 0.8.0 at ratios 0/0.2/0.4/0.6, 40 runs); 40 configs in experiments/configs/p2/v3/ (both arms rehearsed on CPU at reduced size); laptop timing ~824 s/round -> ~46 h, so lab-PC hand-over P2-07.md (H5) |
| P2-08 | 2 | Waqar | 5 | done | 2026-12-22 | aggregation/baselines.py Multi-Krum, FoolsGold, FLTrust (class-reference server update, adaptation in ADR-015 1.1.0), planned.py removed; aggregate_round + RoundContext; known-answer tests incl. identical Sybils; capabilities (all available, fltrust added); Studio arms krum/foolsgold/fltrust opt-in (fltrust real only); runner sweep mode comparison; prereg p2-08-baselines frozen; configs p2_08_compare_{backdoor,untargeted}, make p2-08-compare. Run once on the held-out rounds (189 rows; manifests p2_08_compare_backdoor, p2_08_compare_untargeted, _p2_08_trust): expectation 1 held, FoolsGold half of 2 and all of 3 did not hold; ADR-015 1.3.0 section 10. Disclosed in RESULTS: untargeted run restarted after an interruption, dirty flag from an uncommitted notebook, timings measured under load, FoolsGold rule corrected from dropped clients to weights before the weights were computed |
| P2-09 | 2 | Waqar | 4 | done | 2026-12-22 | audit done: factor averaging misses the mean honest product by 22.3% (95% 20.6-24.1) on DistilBERT E-1, 0.73% on llama-tiny (ADR-015 1.2.0, docs/results/p2_09_factor_averaging*); product_mean_svd arm (lab + Studio, with and without firewall); frozen prereg p2-09-product-arm; run done (54 rows; manifests p2_09_product_backdoor, p2_09_product_untargeted): product mean more exposed to the backdoor than FedAvg (ASR 78.5% against 18.2% at ratio 0.6), firewall lowers it to 18.4%; default merge unchanged (ADR-015 1.3.0) |
| P2-10 | 2 | Shahbaz | 2 | done | 2026-12-22 | delora_lab.ablation (each score alone, all, each removed; shipped rules as reference) over stored 0.4.0 reports; frozen prereg p2-10-ablation (smoke-check on p2_03_null_e1 disclosed); config p2_10_ablation_e2h, make p2-10-ablation; run done (9 rounds re-scored; manifests p2_10_ablation_e2h, _ablation): all six parts of the hypothesis held, with noise recall 0% at ratio 0.6; ADR-021 1.2.0 |
| P2-11 | 1 | Waqar | 2 | in-progress | 2026-12-22 | report_p2.py guarded sections for P2-05, P2-08, P2-09, P2-10 (placeholders until their manifests exist); attribution_eval writes a manifest; make attribution, make llm-run; tests with fabricated data; P2-08, P2-09 and P2-10 sections rendered 2026-12-22 with a mark for every pre-registered expectation (delora_lab.expectations); waiting: the P2-06 TinyLlama and P2-07 runs; P2-07 section generator delora_lab.v3_protocol (renders from complete runs, lists the rest), make p2-07-rescore; targets documented in docs/ops/CONFIGURATION.md 1.5.0 and README; TinyLlama sections (delora_lab.tinyllama_results: P1-11 backdoor and P2-06 noise/sign-flip, per-seed and pooled Wilson, criterion, reason counts, per-round CTA/ASR/FTR, GPU, peak memory now recorded per round by the federated runner); placeholders until the GPU bundles return |

## P3. Stage 2, merge, adaptive attacker

| WP | Tier | Owner | pd | Status | Date | Evidence |
|---|---|---|---|---|---|---|
| P3-01 | 2 | Shahbaz | 6 | partial | 2026-12-22 | ADR-019 1.1.0 design questions resolved (residual memory, founding cohort, state files, fit procedure); started before the P2 gate closed, with the user's approval (P2 waits only on runs in progress); stage2_temporal.py implemented (IMPLEMENTED = True), policy `stage2` block (hash unchanged while absent), pipeline `stage2_root`, history in `<run>/_stage2/`; tests test_stage2_p3_01.py (recurrence, BLOCK needs both, residual vs raw, reload and resume, pruning, tamper, persistent ring BLOCKed by round k, one-round outlier not), test_federated stage2 restart; waiting: BLOCK in a pre-registered run (P3-05) and the fitted parameters (ADR-019 accepted then) |
| P3-02 | 2 | Shahbaz | 2 | done | 2026-12-22 | probation for identities after the founding cohort (k rounds QUARANTINE, `S2:PROBATION`); tests: founding exempt, fresh client_id cannot shed a blocked history, pipeline late joiner |
| P3-03 | 2 | Waqar | 3 | partial | 2026-12-22 | federated runner merges ALLOWed updates only (since P1-07); Studio normal sessions now trimmed mean of ALLOW (worker); comparison against the baseline arm = P2-07 fw vs off (H5, waiting) |
| P3-04 | 2 | Shahbaz | 5 | done | 2026-12-22 | ADR-022 1.1.0; `adaptive_sybil` (decorrelation, norm matching, spreading and reduced strength, sleepers, relative-norm budget) in the simulator, the Studio (real and synthetic) and the capabilities catalogue; tests test_adaptive_p3_04.py (zero budget = plain backdoor, cosine reaches the target, budget never exceeded, norm match, dormant rounds = honest rounds, resume without retraining, round folder says nothing about the attack); its measurement is P3-05 |
| P3-05 | 2 | Waqar | 4 | waiting-user | 2026-12-22 | draft prereg p3-05-stage2 (fit on dev seeds 20-22, held-out = P2-07 fw runs re-scored once); 12 dev configs; delora_lab.stage2_fit, stage2_eval, report_p3 (guarded section); make p3-05-stage2-fit / -heldout; hand-over P3-05.md; 2026-12-27: the development runs need no GPU and no H5 (10 to 15 h on the laptop, `make p3-05-dev-local`), the whole way was rehearsed with 12 tiny runs (stop, power cut, cut-off zip, import, fit, an API with the new policy) and the faults of the queue that this showed were repaired, test_lab_pc_scripts.py; adaptive part prepared: draft prereg p3-05-adaptive 0.2.0, 39 run configs and a timing config, delora_lab.adaptive_eval, guarded section, make p3-05-adaptive-collect, notebook colab_p3_adaptive.ipynb, hand-over P3-05-adaptive.md (blocked on the Stage 2 fit) |
| P3-06 | 2 | Shahbaz | 2 | done | 2026-12-22 | first_flagged_round from Stage 2 history, rounds_in_ring and persistent_partners (additive, only with Stage 2); console S2 reason sentences, Persistence score, Temporal flag not-run state; API temporal_flag and spectral_flag from reasons; tests in test_stage2_p3_01.py, test_attribution_p2_04.py, test_stage2_api_p3_01.py |

## P4. Contracts

| WP | Tier | Owner | pd | Status | Date | Evidence |
|---|---|---|---|---|---|---|
| P4-01 | 2 | Waqar | 2 | waiting-user | 2026-12-22 | CONTRACTS.md 1.0.0; ADR-020 1.1.0 Part B accepted; supervisor review open (handover/P4-01.md) |
| P4-02 | 2 | Waqar | 1 | done | 2026-12-22 | commitment with chain id; test_CommitmentIsTheSpecifiedHash, test_CommitmentFromAnotherChainIsRejected |
| P4-03 | 2 | Waqar | 3 | done | 2026-12-22 | participant cap, honest set on chain, pooled split, round-based locks (A17); testFuzz_SlashConservesEveryWei, ParticipantCapGasTest |
| P4-04 | 2 | Waqar | 3 | done | 2026-12-22 | arbiter, appeal deadline, timelock; test_OnlyTheArbiterResolves, test_UnresolvedAppealCancelsAfterItsDeadline, test_ParametersChangeOnlyThroughTheTimelock |
| P4-05 | 2 | Waqar | 4 | done | 2026-12-22 | 57 Foundry tests, 1000 fuzz runs, 128 x 64 invariant calls; all of src/ covered; stale fuzz failure replayed and explained (CONTRACTS.md, Tests) |
| P4-06 | 2 | Waqar | 2 | done | 2026-12-22 | coverage, gas and Slither triage in CONTRACTS.md; `make contracts-lint` |
| P4-07 | 2 | Waqar | 1.5 | done | 2026-12-22 | local deploy from a clean copy; testnet script run only on a local chain with the testnet id; A5, A7, A11 closed; CI job `contracts` added, first CI run pending the push |
| P4-08 | 2 | Waqar | 1.5 | done | 2026-12-22 | THREAT_MODEL 1.4.0 chain section; no pause (ADR-020 B13) |

## P5. Bridge and live console

| WP | Tier | Owner | pd | Status | Date | Evidence |
|---|---|---|---|---|---|---|
| P5-01 | 2 | Waqar | 1 | done | 2026-12-24 | 04b5e56, 3480a52. Package `delora-bridge`, web3 8 pinned, `make chain`, `bridge`, `rehearse`, `abi`. Started before gate P3 (no real policy can Block yet); say so in the report. Tests pass (2026-12-27). |
| P5-02 | 2 | Waqar | 2 | done | 2026-12-24 | e389a0c. Migration 0005 (0004 was taken by ADR-023), nine tables. Up and down tests pass on SQLite and PostgreSQL (2026-12-27). |
| P5-03 | 2 | Waqar | 2 | done | 2026-12-24 | 04b5e56. Encrypted key files, one seed for the clients' wallets; `enrol` and `keys` tried by hand. Tests pass (2026-12-27). |
| P5-04 | 2 | Waqar | 6 | done | 2026-12-24 | 04b5e56. Tried on Anvil: three rounds to the slash, SIGKILL in the commitments and during a report, a second pass, an empty database, stuck transactions (BRIDGE_RUNBOOK, What was tried). Tests pass (2026-12-27). |
| P5-05 | 2 | Waqar | 3 | done | 2026-12-24 | 04b5e56. Confirmed events only, block hashes checked again. Tests pass (2026-12-27). |
| P5-06 | 2 | Waqar | 1.5 | done | 2026-12-24 | 04b5e56. Every command run once by hand; the arbiter's needs no database. Tests pass (2026-12-27). |
| P5-07 | 2 | Shahbaz | 4 | done | 2026-12-24 | e389a0c. IF-API-25 (20 is the behaviour probe). `openapi.json` and `schema.d.ts` made again. Tests pass (2026-12-27). |
| P5-08 | 2 | Shahbaz | 3 | done | 2026-12-24 | e389a0c. Slashed stake per client in `GET /runs/{run_id}/attacks`. Tests pass (2026-12-27). |
| P5-09 | 2 | Shahbaz | 4 | done | 2026-12-24 | 7176060. On 2026-12-24 the open page followed a rehearsal from the verdicts to the slash in 16 s without a reload. Tests pass (2026-12-27). |
| P5-10 | 2 | Shahbaz | 6 | done | 2026-12-24 | 7176060. Slashed stake added; the open page changed from 0 to 400 DLORA without a reload. Tests pass (2026-12-27). |
| P5-11 | 2 | Shahbaz | 4 | done | 2026-12-22 | Started before the P3 gate. The 3D PCA, 2D view and scree existed (I-19); added the verdict log. |
| P5-12 | 2 | Shahbaz | 2 | done | 2026-12-22 | Started before the P2 and P3 gates (console only, no GPU). Attribution columns in Clients, detail in the drawer shared with Spectral; `ClientRow.attribution`. Shown only for policies with attribution rules, so not for the default policy 0.3.0. |
| P5-13 | 2 | Waqar | 4 | partial | 2026-12-24 | 04b5e56, 3480a52. `test_bridge_anvil.py` and its step in the CI job `contracts` are written; the tests pass on the laptop (2026-12-28); the green run on GitHub has to be looked at there. |
| P5-14 | 2 | Shahbaz | 3 | done | 2026-12-27 | 7176060. Recorded answers, unit, page and browser tests; all pass (2026-12-27). Documents done. |
| P5-15 | 2 | Waqar | 1.5 | done | 2026-12-24 | BRIDGE_RUNBOOK.md: each procedure run once on a local chain, with its result. |
| P5-16 | 2 | Waqar | 2 | partial | 2026-12-24 | 04b5e56. Written, off by default. Not tried: it needs the team's free Pinata account. |

Gate P5 is not declared. Seen by hand: ten clients with four attackers from the verdicts to the slash, a second
pass without a transaction, a killed bridge that went on, an appeal decided by command, both pages following
without a reload. The test suites pass since 2026-12-27. Missing: a green CI, and a slash that starts from trained updates,
which needs the Stage 2 policy (P3-05). The slash that was seen starts from generated updates.

## P6. Sepolia and deployable

| WP | Tier | Owner | pd | Status | Date | Evidence |
|---|---|---|---|---|---|---|
| P6-01 | 2 | Waqar | 3 | waiting-user | 2026-12-27 | Needs the team's keys and test ETH: handover/P6-01.md. The deploy script was simulated against the live network on 2026-12-25, and the steps were tried on a local chain with the same number (BRIDGE_RUNBOOK, section 8). |
| P6-02 | 2 | Shahbaz | 3 | done | 2026-12-24 | a8ffa5d. Images for API and worker, console, chain; Caddy instead of nginx; the bridge runs in the image of the API and the worker (3480a52; ADR-024, with sizes). Built from a fresh clone; the CI job `containers` builds them, its first run on GitHub has not been looked at. |
| P6-03 | 2 | Shahbaz | 3 | done | 2026-12-27 | a8ffa5d. `make up`, `up-server`, `down`, `logs`; profiles `local`, `server`, `chain`, `observability`; healthy on the laptop. 3480a52: the bridge with `WITH=chain`, a rehearsal settled in the containers. The drill of P6-08 starts the server profile with the chain and the bridge. |
| P6-04 | 2 | Shahbaz | 4 | partial | 2026-12-24 | a8ffa5d. CI jobs `containers` and `supply-chain`; accepted findings in THREAT_MODEL_CONSOLE. 3480a52: the job settles a round on the chain. Open: a green run on GitHub. |
| P6-05 | 2 | Shahbaz | 1.5 | waiting-user | 2026-12-28 | a8ffa5d, 6d70af8. `.github/workflows/release.yml` with signed statements for each image; every step that needs no GitHub was rehearsed on the laptop ([RELEASE_VERIFICATION](../RELEASE_VERIFICATION.md#rehearsal-of-the-release)). Open: the team starts it once by hand on GitHub, without publishing. |
| P6-06 | 2 | Shahbaz | 3 | done | 2026-12-24 | a8ffa5d. INSTALL.md with upgrade and way back; drill in docs/ops/BACKUP.md. |
| P6-07 | 2 | Shahbaz | 1.5 | done | 2026-12-24 | Started by hand with PostgreSQL 16, Prometheus and Grafana; results in docs/RELEASE_VERIFICATION.md. |
| P6-08 | 2 | Shahbaz | 3 | done | 2026-12-28 | `make drill` (scripts/server_drill.py, deploy/k6/load.js), record docs/ops/server_drill.json, page docs/ops/PERFORMANCE.md written from it (test_drill_page.py). 95% of the answers to 50 readers within 110 ms (aim 300 ms, met); 8 of 8 failures on purpose as expected; ADR-029 came out of it. |
| P6-09 | 2 | both | 1 | waiting-user | 2026-12-27 | Needs a person from outside the team and a clean computer: handover/P6-09.md. |
| P6-10 | 2 | Shahbaz | 1.5 | done | 2026-12-28 | a8ffa5d. `promtool check rules` passes (10 rules, three of the bridge since 3480a52); `alerts_test.yml` fires each alert once, and `make drill ONLY=alerts` did so on a running server; the measurement behind each limit, log rotation and retention in RUNBOOK. |
| P6-11 | 2 | both | 2 | waiting-user | 2026-12-24 | a8ffa5d. THIRD_PARTY_NOTICES.md, `make notices-check`, MODEL_CARD.md. The team has to choose the licence; the facts for it: handover/P6-11.md. |

## P7. Matrix, applicability, defence

| WP | Tier | Owner | pd | Status | Date | Evidence |
|---|---|---|---|---|---|---|
| P7-01 | 2 | Waqar | 4 | done | 2026-12-27 | prereg p7-01-matrix frozen before the new rounds; `make matrix`, reduced profile: 39 rounds x 9 methods, manifest matrix_reduced; all five expectations held; test_matrix_p7_01.py. The full profile (78 more rounds to train, about 30 h of the laptop) is handed over: handover/P7-01.md. |
| P7-02 | 3 | Waqar | 4 | todo |  | Left out for now: a second model needs its own calibration on a GPU, and the proposal names DistilBERT and TinyLlama only. TinyLlama (P1-11, P2-06) comes first. |
| P7-03 | 3 | Shahbaz | 5 | partial | 2026-12-27 | `delora_client.screen()` with the extra `firewall`, test_screen_p7_03.py (15), example examples/screen_updates (test_examples.py), IF-CLIENT-5. The Flower plug-in is left out: the proposal does not name Flower, and no requirement needs it (REQUIREMENTS, Technologies). |
| P7-04 | 2 | both | 3 | waiting-user | 2026-12-27 | docs/process/INTERVIEW_GUIDE.md: whom to ask, consent, questions, template. No interview has taken place; the findings follow when the team brings notes. |
| P7-05 | 2 | Waqar | 2 | done | 2026-12-27 | docs/security/STANDARDS_MAPPING.md: OWASP LLM03 and LLM04 (2025), NIST AI RMF 1.0, EU AI Act Article 15, each row with its evidence and what is not covered. The Official Journal's own page of the amended dates did not open; said so there. |
| P7-06 | 2 | both | 4 | waiting-user | 2026-12-27 | docs/process/CLAIMS_LEDGER.md, docs/process/VIVA_PACK.md with 25 questions and the demo of 8 minutes; technical rehearsal from a clean start without internet, which found three wrong steps and led to `delora_lab.replay` (test_replay_p7_06.py). Open: two rehearsals by the team, and the report and slides against the ledger. |
| P7-07 | 2 | both | 3 | done | 2026-12-27 | `make thesis`: docs/results/THESIS_TABLES.md, MANIFEST_INDEX.md; test_thesis_p7_07.py (11); `make docs-check` fails without a manifest. All figures drawn again byte for byte the same. |
| P7-08 | 2 | both | 2 | waiting-user | 2026-12-31 | The whole list ran on the laptop on 2026-12-28 at `ce2017b`, and again on 2026-12-31 after the 66 repairs of the [quality plan](../refinement/QUALITY_PLAN.md): [RELEASE_VERIFICATION](../RELEASE_VERIFICATION.md), with every failure and what was not checked. Open: the CI run on GitHub, the outside installer, the demo twice by the team, and the team's word for the tag. |
| P7-09 | 2 | both | 2 | waiting-user | 2026-12-27 | docs/ops/USER_GUIDE.md: roles, pages, eight tasks, each done once as written; linked from README, INSTALL and Settings. Open: a teammate goes through it alone. |

## Changelog

- 1.31.0 (2026-12-31): the quality plan is carried out; every suite ran again on 2026-12-31.
- 1.30.0 (2026-12-28): P6-08 and P6-10 done; P6-05 and P7-08 wait for the team; many open pages (ADR-029).
- 1.29.0 (2026-12-27): P7-01, P7-03 to P7-07 and P7-09; hand-over pages for P6-01, P6-09, P6-11 and P7-01; the way to
  Stage 2 rehearsed (P3-05); the seal of every round (ADR-028), asked for by the team outside the plan.
- 1.28.0 (2026-12-27): the tests of P5 have run and pass; P6-10; own wallets, validators and the second factor (ADR-025 to ADR-027), asked for by the team outside the plan.
- 1.27.0 (2026-12-24): P5-01 to P5-16: the bridge; gate P5 open until the tests have run.
- 1.26.0 (2026-12-24): P6-02 to P6-11 after refinement Phase 5.
- 1.25.0 (2026-12-23): P5-16 (Web3.py and Pinata) added.
- 1.24.0 (2026-12-22): P5-11 done.
- 1.23.0 (2026-12-22): P5-08 and P5-10 done except the slashed stake.
- 1.22.0 (2026-12-22): P5-12 done ahead of the P2 and P3 gates.
- 1.21.0 (2026-12-22): P2-08, P2-09 and P2-10 run and recorded.
- 1.20.0 (2026-12-22): P4 done except the supervisor review of P4-01.
- 1.19.0 (2026-12-22): P3-04 done; P3-05 adaptive part prepared.
- 1.18.0 (2026-12-22): P3a started early (user approval; P2 waits only on runs in progress): P3-02 and P3-06 done, P3-01 and P3-03 partial, P3-05 prepared.
- 1.17.0 (2026-12-17): P2-05 done; P2-07 section generator.
- 1.16.0 (2026-12-17): P2-07 pre-registered and handed over (H5).
- 1.15.0 (2026-12-18): P2-03 done (held-out result, ADR-021 default decision).
- 1.14.0 (2026-12-17): P2-04 done; P2-05 pre-registration frozen.
- 1.13.0 (2026-12-17): P2-11 generator sections and make targets.
- 1.12.0 (2026-12-17): P2-10 prepared.
- 1.11.0 (2026-12-17): P2-09 audit recorded; product arm implemented.
- 1.10.0 (2026-12-17): P2-08 implementation and frozen pre-registration.
- 1.9.0 (2026-12-17): P2-02 done.
- 1.8.0 (2026-12-17): P2-05 items 2 and 3 prepared.
- 1.7.0 (2026-12-17): P2-06 Part A, waiting for H2/H4.
- 1.6.0 (2026-12-17): P2-04 machinery and tests; fit pending the development rounds.
- 1.5.0 (2026-12-17): P2-03 implemented and pre-registered (held-out run pending); P2-05 stats module.
- 1.4.0 (2026-12-17): P2 started; P2-01 done.
- 1.3.0 (2026-12-17): P1-10 partial (TinyLlama latency pending H2).
- 1.2.0 (2026-12-17): P1-12 done; P1-01, P1-08, P1-11 waiting-user with hand-overs.
- 1.1.0 (2026-12-17): P0-02 done; P1 in progress.
- 1.0.1 (2026-12-17): commit hashes for P0-03 and P0-04; ledger itself in 22f3265.
- 1.0.0 (2026-12-17): created by the P0 closeout from the plan's 76 WP rows; P0-01, P0-03, P0-04 done; P0-02 waiting-user.
