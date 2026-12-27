---
title: Standards mapping
status: living
owner: Shahbaz
version: 1.0.1
last_updated: 2026-12-27
applies_to: v1.0.0-rc.1
---

# Standards mapping

Which parts of three public documents DeLoRA-Shield supports, what in this repository shows it, and what
is not covered. The documents are the OWASP Top 10 for LLM Applications 2025 (LLM03 and LLM04), the NIST AI
Risk Management Framework 1.0, and Article 15 of the EU AI Act.

**This is not a statement of conformity.** "Supports" means: the control helps someone who works with that
document. Nobody outside the project has assessed it, and a student project on one computer does not meet a
framework that is written for organisations. The limits of the project itself are in
[LIMITATIONS](../LIMITATIONS.md); where a row below sounds better than that document, that document is right.

All sources were opened and read on 2026-12-27. They are listed at the end.

## OWASP LLM03:2025, supply chain

OWASP names the case this project is about. Its risk 6 says that a malicious LoRA adapter can compromise the
base model it is merged with, also in collaborative merge environments; its risk 7 is the abuse of
collaborative development; its fifth example attack is a supplier's LoRA adapter that was changed and then
merged into a model.

| OWASP item | How the project supports it | Evidence | Not covered |
|---|---|---|---|
| Risk 6, vulnerable LoRA adapters | every adapter is checked for its form (Stage 0) and its geometry (Stage 1) before it can be merged; only ALLOWed updates reach the merge | `test_stage0.py`, `test_stage1_v2.py`; held-out rounds: 66.7%, 87.5% and 94.4% of a backdoor ring caught at 20%, 40% and 60% ([RESULTS](../results/RESULTS.md)) | one attacker alone; attackers that send noise or reverse their update, under the active policy; adapters from outside a round, for example a download from a model hub |
| Risk 7, abuse of collaborative development | nodes hold a key of their own; a verdict and its reason are written down for every update; a Blocked owner can lose a stake | [LIVE_NODES](../ops/LIVE_NODES.md), [ADR-025](../architecture/adr/ADR-025-node-owned-wallets.md), `test_attackers_lose_their_own_stake` | the server's operator is trusted; no policy that is in use gives BLOCK yet, so no real node has lost stake |
| Risk 5, weak model provenance | a run writes down the base model's exact version and the sha256 of its weights; a live node with another version is refused | `delora-common/src/delora_common/sources.py`, the Model page, `delora-client/src/delora_client/node.py` | a hash shows that the file is the same one, not that its author is honest |
| Mitigation 3, red teaming | attacks are part of the project and are run against the firewall: backdoor ring, noise, reversed update | RESULTS, sections E-2, P2-03 and P2-08 | the attacker that knows the rules is written ([ADR-022](../architecture/adr/ADR-022-adaptive-attacker.md)) and has not been run |
| Mitigation 4, list of components | the release workflow writes a list of the contents of each image (SBOM, CycloneDX), and has it signed for an image that is published | `.github/workflows/release.yml`, `scripts/scan_images.sh` | that workflow has never run on GitHub, because a person has to start it; there is no such list for models and data |
| Mitigation 5, licences | one generated file with the licences of all libraries, models and data; an unknown or refused licence stops CI | [THIRD_PARTY_NOTICES](../../THIRD_PARTY_NOTICES.md), `make notices-check` | the project itself has no licence yet |
| Mitigation 6, integrity by signing and file hashes | the sha256 of every update is compared with the announced one; its keccak256 is committed on the chain before the update is shown; pickle files are refused | `test_hash_mismatch_rejected`, `test_pickle_bin_rejected`, `test_a_changed_file_is_refused` | the base model's files are not signed by their publisher, so nothing can be verified there |
| Mitigation 7, monitoring of merge environments | Attack Monitor, audit log, user activity, ten alert rules | [UI_GUIDE](../ui/UI_GUIDE.md), [RUNBOOK](../ops/RUNBOOK.md), `deploy/observability/alerts_test.yml` | the audit log is a normal file: someone with access to the computer can change it. It shows for rounds that were settled on the chain, whose verdicts are sealed there ([ADR-028](../architecture/adr/ADR-028-round-seals.md)) |
| Mitigation 8, anomaly detection on supplied models | this is what the firewall does | as risk 6 | as risk 6 |
| Risk 1 and mitigations 2 and 9, old or vulnerable packages | versions fixed in lock files; libraries, images and the git history are scanned in CI | CI job `supply-chain`, `make scan-libraries`, `make scan-secrets` | nobody watches for new findings after the project ends |
| Risks 3, 4, 8 and 9, mitigations 1 and 10 | - | - | not the subject of this project: choice of suppliers, terms of use, models on devices |

## OWASP LLM04:2025, data and model poisoning

