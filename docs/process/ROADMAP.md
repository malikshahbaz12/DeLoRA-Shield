---
title: Roadmap
status: living
owner: Shahbaz, Waqar
version: 1.5.0
last_updated: 2026-12-24
applies_to: v0.4.0
---

# Roadmap

40% = M1 + M2 + core of M3, weighted by the approved WBS (weeks / 25).

## Milestones

| Milestone | Weeks | Weight | 40% scope | Status |
|---|---|---|---|---|
| M1 Setup & QLoRA | 4 | 16% | all | code complete; Colab notebook not yet executed on a T4 |
| M2 Threat simulation | 4 | 16% | all | code complete; results in RESULTS.md |
| M3 Spectral SVD core | 4 | 16% | core (8%) | core code complete and measured: decision rule v1 has recall 0 on E-2/E-3 although its scores rank attackers well (ADR-010 Outcome); v2 rule is the first M3-completion task |
| M4 Temporal memory | 4 | 16% | interface stub | not started |
| M5 Smart contracts | 4 | 16% | design only | contracts specified, hardened and tested (P4, [CONTRACTS](../architecture/CONTRACTS.md)); supervisor review of the specification open |
| M6 Integration & UI | 3 | 12% | static plots | console, Studio, live nodes, containers and the bridge are built ([BRIDGE_RUNBOOK](../ops/BRIDGE_RUNBOOK.md)); the public test network (P6-01) is open |
| M7 Benchmarks & defense | 2 | 8% | - | not started |

## Increments to 40%

| ID | Week | Owner | Increment | Status |
|---|---|---|---|---|
| I-01 | W1 | Waqar | Repo foundation: uv workspace, pinned env, Makefile, pre-commit, CI | done |
| I-02 | W1-2 | Both | Living docs baseline and ADRs | done |
| I-03 | W2 | Shahbaz | Typed config, policy file, model registry, artifact schema | done |
| I-04 | W2-3 | Shahbaz | Single-client LoRA baseline on CPU | done (see RESULTS) |
| I-05 | W3-4 | Waqar | Colab QLoRA notebook for TinyLlama | code done; T4 run pending |
| I-06 | W4 | Waqar | Dirichlet Non-IID partitioner | done |
| I-07 | W5 | Shahbaz | Attack library | done |
| I-08 | W5-6 | Shahbaz | Round simulator with isolated ground truth | done |
| I-09 | W6-7 | Waqar | Baseline aggregators and global evaluation | done |
| I-10 | W7 | Waqar | Stage 0, verdicts, audit log | done |
| I-11 | W8-9 | Shahbaz | Spectral engine (Stage 1) | done |
| I-12 | W9-10 | Both | Evaluation harness, E-1..E-4, results, demo, v0.4.0 | in progress |
| I-13..I-15 | - | Shahbaz | Read API, events WebSocket, Detection Lab jobs, chain status | done |
| I-16..I-23 | - | Shahbaz | Operations console: foundation, design system, nine pages | done |
| I-24 | - | Shahbaz | Console tests (axe, keyboard, visual, performance), docs, E-5 scaling | done, not yet committed |

## After 40% (W11-W25)

| Milestone | Weeks | Core work | Improvements |
|---|---|---|---|
| M3 completion | W11-12 | decision rule v2 is implemented (ADR-012); held-out recall 0.667 at 20% attackers misses the 0.8 target, so the small-ring case is open; outlier score for untargeted attacks (noise and sign-flip recall is 0) | norm-bound rule; random-projection sketch for TinyLlama-size adapters; ablation of each score |
| M4 | W13-16 | directional momentum, trimmed-mean merge | BLOCK = spike AND persistence; probation for new identities; adaptive Sybil; Krum, FoolsGold |
| M5 | W17-20 | DeLoRAToken, StakingVault, RoundCoordinator, SlashingEngine (four contracts) on Anvil then Arbitrum Sepolia (421614) | bound commitments; non-reveal penalty; optimistic slash with challenge window; 50/50 burn/pull-payment with fuzz tests |
| M6 | W21-23 | Web3.py daemon, dashboard (console pages, API and live events done early, I-13..I-24) | versioned telemetry events; idempotent daemon; 3D PCA, scree, verdict log |
| M7 | W24-25 | stress tests, thesis, defense | full attack x ratio x alpha x aggregator matrix from one command |

The proposal's process figure orders phases differently; the WBS order above is authoritative
(audit finding A14).

## Implementation plan

The work after I-24 and the production addendum is planned in [IMPLEMENTATION_PLAN](IMPLEMENTATION_PLAN.md)
(phases P0..P7, tiers 1..3, 76 work packages) and executed through [PROMPT_PACK](PROMPT_PACK.md).
It maps onto the milestones above as follows.

| Plan phase | Milestone | New requirements |
|---|---|---|
| P0 baseline and governance | - | protocol for pre-registered results |
| P1 real-LLM foundation | M1 completion (TinyLlama run), FR-1 | - |
| P2 detection and attribution | M3 completion | FR-14 |
| P3 Stage 2, merge, adaptive attacker | M4 | - |
| P4 contracts | M5 | - |
| P5 bridge and live console | M6 | - |
| P6 Sepolia and deployable | M6 | FR-15 |
| P7 matrix, applicability, defence | M7 | - |


## Changelog

- 1.5.0 (2026-12-24): M6 status: the bridge (P5).
- 1.4.0 (2026-12-22): M5 status (P4).
- 1.3.0 (2026-12-17): link to the implementation plan and its mapping onto M1..M7.
- 1.2.0 (2026-12-11): held-out outcome of ADR-012 in M3 completion; console work I-13..I-24.
- 1.1.0 (2026-12-10): M3 status and M3-completion scope updated with the E-2/E-3 outcome.
- 1.0.0 (2026-12-10): milestones, increments I-01..I-12 with status, post-40% plan.
