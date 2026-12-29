---
title: DeLoRA-Shield documentation
status: living
owner: Waqar
version: 1.28.1
last_updated: 2026-12-29
applies_to: v0.4.0
---

# DeLoRA-Shield documentation

DeLoRA-Shield is a firewall for model updates in decentralized LoRA fine-tuning. Instead of
filtering network packets it inspects every LoRA adapter a participant submits and returns
ALLOW (merge), QUARANTINE (exclude this round, keep watching), BLOCK (exclude and slash) or
REJECT (malformed). A spectral check on the round's updates raises suspicion; a temporal check
confirms it; only confirmed attackers lose their stake.

**Start here:** [INSTALL](../INSTALL.md) to run it, [USER_GUIDE](ops/USER_GUIDE.md) to use it, task by task,
[LIMITATIONS](LIMITATIONS.md) before you rely on it.

## Status

| Milestone | Status |
|---|---|
| M1 Set-up and training | DistilBERT complete; TinyLlama waits for training on the lab PC (P1-01) |
| M2 Threat simulation | complete, with an adaptive attacker (not measured yet) |
| M3 Spectral core | complete; decision rule v1 measured recall 0 (ADR-010), replaced by v2 label-skew projection (ADR-012). Pre-registered held-out evaluation: honest FPR 0 (pass), recall 0.667 at 20% attackers against the 0.8 target (missed); see RESULTS |
| Operations console | twelve pages and three for administration, live events, the Studio, nodes on other computers, the rounds on the chain; see [UI README](ui/README.md) |
| M4 Temporal memory and merge | code and tests complete; waits for its development runs (P3-05), so no policy blocks yet. The merge of allowed updates runs in every Studio session |
| M5 Contracts | written and tested on a local chain; not on a public one, not audited |
| M6 Bridge and console | both are built. The bridge has settled rounds on local chains only, and real rounds have nobody to slash yet (M4); its test suite passes. Open: the public test network (P6-01) |
| M7 Evaluation | one-round comparisons done; several rounds (P2-07) paused; see [PROGRESS](process/PROGRESS.md) |
| Refinement Phases 0 to 6 | built; what has been run and what has not: [RELEASE_VERIFICATION](RELEASE_VERIFICATION.md) |

## Documents