| OWASP item | How the project supports it | Evidence | Not covered |
|---|---|---|---|
| Backdoors and "sleeper agents" | the attack is reproduced: with plain averaging and 40% attackers, 99.8% of the texts with the trigger get the attacker's answer after three rounds, while normal accuracy stays at 89.2%; the firewall looks at the geometry of updates and not at accuracy | RESULTS, sections V-1 and E-2 | a backdoor that is already in the base model |
| Malicious pickling | only `.safetensors` is read | [ADR-004](../architecture/adr/ADR-004-safetensors-only.md), `test_pickle_renamed_to_safetensors_fails_parse` | - |
| Mitigation 1, origin of data | manifests with data set, seed, configuration, commit and hashes | [ADR-008](../architecture/adr/ADR-008-measured-results-only.md), `docs/results/manifests/` | in a live run a node's data never leaves the node, so its origin is only what the node says |
| Mitigation 2, compare outputs with a trusted source | clean accuracy and attack success are measured on fixed test texts in every experiment | RESULTS | a live round has no known trigger, so attack success cannot be measured there |
| Mitigation 3, sandboxing and anomaly detection | Stage 0 and Stage 1 before the merge; the containers run without root and without extra rights | [ADR-012](../architecture/adr/ADR-012-label-skew-projection.md), `scripts/check_containers.sh` | as in LLM03, risk 6 |
| Mitigation 6, data version control | runs are fixed by manifest hashes and are not overwritten | `test_comparison_runs_do_not_overwrite_primary` | data sets are named and hashed, not kept in a version control system |
| Mitigation 8, tests with federated-learning attacks | six aggregation methods and the firewall on the same poisoned rounds, with the expectations written down before | RESULTS, section P2-08; [pre-registrations](../results/prereg/p2-08-baselines.md) | one model, one data set, 20 nodes, one round, three seeds |
| Mitigation 9, thresholds for anomalous behaviour | thresholds come from rounds without attackers, are fixed in a versioned policy, and each verdict carries the hash of its policy | [ADR-007](../architecture/adr/ADR-007-versioned-policy.md), [ADR-010](../architecture/adr/ADR-010-stage1-decision-rule.md) | thresholds hold for this model and this LoRA shape only |
| Mitigations 4, 5, 7 and 10 | - | - | not the subject of this project: choice of data for a use case, vector databases, retrieval |

## NIST AI Risk Management Framework 1.0

Four functions: Govern, Map, Measure, Manage. The table lists the subcategories to which something in this
repository contributes. On 9 December 2026 NIST published a draft of version 2.0 under a new name (comments
are open until 8 February 2027); until a final text exists, 1.0 is the version to use.

| Subcategory | How the project supports it | Evidence | Not covered |
|---|---|---|---|
| GOVERN 1.4, transparent policies and procedures | the rules of a verdict are a versioned file whose hash is in every verdict; decisions are written down as ADRs | `policies/`, [ADRs](../architecture/adr/ADR-000-template.md) | an organisation's own policy and priorities |
| GOVERN 6.1, risks from third parties | updates of other parties are never trusted without a check; licences are listed | [THREAT_MODEL](../requirements/THREAT_MODEL.md), THIRD_PARTY_NOTICES | contracts with the parties, intellectual property in their data |
| MAP 1.1 and MAP 2.3, intended use, scientific integrity | model card with "what it is for" and "what it is not for"; experiments are registered before they run, and expectations that failed are published | [MODEL_CARD](../ai/MODEL_CARD.md), `docs/results/prereg/`, RESULTS | - |
| MAP 4.1 and MAP 4.2, risks and controls of components | threat models for firewall, chain, bridge and console, each threat with its test or its remaining risk | [THREAT_MODEL](../requirements/THREAT_MODEL.md), [THREAT_MODEL_CONSOLE](THREAT_MODEL_CONSOLE.md) | legal risks |
| MEASURE 1.1, write down what is not measured | a document for limits; "not run yet" stands in RESULTS where a result is missing | [LIMITATIONS](../LIMITATIONS.md) | - |
| MEASURE 2.1 and 2.3, documented tests, conditions like in use | every number links to a manifest with configuration, seeds, versions and hashes | `docs/results/manifests/` | the conditions are **not** those of use: one computer plays all nodes, one after the other |
| MEASURE 2.5, valid and reliable, limits of generalisation | held-out rounds that were scored once; 95% intervals; the missed aim is reported as missed | RESULTS, pre-registered evaluation | TinyLlama and every other model or data set |
| MEASURE 2.7, security and resilience | attacks against the firewall, STRIDE tables, ZAP scan of the console, Slither and invariant tests of the contracts | CI jobs `security`, `contracts`, `supply-chain` | no test or audit by anybody outside the project |
| MEASURE 2.8, transparency and accountability | every verdict shows its scores, thresholds and reasons; the table of verdicts can be rebuilt and compared with the hash on the chain | `delora-bridge verify`, the Audit page | the chain cannot tell whether an update was poisoned |
| MEASURE 2.13, how good the measurement is | false alarms on honest rounds, an ablation of each score, and a comparison with other methods | RESULTS, sections E-1, P2-08 and P2-10 | - |
| MANAGE 2.4, switch off what misbehaves | an update can be kept out of the merge, a node's key withdrawn, a round closed without a merge | `delora-admin`, [RUNBOOK](../ops/RUNBOOK.md) | nothing undoes a model that somebody has already copied |
| MANAGE 3.1, third-party resources are monitored | verdicts per node over all rounds, Attack Monitor | Clients page, Attack Monitor | Stage 2, the memory over rounds, has no calibrated policy yet |
| MANAGE 4.1, plans after deployment: appeal and override, incident response, recovery | an appeal to an arbiter on the chain; runbooks; a backup that was restored on trial | `test_UpheldAppealCancelsAndNobodyIsSlashed`, [BACKUP](../ops/BACKUP.md), [RUNBOOK](../ops/RUNBOOK.md) | nobody operates the system day by day |
| MANAGE 4.3, errors are tracked and told | the change log and the results name what went wrong, also our own mistakes | [CHANGELOG](../../CHANGELOG.md), "Timing disclosure" and "Post-hoc" in RESULTS | - |

