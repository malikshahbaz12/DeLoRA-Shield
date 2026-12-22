---
title: Implementation Plan
status: accepted
owner: Shahbaz, Waqar
version: 3.4.0
last_updated: 2026-12-22
applies_to: v0.4.0 (branch feat/production-v1, I-25..I-34 uncommitted)
---

# Implementation Plan

Audience: the two team members, the supervisor and the defence panel.

Goal: a firewall that examines LoRA updates from a real open-source LLM, reports **whether** each client attacked and **which attack** it ran, shows this live in the console, and settles confirmed attackers by on-chain slashing, delivered as a deployable service. The plan follows the proposal's milestones M1 to M7 (ROADMAP) and the requirements FR-1..13 and NFR-1..4, and adds two requirements (section 7).

## 1. How to read this plan

**Phases** P0 to P7 are ordered by dependency. Each ends in a **gate**: a set of checks that must pass before the next phase starts. There is no calendar deadline; effort is in person-days (pd), an estimate to be confirmed by the first task of each phase.

**Tiers** classify every work package (WP) by priority:

| Tier | Meaning | Effort |
|---|---|---|
| 1 | Needed for the 40% defence: M1 (including the TinyLlama GPU run), M2, M3 core, plus real-LLM detection and attribution evidence. | about 52 pd |
| 2 | Needed for the full proposal and a deployable system: M3 completion, M4, M5, M6, M7, deployment. | about 153 pd |
| 3 | Optional extensions: a second open model, a framework plug-in. | about 9 pd |

Total about 213 pd. At roughly 1.5 pd of output per working day for the pair, Tier 1 is about 7 weeks (8 with buffer), Tier 2 about 20 weeks (23 with buffer), Tier 3 about 1 week. Recompute with your real availability. Owners are suggestions: **W** = Waqar, **S** = Shahbaz.

**Approvals (recorded 2026-12-17, given by the user for all items A-1 to A-9):** commit I-25..I-34 and push the branch; the [LOCK] changes (exact spectrum, norm and reference-alignment signal, attack attribution, causal-LM lab path, Stage 2, adaptive attacker); the P4 contract changes; an optional second open model; local Docker. Discipline that still applies: each [LOCK] change gets its ADR and a pre-registered test **before** code; if evidence contradicts an ADR, stop and report; no tag is cut without a new approval; PR creation is not covered (`gh` is not installed).

**Definition of done for every WP:** code and tests; docs and ADR updated with a version bump; CHANGELOG entry; `make lint`, `make typecheck`, `make test`, `make docs-check` clean; for API changes the OpenAPI snapshot and `schema.d.ts` regenerated and the role route table updated; for UI changes Vitest, lint, `no-literals`, single-theme and Playwright checks, with fixtures recorded from the real API; for results, the generator updated and a pre-registration on file (section 5).

## 2. Starting point (verified in the repository)

| Area | Fact |
|---|---|
| Stages | Stage 0 and Stage 1 work (decision rule v2, ADR-012). `stage2_temporal.py` is a stub: it returns Stage 1 decisions, so BLOCK is never issued. Slashing needs BLOCK, so Stage 2 precedes the chain connection. |
| Measured | Held-out recall 66.7% / 87.5% / 94.4% at 20% / 40% / 60% attackers, honest FPR 0%; the 80% criterion is not met. Noise and sign-flip: recall 0. Exact product representation 4 to 19 s against NFR-1's 2 s. 3 rounds per configuration. |
| Attacks | Backdoor (`poison_data`), noise and sign-flip (`post_process`) work. `adaptive.py` raises until M4/M7. `aggregation/planned.py` holds `krum` and `foolsgold` as stubs. Sybil botnets are the attacker ratio up to 0.6. |
| Attribution | Not built. Verdicts carry scores and reasons only. |
| Real LLM | `tinyllama` is registered (`causal-lm`, 22 layers, q_proj 2048x2048, v_proj 2048x256: a rank-8 adapter has 1,126,400 parameters). `training/causal_lm.py` trains one adapter on an Alpaca prompt. `llama-tiny` (random weights) exists for tests. The Colab notebook has not been run on a T4 (I-05, M1). `global_model.py` raises `NotImplementedError` for anything but DistilBERT sequence classification. `policies/tinyllama.yaml` is uncalibrated. |
| Contracts | Four contracts, 3 tests. Defects: commitment lacks `chainId` (FR-9, A7); a report with no malicious nodes reverts; the reporter supplies the paid honest list; one owner key arbitrates appeals; payout loops are unbounded and run once per attacker; a fuzz failure for a deleted test is cached. |
| Chain in API | `chain.py` reads settings only; no web3 dependency, no RPC. The Chain page shows status and setup text. No `client_id` to address mapping. |
| Console | Overview, Spectral, Clients, Studio, Benchmarks, Audit, Policy, Chain, Settings, admin and System pages. WebSocket events with replay. No per-round attack view. |
| Deployment | No Dockerfile, compose file, INSTALL.md or release workflow. CI jobs: python, postgres, dashboard, security. |
| Repository | 26 staged deletions (old screenshot baselines), 164 modified, 145 untracked. Untracked non-source item to keep out of commits: `DeLoRA_Shield_Complete_Chat.pdf`. (`.zap/rules.tsv` is real CI configuration and is committed.) |

## 3. Design specifications

### 3.1 Real LLM: TinyLlama-1.1B, federated, attacked