| Area | Document |
|---|---|
| First | [INSTALL](../INSTALL.md), [LIMITATIONS](LIMITATIONS.md), [RELEASE_VERIFICATION](RELEASE_VERIFICATION.md), [CHANGELOG](../CHANGELOG.md) |
| Requirements | [REQUIREMENTS](requirements/REQUIREMENTS.md), [THREAT_MODEL](requirements/THREAT_MODEL.md) |
| Architecture | [ARCHITECTURE](architecture/ARCHITECTURE.md), [INTERFACES](architecture/INTERFACES.md), [API](architecture/API.md), [API_REFERENCE](architecture/API_REFERENCE.md) (generated), [AUDIT_FINDINGS](architecture/AUDIT_FINDINGS.md), [ADRs](architecture/adr/ADR-000-template.md) |
| Configuration | [CONFIG_REFERENCE](config/CONFIG_REFERENCE.md) (experiment configs), [CONFIGURATION](ops/CONFIGURATION.md) (environment variables of the API, worker and console) |
| Operations | [USER_GUIDE](ops/USER_GUIDE.md) (what each role can do, eight tasks step by step), [ADMIN_GUIDE](ops/ADMIN_GUIDE.md) (first day, each week, updates), [RUNBOOK](ops/RUNBOOK.md) (start, stop, upgrade, incidents), [BACKUP](ops/BACKUP.md) (backups and restore), [LIVE_NODES](ops/LIVE_NODES.md) (nodes on other computers), [PRODUCTION_GUIDE](ops/PRODUCTION_GUIDE.md) (what is missing for a real network, and how to do it), [BRIDGE_RUNBOOK](ops/BRIDGE_RUNBOOK.md) (the bridge to the contracts: rounds that are stuck, appeals, keys, the test network), [PERFORMANCE](ops/PERFORMANCE.md) (load, and failures caused on purpose); Prometheus, alert and Grafana files in `deploy/observability/` |
| Contracts | [CONTRACTS](architecture/CONTRACTS.md) (specification, tests, gas, deployment) |
| Security | [THREAT_MODEL](requirements/THREAT_MODEL.md) (firewall, chain and bridge), [THREAT_MODEL_CONSOLE](security/THREAT_MODEL_CONSOLE.md) (console STRIDE, OWASP ASVS L1), [STANDARDS_MAPPING](security/STANDARDS_MAPPING.md) (OWASP LLM Top 10, NIST AI RMF, EU AI Act Article 15), [SECURITY](../SECURITY.md) (reporting) |
| Process | [ENVIRONMENT](process/ENVIRONMENT.md), [COLAB](process/COLAB.md), [ROADMAP](process/ROADMAP.md), [IMPLEMENTATION_PLAN](process/IMPLEMENTATION_PLAN.md), [PROMPT_PACK](process/PROMPT_PACK.md), [PROGRESS](process/PROGRESS.md), [hand-over files](process/handover/README.md), [CONTRIBUTING](process/CONTRIBUTING.md), [RELATED_WORK](process/RELATED_WORK.md) |
| Defence | [VIVA_PACK](process/VIVA_PACK.md) (hard questions, a demo of 8 minutes), [CLAIMS_LEDGER](process/CLAIMS_LEDGER.md) (every claim with its evidence), [DEMO_RUNBOOK](process/DEMO_RUNBOOK.md) (15 minutes for visitors), [INTERVIEW_GUIDE](process/INTERVIEW_GUIDE.md) (no interview has taken place yet) |
| Dashboard | [UI README](ui/README.md), [UI_GUIDE](ui/UI_GUIDE.md), [DESIGN_TOKENS](ui/DESIGN_TOKENS.md), [ACCESSIBILITY](ui/ACCESSIBILITY.md), [CHAIN_VIEW](ui/CHAIN_VIEW.md), [PERFORMANCE](ui/PERFORMANCE.md) |
| Refinement | [QUALITY_PLAN](refinement/QUALITY_PLAN.md) (what the tests of 2026-12-29 found, and how each fault is repaired), [REDESIGN_PLAN](refinement/REDESIGN_PLAN.md) (review of the redesign prompt and the plan for it; built on 2026-12-24), [DEVELOPMENT_PLAN](refinement/DEVELOPMENT_PLAN.md) (what each feature gains, in which order, and how it is proven), [FEATURE_INVENTORY](refinement/FEATURE_INVENTORY.md) (every page, endpoint, command and key, and what is missing), [REQUIREMENTS_BASELINE](refinement/REQUIREMENTS_BASELINE.md) (state of 2026-12-22) |
| Results | [RESULTS](results/RESULTS.md) (generated), [THESIS_TABLES](results/THESIS_TABLES.md) (the same tables with lasting numbers, for the report), [MANIFEST_INDEX](results/MANIFEST_INDEX.md) (which run stands behind which figure) |
| Examples | [screen_updates](../examples/screen_updates/README.md) (the firewall in a training program of your own) |
| Models and data | [MODEL_CARD](ai/MODEL_CARD.md), [THIRD_PARTY_NOTICES](../THIRD_PARTY_NOTICES.md) |
| AI sessions | [MASTER_CONTEXT](ai/MASTER_CONTEXT.md) |

ADRs: [001](architecture/adr/ADR-001-package-names.md) ·
[002](architecture/adr/ADR-002-lora-registry.md) ·
[003](architecture/adr/ADR-003-spectral-input.md) ·
[004](architecture/adr/ADR-004-safetensors-only.md) ·
[005](architecture/adr/ADR-005-stable-client-id.md) ·
[006](architecture/adr/ADR-006-ground-truth-isolation.md) ·
[007](architecture/adr/ADR-007-versioned-policy.md) ·
[008](architecture/adr/ADR-008-measured-results-only.md) ·
[009](architecture/adr/ADR-009-frozen-head.md) ·
[010](architecture/adr/ADR-010-stage1-decision-rule.md) ·
[011](architecture/adr/ADR-011-lab-package.md) ·
[012](architecture/adr/ADR-012-label-skew-projection.md) ·
[013](architecture/adr/ADR-013-db-job-queue.md) ·
[014](architecture/adr/ADR-014-roster-execution.md) ·
[015](architecture/adr/ADR-015-aggregator-comparison.md) ·
[016](architecture/adr/ADR-016-accounts-and-sessions.md) ·
[017](architecture/adr/ADR-017-attack-attribution.md) ·
[018](architecture/adr/ADR-018-causal-lm-federated-lab.md) ·
[019](architecture/adr/ADR-019-stage2-temporal-memory.md) ·
[020](architecture/adr/ADR-020-bridge-and-contract-changes.md) ·
[021](architecture/adr/ADR-021-norm-bound-and-alignment.md) ·
[022](architecture/adr/ADR-022-adaptive-attacker.md) ·
[023](architecture/adr/ADR-023-live-nodes.md) ·
[024](architecture/adr/ADR-024-packaging.md) ·
[025](architecture/adr/ADR-025-node-owned-wallets.md) ·
[026](architecture/adr/ADR-026-validators.md) ·
[027](architecture/adr/ADR-027-second-factor.md) ·
[028](architecture/adr/ADR-028-round-seals.md) ·
[029](architecture/adr/ADR-029-many-open-pages.md) ·
[030](architecture/adr/ADR-030-own-names.md)

