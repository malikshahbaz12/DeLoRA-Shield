---
title: Requirements
status: accepted
owner: Shahbaz
version: 1.10.0
last_updated: 2026-12-27
applies_to: v0.4.0
---

# Requirements

Every feature traces to one of these IDs. Anything that does not is scope creep and stays out.
Milestones follow the approved WBS (M1-M7, 25 weeks). "40%" = M1 + M2 + the core of M3.

**The column "In 40%?" is the state at the 40% review, not today's.** What is met today, with its tests and what is
missing, is in [RELEASE_VERIFICATION](../RELEASE_VERIFICATION.md#requirements).

## Functional requirements

| ID | Statement | Rationale | Acceptance criteria | Milestone | In 40%? |
|---|---|---|---|---|---|
| FR-1 | Fine-tune DistilBERT (CPU) or TinyLlama-1.1B (Colab) with LoRA r=8, alpha=16. | Parameter-efficient fine-tuning is what decentralized participants can afford. | A client produces a `.safetensors` adapter with r=8 on the registry's q/v layers; accuracy beats the head-only baseline (RESULTS M1). | M1 | Yes |
| FR-2 | Inspect only the attention adapter layers (q and v projections). | Bounded input size, architecture-aware. | Registry maps DistilBERT -> `q_lin`,`v_lin` and LLaMA -> `q_proj`,`v_proj`; test asserts LoRA attaches only there; Stage 0 rejects any other tensor (S0-07). | M1, M3 | Yes |
| FR-3 | Partition data across clients with a Dirichlet Non-IID split. | Honest clients must be genuinely different. | Same seed gives same split; lower alpha gives higher measured skew (tests); heatmaps for alpha 0.1/0.5/1.0. | M2 | Yes |
| FR-4 | Simulate targeted backdoors, Gaussian noise (and sign-flip) and Sybil botnets up to 60% of nodes. | The threat model. | Attack library with tests; backdoor reaches high ASR at near-normal CTA (RESULTS I-07); simulator supports attacker ratio <= 0.6. | M2 | Yes |
| FR-5 | Build the client Gram/covariance matrix and decompose it (SciPy) to find the lambda1 spike; return per-client scores. | Central claim: collusion shows up as low-rank structure. | `stage1_spectral.analyse` returns spectrum, spectral ratio and per-client spectral, peer, combined and (v2) label-skew-projected peer scores; synthetic tests pass. | M3 | Yes (core) |
| FR-6 | Anomaly threshold testing. | Thresholds must be measured, not assumed. | Null calibration from all-honest rounds (E-1) sets `tau_ratio`, `tau_peer`, `tau_spectral`; policy records how. Measured: v1 had 0 false alarms but recall 0 on E-2/E-3 (ADR-010 Outcome). v2 (ADR-012) calibrates `tau_projected_peer` the same way and is judged on pre-registered held-out rounds (RESULTS). Calibration across more alphas and seeds completes M3. | M3 | Partly |
| FR-7 | Temporal cosine memory: BLOCK only on spike AND persistent direction. | Single-round analysis cannot separate skewed honest clients from attackers. | Stage 2 keyed by client_id; BLOCK only when both conditions hold for k rounds. At 40%: interface stub. | M4 | No (stub) |
| FR-8 | Merge clean updates with coordinate-wise trimmed mean. | Robust final merge. | `trimmed_mean(beta)` implemented and tested; firewall-in-the-loop merge in M4. | M4 | Baseline only |
| FR-9 | ERC-20 stake and keccak256 commit-reveal (StakingVault, RoundCoordinator). | Economic cost for Sybils. | Commitment = keccak256(abi.encode(roundId, sender, chainId, artifactHash, salt)). | M5 | No |
| FR-10 | Slash 100% of attacker stake: burn 50%, redistribute 50% (SlashingEngine). | Deterrence. | Optimistic slash with challenge window; fuzz test that totals balance. | M5 | No |
| FR-11 | Web3.py daemon bridging engine verdicts to contracts. | Settlement. | Idempotent daemon reading the audit log. | M6 | No |
| FR-12 | Real-time dashboard of client clusters and slashing events. | Explainability. | At 40%: static scree and PCA plots generated from Stage 1 reports. | M6 | Static plots |
| FR-13 | Non-IID stress tests and benchmarks. | Evidence. | At 40%: V-1, E-1..E-4 in RESULTS.md with manifests. | M7 | Early results |
| FR-14 | Attack attribution: for each flagged client the firewall reports a suspected attack type (backdoor-like, noise-like, sign-flip-like or unknown), its coordination (ring or lone), the first round it was flagged and the layers that drive the anomaly, without changing any verdict. | Operators need to know what was attempted, not only who. | Confusion matrix with Wilson and bootstrap intervals on held-out seeds; verdicts byte-identical with attribution on and off; ADR-017. | M3 completion | No (Tier 1 evidence in the implementation plan) |
| FR-15 | Deployable service: one command starts the stack (database, API, worker, bridge, console behind a TLS proxy, local chain); CI proves it; an outside person installs it from INSTALL.md without help. | The project is a client deliverable. | `make up` healthy in CI; ZAP, dependency, image and secret scans green; timed backup, restore, upgrade and rollback drills. | M6 | No |

## Non-functional requirements

| ID | Statement | Acceptance criteria | Milestone | In 40%? |
|---|---|---|---|---|
| NFR-1 | Spectral analysis under 2 s on a standard CPU for a 20-client round. | `test_stage1_under_two_seconds_at_distilbert_scale` and measured Stage 1 time per round in RESULTS. | M3 | Yes |
| NFR-2 | Raw participant data never leaves the client. | Artifacts contain adapter tensors and metadata only; the engine imports no client code (AST test). | All | Yes |
| NFR-3 | $0 budget: i5 laptop, free Colab T4, Anvil and Arbitrum Sepolia. | CPU default install; GPU only in the `gpu` extra; no paid service. | All | Yes |
| NFR-4 | Heavy math off-chain; contracts handle only 32-byte hashes. | Evidence hashes in the audit log; contracts receive hashes only. | M5 | Designed |

## Technologies

The Tools/Technology list of the approved proposal is binding: what it names is used, and nothing
replaces it. A technology that the proposal does not name is allowed only when a requirement cannot
be met without it, and is then listed here with that requirement. `tests/test_technologies.py` fails
when a package declares a dependency that is missing from these tables, or drops one the proposal
names.

### Named in the proposal

| Proposal | In the project | State |
|---|---|---|
| Python 3.11 | every Python package | In use |
| PyTorch | `torch` | In use |
| Hugging Face transformers and peft | `transformers`, `peft` | In use |
| Hugging Face bitsandbytes | `bitsandbytes`, with its helper `accelerate` | Written; runs only on an NVIDIA GPU, so it waits for the TinyLlama run (P1-01) |
| NumPy, SciPy, Scikit-Learn | `numpy`, `scipy`, `scikit-learn` | In use: SciPy decomposes the client matrix, Scikit-Learn projects it for the 3D view |
| Hugging Face safetensors | `safetensors` | In use; the only adapter format the firewall accepts |
| Pinata IPFS | its API, called with `requests` | Written, off by default, not tried yet: it needs the team's own account (P5-16). Without it the contracts get the hash of each file instead of an address |
| Solidity ^0.8.24 | solc 0.8.24 | In use |
| Foundry (anvil, forge, cast) | `forge-std` | In use |
| OpenZeppelin Contracts | `openzeppelin-contracts` | In use |
| Web3.py | `web3` | In use: the bridge from the verdicts to the contracts (FR-11) |
| Foundry Anvil and Arbitrum Sepolia | deploy scripts | Anvil in use; Sepolia is P6-01 |
| React 18, TypeScript | `react`, `react-dom`, `typescript` | In use |
| Vite | `vite` | In use |
| Three.js / React Three Fiber | `three`, `@react-three/fiber`, `@react-three/drei` | In use: clients in 3D |
| Tailwind CSS | `tailwindcss` | In use |
| Google Colab, free T4 GPU | `notebooks/` | Replaced on 2026-12-22 by the team: training runs on the team's own computers and the university lab PC |

### Added because a requirement needs it

| Requirement | Technology | Why |
|---|---|---|
| FR-12, FR-15 | `fastapi`, `uvicorn`, `websockets`, `pydantic`, `pydantic-settings` | A browser cannot read run files. The API serves them and sends live events. |
| FR-15 | `sqlalchemy`, `alembic`, `psycopg` | FR-15 names a database: SQLite on one computer, PostgreSQL on a server. |
| FR-15 | `argon2-cffi`, `prometheus-client` | Sign-in for a shared installation; health figures for its operator. |
| FR-15 | Docker with Compose, Caddy | "One command starts the stack" and "behind a TLS proxy": the containers and the web server that ends HTTPS ([ADR-024](../architecture/adr/ADR-024-packaging.md)). |
| FR-15 | Prometheus, Grafana | Optional: they read the health figures and raise alerts. |
| FR-3, FR-13 | `datasets`, `matplotlib` | Loads AG News; draws the figures of RESULTS.md. |
| FR-4, FR-6 | `pyyaml` | Experiment settings and firewall policies are files that can be reviewed. |
| FR-12 | `@tanstack/react-query`, `@tanstack/react-table`, `@tanstack/react-virtual`, `react-router`, `openapi-fetch` | Parts for React: loading data, long tables, pages, typed API calls. |
| FR-12 | `radix-ui`, `react-hook-form`, `@hookform/resolvers`, `zod` | Parts for React: dialogs and menus that work from the keyboard, forms with checked input. |
| FR-12 | `lucide-react`, `@fontsource/ibm-plex-sans`, `@fontsource/ibm-plex-mono` | Icons and typefaces, stored with the console so that it works offline. |
| FR-9, FR-11 | `eth-account` | Part of Web3.py: a node and a validator sign with their own key, and the API recovers the address from a signature. |
| FR-11 | `requests` | Comes with Web3.py; the bridge also uses it to upload files to Pinata. |
| FR-12 | `viem` | Reads the contracts from the browser without the bridge: current phase, rules, roles, and the hash of the evidence worked out a second time. The rounds themselves come from the bridge through the API. |

Tools for writing, testing and scanning the code (pytest, ruff, mypy, Vitest, Playwright, Trivy, gitleaks
and similar) are not part of the product and are not listed.

## Out of scope

| ID | Exclusion |
|---|---|
| OOS-1 | Static smart-contract auditing offered as a product feature (Slither as a dev tool in CI is fine). |
| OOS-2 | Full-parameter pretraining or full fine-tuning. |
| OOS-3 | Real-value tokens. |

## Traceability (40% scope)

This table records the 40% submission. The code and tests behind every requirement as of 2026-12-22 are in
[REQUIREMENTS_BASELINE](../refinement/REQUIREMENTS_BASELINE.md), today's state in
[RELEASE_VERIFICATION](../RELEASE_VERIFICATION.md#requirements).

| Requirement | Increment | Code | Tests |
|---|---|---|---|
| FR-1 | I-04, I-05 | `delora_client/training/lora_trainer.py`, `notebooks/colab_qlora_tinyllama.ipynb` | `delora-client/tests/test_training_tiny.py` |
| FR-2 | I-03, I-04, I-10 | `delora_common/registry.py`, `stage0_validate.py` | `test_common.py::test_registry_*`, `test_training_tiny.py::test_lora_attaches_only_to_q_and_v`, `test_stage0.py::test_wrong_layer_names` |
| FR-3 | I-06 | `delora_client/data/partition.py` | `test_partition.py` |
| FR-4 | I-07, I-08 | `delora_client/attacks/`, `simulation/round.py` | `test_attacks.py`, `test_training_tiny.py::test_simulate_round_*` |
| FR-5 | I-11 | `delora_engine/firewall/stage1_spectral.py`, `delora_client/training/reference.py` | `test_stage1.py`, `test_stage1_v2.py`, `test_training_tiny.py::test_class_references_trained_once_and_disjoint_from_pools` |
| FR-6 | I-11, I-12 | `delora_lab/calibrate.py`, `policies/default.yaml`, `delora_engine/evaluation/detection.py` | `test_stage1.py::test_common_direction_not_flagged_after_null_calibration`, `test_lab.py::test_calibrate_uses_only_requested_seeds`, `test_aggregation_audit_detection.py::test_auroc_ranking_and_ties` |
| FR-7 | I-11 (stub) | `stage2_temporal.py` | - |
| FR-8 | I-09 | `delora_engine/aggregation/robust.py` | `test_aggregation_audit_detection.py` |
| FR-12 | I-12 | `delora_engine/evaluation/plots.py` | figures in RESULTS.md |
| FR-13 | I-09, I-12 | `delora_lab/runner.py` | RESULTS.md |
| NFR-1 | I-11 | `stage1_spectral.py` | `test_stage1.py::test_stage1_under_two_seconds_at_distilbert_scale` |
| NFR-2 | I-08, I-10 | `artifacts.py`, `pipeline.py` | `tests/test_repo_rules.py` |

## Traceability (Tier 2, contracts)

| Requirement | Work package | Code | Tests |
|---|---|---|---|
| FR-9 | P4-02 | `StakingVault.sol`, `RoundCoordinator.sol` | `RoundCoordinator.t.sol`, `StakingVault.t.sol` |
| FR-10 | P4-03, P4-04 | `SlashingEngine.sol`, `StakingVault.settleSlash` | `SlashingEngine.t.sol`, `Invariants.t.sol` |
| FR-9 | ADR-025 | `delora_common/node_wallet.py`, `delora_client/wallet.py`, `delora_bridge/state_machine.py` | `test_own_wallets_anvil.py` |
| FR-10, FR-11 | ADR-026 | `ReportCouncil.sol`, `delora_worker/validator.py`, `delora_api/validation.py` | `ReportCouncil.t.sol`, `test_validators_anvil.py`, `test_validation.py` |
| FR-11, NFR-4 | ADR-028 | `RoundSeals.sol`, `delora_bridge/state_machine.py` | `RoundSeals.t.sol`, `test_bridge_anvil.py` |
| NFR-4 | P4-01, P4-03 | [CONTRACTS](../architecture/CONTRACTS.md): hashes in storage, URIs in events | `test_CommitmentIsTheSpecifiedHash`, `test_MetricsHashIsUsedOnce` |

## Changelog

- 1.10.0 (2026-12-27): says that "In 40%?" is history and where today's state is; the seal of every round in the
  traceability (ADR-028).
- 1.9.0 (2026-12-27): own wallets and validators in the traceability; `eth-account` listed (ADR-025, ADR-026).
- 1.8.0 (2026-12-24): Web3.py is in use and Pinata IPFS is written (P5-01, P5-16); `requests` listed.
- 1.7.0 (2026-12-24): technologies of FR-15: Docker, Caddy, Prometheus, Grafana (ADR-024).
- 1.6.0 (2026-12-22): technologies: what the proposal names, what is missing (Web3.py, Pinata IPFS) and what a requirement adds.
- 1.5.0 (2026-12-22): link to the current traceability of all requirements (refinement Phase 0).
- 1.4.0 (2026-12-22): traceability of FR-9, FR-10 and NFR-4 to the contracts (P4).
- 1.3.0 (2026-12-17): FR-14 (attack attribution) and FR-15 (deployable service) added from the implementation plan.
- 1.2.0 (2026-12-11): FR-5/FR-6 traceability for decision rule v2 (ADR-012).
- 1.1.0 (2026-12-10): FR-6 status and traceability updated with measured E-1/E-2 outcome.
- 1.0.0 (2026-12-10): FR-1..FR-13, NFR-1..NFR-4, OOS-1..OOS-3 and the 40% traceability table.