- **Task.** AG News as instruction prompts ending in a label word. This keeps the Dirichlet partition by label (FR-3), coordinator per-class references (ADR-012) and the metric definitions of the DistilBERT path (`triggered_eval_split`).
- **Evaluation.** Rank classification: compare the next-token logits of the four label words (check that first tokens are distinct, otherwise compare sequence log-probabilities). It is deterministic and cheap on a single consumer GPU. Metrics: clean accuracy, attack success with the trigger, target-class rate without it (false trigger rate, as in BackdoorLLM), held-out loss. Free-form generation is used only by the behaviour probe.
- **Attacks.** Backdoor: trigger inserted into the prompt text and label flipped to the target, so the existing `poison_data` is reused if the prompt builder runs after it (verify in P1-06). Noise and sign-flip: unchanged `post_process`.
- **Compute.** Training and scoring on a GPU machine: the lab PC (executed by the user), or a free Colab or Kaggle T4 as a fallback (4-bit QLoRA). The run folder (manifest, hashes, adapters, verdict tables) is imported into the console as a **replay of a completed run**, labelled as such. The laptop has no CUDA and runs the console, DistilBERT live runs and `llama-tiny` tests. Cohort size, steps and rounds are fixed from the measured dry run (P1-01), never assumed.
- **Probe.** A worker job `probe` answers a fixed set of triggered and clean prompts with the global adapter, so the panel sees a backdoored model misbehave and the firewall-protected one not. Its latency is measured; it is small.

### 3.2 Attack attribution (ADR-017)

A hypothesis about the attack, additive in the verdict record's `extra["attribution"]`. It never changes a verdict, threshold or slash.

```
{ "schema": 1,
  "payload": "backdoor_like" | "noise_like" | "sign_flip_like" | "unknown",
  "coordination": { "kind": "ring" | "lone", "ring_id": str|null, "ring_size": int },
  "first_flagged_round": str,
  "layers": [ { "layer": str, "share": float } ],   // top layers by contribution
  "confidence": float,                              // margin to the next class
  "features": { "norm_z", "cos_reference", "cos_trimmed_mean", "eff_rank_ratio",
                "class_energy", "projected_peer" } }
```

| Feature (from updates and coordinator references only, ADR-006) | Signal |
|---|---|
| Norm ratio to the cohort median (robust z) | noise inflates it |
| Cosine to the coordinator reference direction and to the cohort trimmed-mean update | sign-flip drives it negative at normal norm |
| Effective rank of the client's own factors, per layer | noise is flat and high rank; fine-tuning and backdoors are low rank |
| Projected peer score and class energy to one class reference | collinear residual aligned with a class suggests a backdoor target |
| Pairwise cosine cluster membership | a ring of near-identical updates is a Sybil botnet (coordination, not payload) |

Rules are written as hypotheses first. Thresholds are fitted on development seeds only and scored on held-out seeds. Output: confusion matrix over honest, backdoor, noise, sign-flip and unknown, with per-class precision and recall and intervals. `unknown` is allowed. Limits: it is inference, not proof; small noise is indistinguishable from honest variation; skewed honest clients versus backdoors is the known hard case; an adaptive attacker can mimic an honest profile.

### 3.3 Firewall to chain

Engine and API stay keyless and RPC-free. `delora-bridge` (Web3.py, FR-11) owns the keys, shares the database with API and worker, and the API relays its rows as it does for the worker (ADR-013).

| # | Step | Signer | Detail |
|---|---|---|---|
| 0 | Enrol | bridge | Map (run, `client_id`) to an address; mint test DLORA, approve, `depositStake`. Anvil dev keys locally; generated keystore (0600, outside the repo) on Sepolia. |
| 1 | `startNewRound` | owner | `modelVersion` = run id plus policy-hash prefix. |
| 2 | `submitCommitment` | client wallet | Commitment from the contract view over the artifact hash Stage 0 S0-10 already checks. |
| 3 | `revealUpdate` | client wallet | Payload hash, salt, content-hash URI: `ipfs://<CID>` from Pinata when it is set up (P5-16), else a local one. |
| 4 | Firewall | off-chain | Stages 0 to 2. BLOCK = spike AND persistence over k rounds. |
| 5 | Report | reporter | BLOCK clients only: `proposeAnomalyReport(round, metricsHash, blocked, aggregatedCID)`. `metricsHash` = keccak256 of the canonical verdict table with attribution, policy hash and firewall version, stored in the audit log (NFR-4). No BLOCK: owner `finalizeRound`. QUARANTINE and REJECT are never slashed. |
| 6 | Dispute | flagged client, arbiter | `appealAnomalyReport`; `resolveAppeal` by CLI with the arbiter key, never from the web console. |
| 7 | Execute | anyone | `finalizeAndExecuteSlash`: 100% of stake, 50% burned, 50% to honest participants (FR-10). |
| 8 | No-shows | anyone | `markUnrevealedTimeout` (cooldown, not a slash). |

Bridge rules: one row per (run, round, step, client) with a unique key; read chain state before sending; `eth_call` before every send; nonce management; configured confirmations before a step counts; retry with backoff; resume after a crash; keys never logged (reuse I-34 redaction).

Data model (migration 0004): `chain_wallets(run_id, client_id, address)`; `chain_rounds(run_id, round_id, chain_round_id, phase, report_hash, status, updated_at)`; `chain_steps(run_id, round_id, step, client_id, tx_hash, status, attempts, error)` with the unique key; `chain_events(chain_id, block_number, log_index, tx_hash, name, args_json)` unique on (chain_id, tx_hash, log_index), written only after confirmations.