## Quick start

```bash
make up                     # everything in containers: http://localhost:8080 (INSTALL)
make setup && make test     # the code: see process/ENVIRONMENT.md
make demo                   # 10-client round through the firewall
make experiments            # regenerate every number in results/RESULTS.md
make dev                    # API on :8000, the job worker and the console on :5173
```

## Changelog

- 1.28.1 (2026-12-29): ADR-030.
- 1.28.0 (2026-12-29): QUALITY_PLAN.
- 1.27.0 (2026-12-28): ADR-029.
- 1.26.0 (2026-12-27): user guide, viva pack, claims ledger, interview guide, load and failures, numbered tables, an
  example; ADR-028.
- 1.25.0 (2026-12-27): standards mapping (P7-05).
- 1.24.0 (2026-12-27): ADR-025 to ADR-027.
- 1.23.0 (2026-12-25): PRODUCTION_GUIDE added; the bridge's tests pass.
- 1.22.0 (2026-12-24): the redesign plan (review and tasks, not started).
- 1.21.0 (2026-12-24): the bridge: status and runbook (P5).
- 1.20.0 (2026-12-24): INSTALL, LIMITATIONS, RELEASE_VERIFICATION, ADMIN_GUIDE, API_REFERENCE, MODEL_CARD,
  notices and ADR-024; the milestones as they stand.
- 1.19.0 (2026-12-24): LIVE_NODES, ADR-022 and ADR-023; the console's pages.
- 1.18.1 (2026-12-23): technology and live data in the refinement plan.
- 1.18.0 (2026-12-22): refinement development plan.
- 1.17.0 (2026-12-22): refinement documents.
- 1.16.0 (2026-12-22): contracts and chain threat model linked (P4).
- 1.15.0 (2026-12-17): ADR-021 (P2-03 norm bound and alignment).
- 1.14.0 (2026-12-17): PROGRESS ledger and hand-over files.
- 1.13.0 (2026-12-17): ADR-017..020 (proposed), requirements FR-14 and FR-15.
- 1.12.0 (2026-12-17): PROMPT_PACK.
- 1.11.0 (2026-12-17): IMPLEMENTATION_PLAN (draft).
- 1.10.0 (2026-12-13): RUNBOOK and BACKUP (I-34).
- 1.9.0 (2026-12-12): ADR-016 (accounts and sessions), console threat model (I-33).
- 1.8.0 (2026-12-12): ADR-015 (aggregator comparison, scenario files, reports) (I-32).
- 1.7.0 (2026-12-11): ADR-014 (roster-based rounds, Studio) (I-28, I-29).
- 1.6.0 (2026-12-11): ADR-013 and CONFIGURATION links; `make dev` starts the worker (I-27).
- 1.5.0 (2026-12-11): console documents and demo runbook (I-24); held-out outcome in M3 status.
- 1.4.0 (2026-12-11): dashboard README link (I-16).
- 1.3.0 (2026-12-11): API reference link (I-13).
- 1.2.0 (2026-12-11): ADR-012 link; M3 status for decision rule v2.
- 1.1.0 (2026-12-10): M3 status reflects the measured E-2 outcome.
- 1.0.0 (2026-12-10): entry point for the 40% documentation set.