## EU AI Act, Article 15: accuracy, robustness, cybersecurity

Article 15 sets requirements for **high-risk** AI systems. DeLoRA-Shield is not one; it is a research prototype
that classifies news and judges model updates. The table answers another question: if somebody trained a high-risk
system together with other parties, which part of Article 15 could such a firewall help with?

| Theme | How the project supports it | Evidence | Not covered |
|---|---|---|---|
| 15(1), an appropriate level throughout the lifecycle | accuracy and attack success after each round, on fixed texts | console, page Benchmarks | what is "appropriate" for a use; anything after training |
| 15(3), accuracy and its metrics are declared | numbers with intervals and their origin in the model card | [MODEL_CARD](../ai/MODEL_CARD.md) | instructions for use of a product |
| 15(4), resilience against errors and faults; feedback loops of systems that go on learning | a round is not merged when it cannot be judged; the bridge continues after a crash without sending a step twice; an answer to each failure in the runbook | [LIVE_NODES](../ops/LIVE_NODES.md), `test_a_bridge_killed_between_the_commitments_sends_none_twice` | no second server: when the one computer fails, the service stops |
| 15(5), attacks on training data ("data poisoning") and on pre-trained parts ("model poisoning"): prevent, detect, respond, resolve, control | prevent: Stage 0 and one key per node. Detect: Stage 1. Respond: QUARANTINE and REJECT keep an update out. Resolve: appeal and arbiter. Control: audit log and evidence hash | as in the OWASP tables | the recall is below 80% at 20% attackers; single, noisy, reversing and adaptive attackers |
| 15(5), adversarial examples and model evasion | - | - | not covered: the firewall sees updates, not requests to the finished model |
| 15(5), attacks on confidentiality | raw texts never leave a node; only hashes go on the chain | [THREAT_MODEL](../requirements/THREAT_MODEL.md), rows CI1 and CI2 | the operator sees every update, and an update can hold traces of its texts; that was not measured |

**When it applies.** Regulation (EU) 2026/1744 (the "Digital Omnibus on AI", published on 24 July 2026) moved the
dates. In the amended Article 113 the chapter with Article 15 applies from 2 December 2027 to the systems of Annex III
and from 2 August 2028 to those of Annex I. We read this in a consolidated copy and in reports of law firms; the page of
the Official Journal did not show the text on the day we tried. Check the date there before you rely on it.

## What would have to happen before anybody may say more

1. The missing measurements: Stage 2, the attacker that knows the rules, a second model, more rounds (see
   [PRODUCTION_GUIDE](../ops/PRODUCTION_GUIDE.md)).
2. A review of the contracts and of the console by somebody outside the project.
3. An owner who runs the system and answers for it. Frameworks address organisations, not programs.

## Sources

- OWASP Gen AI Security Project, [LLM03:2025 Supply Chain](https://genai.owasp.org/llmrisk/llm032025-supply-chain/)
  and [LLM04:2025 Data and Model Poisoning](https://genai.owasp.org/llmrisk/llm042025-data-and-model-poisoning/).
- NIST, [Artificial Intelligence Risk Management Framework (AI RMF 1.0)](https://nvlpubs.nist.gov/nistpubs/ai/NIST.AI.100-1.pdf),
  January 2023, and the [page of the framework](https://www.nist.gov/itl/ai-risk-management-framework) for the state of
  version 2.0.
- Regulation (EU) 2024/1689, [Article 15](https://artificialintelligenceact.eu/article/15/) and
  [Article 113](https://artificialintelligenceact.eu/article/113/) in the consolidated copy of the Future of Life Institute.
- About the new dates: [Gibson Dunn](https://www.gibsondunn.com/eu-ai-act-omnibus-agreement-postponed-high-risk-deadlines-and-other-key-changes/),
  [Acompli](https://acompli.ie/news/ai-omnibus-enters-into-force-july-2026/).

## Changelog

- 1.0.1 (2026-12-27): the seal of a round (ADR-028); the signed list of an image's contents (P6-05).
- 1.0.0 (2026-12-27): first version (P7-05).