API (read only, role Viewer): `GET /chain/rounds`, `/chain/rounds/{run_id}/{round_id}`, `/chain/slashes`, `GET /runs/{run_id}/attacks`. Events: `chain.round.updated`, `chain.slash.executed`, and the reserved `chain.status.changed`. Documented as IF-API-20 and IF-API-21.

Honest limits: the lab bridge holds every wallet and sees all artifacts, so the lab does not demonstrate commit-reveal's anti-copying property (contract tests do). The reporter is a trusted key, mitigated by the persistence rule, the dispute window and a separate arbiter. The verdict is a statistical judgement the chain records and enforces but does not verify. A false BLOCK is a false slash, so its measured rate is the economic risk.

### 3.4 Contract changes (ADR-020)

1. Commitment `keccak256(abi.encode(roundId, sender, block.chainid, payloadHash, salt))` (FR-9, A7). `modelVersion` stays in round info.
2. Participant cap per round (deploy-time constant) so loops are bounded.
3. `proposeAnomalyReport(roundId, metricsHash, maliciousNodes, cid)`: the reporter's `honestNodes` is removed. The honest set is computed at execution as revealed minus flagged. Reject duplicates and non-revealed nodes.
4. Execution sums the confiscated stake of all attackers first, then credits the honest set in a single pass. Today the loop runs once per attacker, so cost is attackers x honest; the gas test at the participant cap must pass.
5. Redistribution credits internal vault balances (no external transfers), so it is already pull-style; keep it.
6. `arbiter` separate from `owner`. `resolveAppeal` is `onlyArbiter`. If the arbiter does not resolve within a deadline, the report is cancelled (safety over liveness, to avoid a false slash); the decision and its rationale go in the ADR.
7. A report with no malicious nodes is not accepted; clean rounds are finalised by the owner. Keep and test both paths.
8. Parameter setters (dispute window, reporter, arbiter) are owned by an OpenZeppelin `TimelockController` on non-local deployments; locally the owner is an EOA.
9. Deploy scripts write `deployments/<chainId>.json`, consumed by the API settings and the bridge.

### 3.5 Visualisation

Attack Monitor (`/attacks`, operator view): client-by-round matrix (verdict cell, designated-attacker marker where the role may see it), per-round recall, false-positive rate, attack success and clean accuracy, attack type and parameters, **suspected versus actual attack** (ground truth on the report side only), time to first detection, slashed stake, live over the WebSocket. Spectral page: 3D PCA by verdict, scree, verdict log (FR-12). Chain page: phase timeline, commitments and reveals, report and dispute countdown, slashing events, stake before and after, explorer links. Rules unchanged: additive, single light theme, no hardcoded numbers in `src/` (ADR-008).

## 4. Phases and work packages

Columns: ID, tier, owner, effort in pd, depends on, work (files), done when.

### P0. Baseline and governance (3.5 pd) 

| ID | T | Own | pd | Dep | Work | Done when |
|---|---|---|---|---|---|---|
| P0-01 | 1 | S | 0.5 | - | Review `git status`; keep `DeLoRA_Shield_Complete_Chat.pdf` out of commits (commit `.zap/rules.tsv`, which CI uses); confirm the 26 deleted screenshots are replaced by the new `e2e/__screenshots__/`; run `make lint typecheck test docs-check`; commit in logical groups with the required trailer; push `feat/production-v1`. | Clean `git status`; CI runs on the pushed branch. |
| P0-02 | 1 | S | 0.5 | - | Install Docker Engine on the dev machine (needs sudo, done by you); smoke-test `docker run hello-world`. | `docker compose version` works. |
| P0-03 | 1 | S | 1.5 | - | Amend `REQUIREMENTS.md` (FR-14 attack attribution, FR-15 deployable service) and ROADMAP; write ADR-017..020 as `proposed`; update `docs/README.md`. | `make docs-check` clean; ADRs linked. |
| P0-04 | 1 | W | 1 | - | Add `docs/results/prereg/` with a template and make the generator refuse a headline table without a pre-registration id (extends ADR-008). | Generator test fails without an id. |

Gate: branch pushed, CI green, ADRs proposed, protocol enforced.

### P1. Real LLM foundation, completes M1 (27.5 pd)

| ID | T | Own | pd | Dep | Work | Done when |
|---|---|---|---|---|---|---|
| P1-01 | 1 | W | 2 | P0 | Run the TinyLlama QLoRA measurement on the lab PC with the P1-12 scripts (`notebooks/colab_qlora_tinyllama.ipynb` on a T4 is the fallback). Record seconds per step, peak memory, adapter size; Stage 0 passes the adapter with `policies/tinyllama.yaml`. Manifest via `delora_common.manifest`. | Manifest and a note in `docs/process/COLAB.md`; step time fixes later cohort sizes. |
| P1-02 | 1 | W | 2 | P1-01 | AG News prompt builder and label words in `delora_common/textdata.py`; check distinct first tokens. | Unit tests with `llama-tiny`. |
| P1-03 | 1 | W | 4 | P1-02 | Causal-LM path in `simulation/round.py` and `training/`: global adapter init without a frozen head (ADR-018), per-client `train_causal_lora` on the prompt task, deltas, aggregation reuse. Keep DistilBERT behaviour unchanged. | `simulate_round` runs on `llama-tiny` end to end on CPU in tests. |
| P1-04 | 1 | W | 2 | P1-03 | Generalise `training/reference.py` `ensure_class_references` to the causal-LM (one reference adapter per label word). | Reference test on `llama-tiny`. |
| P1-05 | 1 | W | 2.5 | P1-02 | Rank-classification evaluation in `delora_common/evaluation_ml.py` and `evaluation/global_eval.py`: clean accuracy, attack success, false trigger rate, held-out loss. | Test on `llama-tiny` with a planted trigger. |
| P1-06 | 1 | S | 1 | P1-03 | Verify the existing backdoor, noise and sign-flip hooks on the causal-LM; adapt only the prompt step if needed. | `test_attacks.py` extended; attack success measurable on `llama-tiny`. |
| P1-07 | 1 | W | 1.5 | P1-03 | `python -m delora_lab` entry for a GPU run (config, output folder, per-round checkpoint); `device: cuda` path; Lab/Studio reject `tinyllama` on CPU with a clear Problem response. | CLI run on `llama-tiny`; API test for the rejection. |
| P1-08 | 1 | W | 1.5 | P1-12 | `notebooks/colab_federated_tinyllama.ipynb` as a fallback to the lab-PC scripts: install, run, per-round copy to Drive, zip the run folder. | Executed once on a GPU machine (the lab PC, or a T4 if used). |
| P1-09 | 1 | S | 3 | P1-07 | `delora-admin import-run bundle.zip`: safe unzip (reject path traversal, absolute paths, symlinks, oversize), manifest and hash validation, safetensors only (ADR-004), run marked `source=imported`; console shows a "Replay" tag. | Security tests (zip-slip); imported run readable in the console. |
| P1-10 | 2 | S | 3 | P1-05 | Worker job `probe` (`delora_worker/`): fixed triggered and clean prompts against a global adapter; results stored; console panel. | Probe on `llama-tiny` in tests; latency recorded for TinyLlama. |
| P1-11 | 1 | W | 4 | P1-08, P0-04 | Pre-registered TinyLlama runs: clean rounds and one attack set (backdoor at 40%); sizes from P1-01. Results through the generator. | `docs/results` entry with hardware, duration, failures. |
| P1-12 | 1 | W | 1 | P1-07 | Lab-PC scripts `scripts/lab_pc/{check_env,setup,run_experiment,pack_bundle}.sh`: check `nvidia-smi` and the driver; `uv sync --frozen --extra gpu`, then replace the CPU torch (the workspace pins the PyTorch CPU index) with the CUDA build that matches the driver; run a config with per-round checkpoint; zip the run folder with a sha256 manifest. A `--cpu-smoke` mode runs the same flow on `llama-tiny` without a GPU. | Smoke mode passes on this machine; the lab-PC checklist is in `docs/process/COLAB.md`. |

Gate: a federated TinyLlama run with attackers is imported and replayed in the console; unit tests green; results generated.

### P2. M3 completion: detection and attribution (37.5 pd)

| ID | T | Own | pd | Dep | Work | Done when |
|---|---|---|---|---|---|---|
| P2-01 | 1 | S | 1.5 | P0-03 | Exact spectrum via the r x r core: thin QR `B = Q_B R_B`, `A^T = Q_A R_A`, singular values of `R_B R_A^T` (new path beside the dense one in `stage1_spectral.py`). Pre-registered E-4 re-run. | Tests match dense SVD across ranks and shapes; NFR-1 reported as met or unmet. |
| P2-02 | 2 | S | 3 | P2-01 | Random-projection sketch for TinyLlama-size adapters (roadmap), with a recorded distortion bound test. | Sketch vs exact comparison on TinyLlama-size synthetic adapters. |
| P2-03 | 1 | S | 4 | P0-03 | Norm-bound rule (Stage 0 or Stage 1 policy field) and reference-alignment outlier score for noise and sign-flip; policy version bump; ADR. | Pre-registered recall and FPR for noise and sign-flip, honest FPR unchanged or reported. |
| P2-04 | 1 | S | 7 | P2-03 | Attribution (section 3.2) in `delora_engine/firewall/` (new `attribution.py`), written to `extra["attribution"]`; schema docs in `INTERFACES.md`; ADR-017 accepted. | Unit tests per feature and rule; verdicts byte-identical with attribution on or off. |
| P2-05 | 1 | W | 3 | P2-04 | `delora_engine/evaluation/attribution.py`: confusion matrix, per-class precision and recall, Wilson and bootstrap intervals; ground truth read only here (ADR-006). | Report on development seeds; held-out report after freezing rules. |
| P2-06 | 1 | W | 3 | P1-11 | Null calibration of `policies/tinyllama.yaml` on honest TinyLlama rounds (as E-1); held-out attack runs at reduced size. | Calibrated policy and manifest; E-2 style table for TinyLlama. |
| P2-07 | 1 | W | 3 | P0-04 | v3 protocol on DistilBERT: at least 5 seeds, more than 3 rounds (set after timing), per-round curves, intervals. | RESULTS shows mean and interval for every headline number. |
| P2-08 | 2 | W | 5 | P2-07 | Implement `krum` (Multi-Krum), `foolsgold`, and FLTrust in `aggregation/` as ADR-015 arms; known-answer tests; reference papers cited in docstrings. | Comparison table at 20/40/60% on identical partitions and seeds. |
| P2-09 | 2 | W | 4 | P2-08 | Aggregator audit: factors versus products (FedEx-LoRA cross-term) measured; add a product-space aggregation arm. | Finding recorded in ADR-015; arm compared with and without the firewall. |
| P2-10 | 2 | S | 2 | P2-03 | Ablation of each score (peer, projected peer, spectral, norm, alignment). | Ablation table in RESULTS. |
| P2-11 | 1 | W | 2 | P2-05 | Generator sections and `make attribution`, `make llm-run` targets; `docs/results` regenerated. | `make report` reproduces the numbers. |

**Gate (40% checkpoint):** a real LLM federated run through the firewall; every FR-4 attack measured; attribution confusion matrix with intervals; criteria not met are reported as not met; nothing retuned on held-out data.

### P3. M4: Stage 2, merge, adaptive attacker (22 pd)

| ID | T | Own | pd | Dep | Work | Done when |
|---|---|---|---|---|---|---|
| P3-01 | 2 | S | 6 | P2 | Stage 2 (FR-7) in `stage2_temporal.py`: directional momentum `H_i(t) = beta H_i(t-1) + (1-beta) x_i(t)` keyed by `client_id`, BLOCK only when spike AND persistence for k rounds; `IMPLEMENTED = True`; history persisted with the run. ADR-019 accepted. | Unit tests; BLOCK appears in pre-registered runs. |
| P3-02 | 2 | S | 2 | P3-01 | Probation for new identities (first k rounds QUARANTINE-weighted). | Test that a fresh `client_id` cannot shed history. |
| P3-03 | 2 | W | 3 | P3-01 | Firewall-in-the-loop trimmed-mean merge of ALLOW updates (FR-8) in the round simulator and lab. | Merge run compared with the baseline arm. |
| P3-04 | 2 | S | 5 | P2-04 | Adaptive attacker in `attacks/adaptive.py`: attacker budget, orthogonal noise to break collinearity, norm matching, spreading over rounds, sleeper identities; follow the poisoning-evaluation pitfalls checklist. | Attack success versus budget curve; capability catalogue updated. |
| P3-05 | 2 | W | 4 | P3-01 | Pre-registered Stage 2 evaluation: time to first BLOCK, false-BLOCK rate with interval, recall at 20/40/60%. | RESULTS section; unmet criteria shown. |
| P3-06 | 2 | S | 2 | P3-01 | Attribution uses persistence (`first_flagged_round`, ring over rounds); console hooks for Stage 2 reasons. | Attribution tests extended. |

Gate: BLOCK issued in pre-registered runs with a measured honest false-BLOCK rate; adaptive attack results reported.

### P4. M5: contracts (18 pd)

| ID | T | Own | pd | Dep | Work | Done when |
|---|---|---|---|---|---|---|
| P4-01 | 2 | W | 2 | P0-03 | `docs/architecture/CONTRACTS.md`: trust model, state machine, invariants, what is provable on-chain and what is a judgement; ADR-020 accepted. | Reviewed by the supervisor. |
| P4-02 | 2 | W | 1 | P4-01 | Commitment with `chainId` (section 3.4 item 1); update `computeExpectedCommitment` and tests. | Cross-chain replay test fails as designed. |
| P4-03 | 2 | W | 3 | P4-01 | Participant cap; report without `honestNodes`; honest set on-chain; pooled single-pass redistribution; clean-round path. | Gas test at the cap; conservation holds. |
| P4-04 | 2 | W | 3 | P4-01 | `arbiter` role, appeal deadline with cancel default, `TimelockController` ownership for non-local deployments. | Tests for each role and the deadline path. |
| P4-05 | 2 | W | 4 | P4-03 | Foundry unit tests for every revert path; conservation fuzz test (explain the stale cached failure); invariant tests (burned + redistributed + dust = confiscated; total staked never exceeds vault balance); reentrancy case. | `forge test` green with fuzz runs recorded. |
| P4-06 | 2 | W | 2 | P4-05 | `forge coverage`, `forge test --gas-report`, Slither triaged; fix or document each finding. | Report in CONTRACTS.md. |
| P4-07 | 2 | W | 1.5 | P4-04 | Deploy scripts write `deployments/<chainId>.json`; `DELORA_API_CHAIN_CONTRACTS` reads it; close A5, A7, A11 in `AUDIT_FINDINGS.md`; CI `contracts` job. | Anvil deploy script run from a clean checkout. |
| P4-08 | 2 | W | 1.5 | P4-04 | Add the chain and bridge threats to `THREAT_MODEL.md` (reporter or arbiter key compromise, false-BLOCK slash, appeal griefing, commit front-running, reorg, cross-chain replay, key loss), each mapped to a control and a test; evaluate an emergency pause (OpenZeppelin `Pausable`) on report execution and record the decision in ADR-020. | Every threat row has a control and a test; ADR-020 records the pause decision. |

Gate: `forge test`, fuzz, invariants green in CI; no unexplained Slither finding.

### P5. M6: bridge and live console (49 pd)

| ID | T | Own | pd | Dep | Work | Done when |
|---|---|---|---|---|---|---|
| P5-01 | 2 | W | 1 | P4 | New uv workspace package `delora-bridge` (`python -m delora_bridge`, `make bridge`); settings; web3 dependency pinned. | Imports and `--help` work; lock updated. |
| P5-02 | 2 | W | 2 | P5-01 | Migration 0004 and models (section 3.3); Postgres and SQLite. | Migration up and down tests. |
| P5-03 | 2 | W | 2 | P5-02 | Wallets and enrolment (`enrol` CLI); key handling from a keystore path or environment variable. | Secrets never in logs (test). |
| P5-04 | 2 | W | 6 | P5-03, P3 | Round state machine and idempotent steps (section 3.3); simulate before send; nonces; confirmations; backoff; crash resume. | Duplicate and kill-restart tests on Anvil. |
| P5-05 | 2 | W | 3 | P5-04 | Event indexer: confirmed events only, unique key, reorg-safe by depth. | Replay of the same blocks adds no duplicates. |
| P5-06 | 2 | W | 1.5 | P5-04 | CLI: `status`, `dry-run`, `resolve-appeal --round N --uphold|--reject` (arbiter key). | CLI tests. |
| P5-07 | 2 | S | 4 | P5-02 | API read model and events (IF-API-20); role table entries; broadcaster relay; OpenAPI and `schema.d.ts`. | Route-classification test green; fixtures recorded. |
| P5-08 | 2 | S | 3 | P2-04 | `GET /runs/{run_id}/attacks` (IF-API-21): joins verdicts with designated roles (ADR-006), attribution, per-round metrics, slashed stake. | Contract test against a recorded run. |
| P5-09 | 2 | S | 4 | P5-07 | Chain page (section 3.5). | Vitest and Playwright; live Anvil round updates without refresh. |
| P5-10 | 2 | S | 6 | P5-08 | Attack Monitor page and route `/attacks`, components in `src/components/attacks/`; Studio session page uses designated roles where allowed. | Matrix fills per round in a Studio scenario; numbers match the report. |
| P5-11 | 2 | S | 4 | P3 | 3D PCA by verdict, scree and verdict log on the Spectral page (FR-12). | Visual and axe tests. |
| P5-12 | 2 | S | 2 | P2-04 | Attribution columns in Clients and Spectral pages. | Tests updated. |
| P5-13 | 2 | W | 4 | P5-04 | Integration test on Anvil in CI (10 clients, 4 attackers, train to slash). | Green in CI. |
| P5-14 | 2 | S | 3 | P5-09 | Playwright flows, fixtures, `TELEMETRY_EVENTS.md`, `API.md`, `UI_GUIDE.md` updates. | `make docs-check` and `dashboard-e2e` clean. |
| P5-15 | 2 | W | 1.5 | P5-06 | `docs/ops/BRIDGE_RUNBOOK.md`: key rotation, stuck or failed steps, replacing a transaction, chain outage, switching networks, the arbiter procedure; each procedure tried once on Anvil. | Every procedure was run on Anvil and the result is recorded. |
| P5-16 | 2 | W | 2 | P5-04 | Pinata IPFS (named in the proposal, missing from earlier versions of this plan). An artifact store with two backends: local files (default, no network) and Pinata, which uploads the revealed `.safetensors` file and the merged adapter and returns `ipfs://<CID>` for `revealUpdate` and `beginVerification`. A file read back must match its committed hash. The key comes from the environment; free plan only (NFR-3); adapters only, never training data (NFR-2). | Round trip and refused hash mismatch tested against a recorded answer; one real upload recorded with the team's own free Pinata account. |

Gate: on Anvil a 10-client round with 4 attackers runs from training to slash; a second bridge run sends no duplicate transactions; killing the bridge mid-round and restarting completes it; the console updates without refresh.

### P6. Sepolia and deployable (26.5 pd)

| ID | T | Own | pd | Dep | Work | Done when |
|---|---|---|---|---|---|---|
| P6-01 | 2 | W | 3 | P5 | Arbitrum Sepolia (chain id 421614): check status and faucet limits; fund one account and distribute; deploy, verify source on the explorer, run one small-cohort round (for example 6 clients, 2 attackers). Testnet, valueless token. | Verified contracts and recorded transaction links. |
| P6-02 | 2 | S | 3 | P0-02 | `deploy/docker/api.Dockerfile` (api, worker, bridge commands) and `web.Dockerfile` (static console on nginx, `VITE_API_URL=/`); non-root, healthchecks, `.dockerignore`; image sizes recorded. | CI builds both. |
| P6-03 | 2 | S | 3 | P6-02 | `deploy/compose.yml` profiles: default (postgres, api, worker, proxy), `chain` (anvil, deploy job, bridge), `observability`. API entrypoint runs `db upgrade`. nginx: `Host`, forwarded IP, console CSP, HSTS; `DELORA_COOKIE_SECURE=true`; `FORWARDED_ALLOW_IPS`. `make up`, `down`, `logs`. | `make up` healthy locally. |
| P6-04 | 2 | S | 4 | P6-03 | CI jobs: compose smoke (probes, first admin on stdin, Playwright `auth.spec`, an Anvil round), ZAP baseline, pip-audit, npm audit, Trivy, gitleaks. | All green; accepted findings documented. |
| P6-05 | 2 | S | 1.5 | P6-02 | Release workflow publishing images with SBOM on dispatch or tag. No tag without approval. | Dry run on a test branch. |
| P6-06 | 2 | S | 3 | P6-03 | `INSTALL.md`, upgrade and rollback notes; timed backup and restore drill. | Drills logged in `docs/ops/`. |
| P6-07 | 2 | S | 1.5 | P6-03 | Verify I-34 on PostgreSQL, the Grafana JSON and the Prometheus config in the compose profile. | Results recorded. |
| P6-08 | 2 | S | 3 | P6-04 | k6 load and chaos checks (I-37). | `docs/ops/PERFORMANCE.md`. |
| P6-09 | 2 | both | 1 | P6-06 | An outside person installs from INSTALL.md on a clean VM without help. | Their notes; fixes applied. |
| P6-10 | 2 | S | 1.5 | P6-07 | Alerting: `deploy/observability/alerts.yml` (service down, no worker online, queue backlog, disk threshold, failed bridge steps, high error rate) validated with `promtool check rules`; log rotation and retention documented. | `promtool` passes and each alert fires once in a test. |
| P6-11 | 2 | both | 2 | P6-04 | Licences and notices: you choose the project licence (the agent lists options and adds the `LICENSE` file you pick); `THIRD_PARTY_NOTICES.md` generated from the lock files (Python, npm, Foundry libraries); a dataset and model licence table (AG News, TinyLlama, any second model) with `docs/ai/MODEL_CARD.md`; a CI job that fails on a disallowed licence class. | `LICENSE` present; notices regenerate from a script; CI licence check green. |

Gate: `make up` green in CI; outside install succeeds. Supported deployment is one Linux host with Docker, not high availability, not Kubernetes, not mainnet, not audited.

### P7. M7: matrix, applicability, defence (29 pd)

| ID | T | Own | pd | Dep | Work | Done when |
|---|---|---|---|---|---|---|
| P7-01 | 2 | W | 4 | P3, P4 | One command for the attack x ratio x alpha x aggregator matrix (FR-13), including attribution accuracy. | Reproduces RESULTS. |
| P7-02 | 3 | W | 4 | P2-06 | Optional second open model of the same family: verify `q_proj`/`v_proj`, dimensions and licence first; registry entry; reduced run. | Results or a documented rejection. |
| P7-03 | 3 | S | 5 | P2-04 | Flower strategy plug-in and `screen(updates, policy)` in `delora-client`; check the current Flower API first. | `examples/` run with 10 clients and 2 attackers, firewall on and off. |
| P7-04 | 2 | both | 3 | - | Practitioner interviews (3 to 5, names removed): federated NLP lab, data team, MLOps. Start early. | One-page requirements delta, two usable quotes. |
| P7-05 | 2 | W | 2 | P4 | Standards mapping: OWASP LLM03 and LLM04, NIST AI RMF functions, EU AI Act Article 15 themes. Rows say "supports", never "satisfies". | `docs/security/STANDARDS_MAPPING.md`. |
| P7-06 | 2 | both | 4 | all | Claims ledger (claim, evidence, status: measured, designed, planned); viva pack; demo rehearsed twice from a clean `make up` with recorded fallbacks. | Both members answer without notes. |
| P7-07 | 2 | both | 3 | all | Thesis figures and tables generated from the manifests. | Every figure has a manifest. |
| P7-08 | 2 | both | 2 | all | Freeze: full verification list (lint, typecheck, pytest, vitest, Playwright, forge, CI on the release branch, install, demo). | Failures reported, not hidden. |
| P7-09 | 2 | both | 2 | P6 | `docs/ops/USER_GUIDE.md`: workflows per role, a screen-by-screen guide, a glossary of verdicts and attacks, an FAQ; linked from README and the Settings page help. | A teammate completes every workflow from the guide without help. |

## 5. Evaluation protocol

Applies to every headline number. Extends ADR-008.

1. **Pre-registration** in `docs/results/prereg/<id>.md` before the run: hypothesis, configurations, seeds, metrics, pass and fail criteria (existing ones: recall of at least 80% at every ratio; NFR-1 2 s; new ones are written, not borrowed), analysis plan. The generator refuses a headline table without an id.
2. **Seeds:** development seeds for any fitting (attribution rules, thresholds); disjoint held-out seeds for scoring, fixed in the pre-registration. At least 3 seeds for TinyLlama, at least 5 for DistilBERT.
3. **Statistics:** Wilson intervals for rates, bootstrap intervals for AUROC and means, `n` always shown.
4. **Hardware, library versions, seeds and durations** recorded in the manifest.
5. **Failures are published:** criteria not met, runs that did not finish, and sessions that dropped.
6. **No retuning on held-out data.** A new criterion gets a new pre-registration.
7. **Baselines** run on identical partitions and seeds, with known-answer tests.

## 6. Quality gates in CI

ruff, mypy strict, pytest (SQLite and PostgreSQL), vitest, Playwright, `forge test`, Slither, `docs-check`, dependency, image and secret scans, ZAP baseline, compose smoke. A phase gate also needs the checks listed in its section.

## 7. Requirement traceability

| Req | WP | Proof |
|---|---|---|
| FR-1 LoRA r=8 on DistilBERT or TinyLlama | P1-01, P1-03 | lab-PC adapter; federated TinyLlama run |
| FR-2 q/v layers only | P1-03 | registry test; Stage 0 |
| FR-3 Dirichlet Non-IID | P1-02, P7-01 | same seed same split; heatmaps |
| FR-4 backdoor, noise, sign-flip, Sybil up to 60% | P1-06, P2-03, P7-01 | attack matrix with intervals |
| FR-5 Gram, decomposition, per-client scores | existing; P2-01 | E-4 re-run |
| FR-6 measured thresholds | P2-06 | null calibration per model |
| FR-7 temporal memory | P3-01 | pre-registered Stage 2 runs |
| FR-8 trimmed-mean merge | P3-03 | merge run |
| FR-9 stake and commit-reveal | P4-02, P5-04, P5-16 | Foundry tests; Anvil round; update files on IPFS |
| FR-10 slash 100%, 50/50, challenge window, fuzz | P4-03..P4-05 | conservation fuzz and invariants |
| FR-11 Web3.py daemon, idempotent | P5-04, P5-13 | duplicate and crash tests |
| FR-12 real-time dashboard | P5-09..P5-11 | Attack Monitor, Chain page, 3D PCA |
| FR-13 benchmarks | P2-07, P7-01 | one-command matrix |
| FR-14 (new) attack attribution | P2-04, P2-05 | confusion matrix |
| FR-15 (new) deployable service | P6, P7-09 | CI proof; outside install; alerts; licences; user guide |
| NFR-1 under 2 s for 20 clients | P2-01 | measured or reported unmet |
| NFR-2 raw data stays on client | all | existing AST test kept |
| NFR-3 $0 budget | all | CPU default; university lab PC (free T4 fallback); Anvil and Sepolia |
| NFR-4 hashes only on-chain | P4-03, P5-04 | `metricsHash` only |

## 8. The 40% defence package (Tier 1)

Minimum if the defence arrives early: P1-01 (lab-PC adapter), the existing M2 and M3-core results, the contract defect list and this plan. With all Tier 1 complete the panel sees a real LLM federated run replayed in the console, every FR-4 attack through the firewall, detection and attribution with confusion matrices and intervals, and an honest list of unmet criteria.

Say: measured recall, false-positive rate, attack success and attribution accuracy per attack and ratio, with intervals; Stage 2, contracts and the bridge are the planned M4 to M6 work, with the defects already found.
Do not say: it stops all poisoning; it beats FedGraph, FLAME or FLTrust unless P2-08 measured it; the contracts are audited; the TinyLlama run is real-time (it is a replay); mainnet-ready; EU AI Act compliant.

Demo (about 8 minutes): System page healthy; Studio Sybil backdoor at 40% with the firewall off then on; Attack Monitor fills per round with suspected attack types; TinyLlama replay; results table including any unmet criterion; contracts and the Anvil prototype labelled as such; claims ledger.

## 9. Risks

| Risk | Mitigation |
|---|---|
| TinyLlama step time, lab-PC availability or fallback T4 session limits constrain the cohort | P1-01 dry run first; checkpoint per round; reduce cohort and rounds, not rigour; report what completed. |
| Attribution is weak for small noise or skew versus backdoor | `unknown` allowed; per-class reporting; no forced labels. |
| Persistence rule delays or misses attackers | Measure time to first BLOCK; QUARANTINE already excludes updates from aggregation. |
| Bridge faults (nonces, reorgs, restarts) | Idempotency key, read before write, simulate first, crash-resume tests, Anvil before Sepolia. |
| False BLOCK slashes an honest client | Persistence, dispute window, separate arbiter, appeal deadline defaulting to cancel, interval on the false-BLOCK rate. |
| Causal-LM path takes longer than estimated | It gates P2-06 only; DistilBERT results still satisfy FR-1. |
| Pooled redistribution gas at the participant cap | Gas test in P4-03; lower the cap if needed and document it. |
| Docker verified late | P0-02; small Dockerfile changes. |
| Citations from search snippets | Read each paper before quoting. |
| Scope growth | Everything traces to FR or NFR IDs; anything else is Tier 3 or out. |

## 10. Prompt packaging

The prompts are in `docs/process/PROMPT_PACK.md`: a common header and one prompt per phase (P0 to P7). Each prompt executes the whole phase in order, covers every tier of that phase, keeps a progress ledger so it can resume, and hands over steps that need the lab-PC GPU, sudo, interviews or an outside tester as user steps while it finishes everything else. Order: P0, P1, P2, P3, P4, P5, P6, P7, with Tier 1 prompts first inside each phase.

## 11. Not verified

- I read the repository, ran `forge test` (3 pass), and ran no Docker step, experiment or new design.
- Effort figures are estimates. TinyLlama step time, CPU probe latency, label-word token distinctness and attribution accuracy are unmeasured.
- The QR identity holds on paper (orthonormal columns in Q_B and Q_A) and is untested here.
- External facts come from search results. Not confirmed: FLTracer's exact method, current Arbitrum Sepolia faucet limits and status, the current Flower API.

## Sources

- BackdoorLLM benchmark (attack success with and without trigger): https://arxiv.org/abs/2408.12798
- Token-level LoRA adapter backdoors: https://arxiv.org/abs/2605.30189
- Trojan LoRA adapters: https://arxiv.org/abs/2312.00374
- Attack provenance in FL (FLTracer, verify): https://arxiv.org/abs/2310.13424
- FedEx-LoRA aggregation: https://arxiv.org/abs/2410.09432
- Poisoning evaluation pitfalls: https://arxiv.org/abs/2108.10241
- FedGraph (ICLR 2026): https://iclr.cc/virtual/2026/10019300
- Arbitrum status: https://status.arbitrum.io

## Changelog

- 3.4.0 (2026-12-22): P5-16 added. The proposal names Pinata IPFS and no work package covered it (total about 213 pd).
- 3.3.1 (2026-12-17): remaining T4 wording aligned with the lab-PC decision (P1-01 row, traceability, risks); the T4 notebook stays as the fallback.
- 3.3.0 (2026-12-17): six work packages added from a gap review: P1-12 lab-PC scripts (the workspace pins CPU torch), P4-08 chain threat model and pause decision, P5-15 bridge runbook, P6-10 alerting, P6-11 licences and notices, P7-09 user guide. Totals recomputed (about 211 pd).
- 3.2.0 (2026-12-17): P0 executed. `.zap/rules.tsv` is committed (CI uses it); GPU runs happen on the lab PC; CI now triggers on `feat/**` pushes.
- 3.1.0 (2026-12-17): section 10 points to the prompt pack.
- 3.0.0 (2026-12-17): fully detailed work packages with tiers, owners, dependencies, effort and done-when checks; design specifications for attribution, the bridge data model and API, contract changes and visualisation; evaluation protocol; traceability including FR-14 and FR-15; approvals recorded. Corrects the contract plan: redistribution already credits internal balances, and the per-attacker loop is pooled.
- 2.0.0 (2026-12-17): milestone-ordered gated phases, attribution, federated TinyLlama, Stage 2 prerequisite.
- 1.0.0 (2026-12-17): single consolidated plan replacing IMPROVEMENT_PLAN 0.2.0.
