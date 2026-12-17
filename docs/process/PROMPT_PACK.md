---
title: Prompt Pack
status: draft
owner: Shahbaz, Waqar
version: 1.0.0
last_updated: 2026-12-17
applies_to: IMPLEMENTATION_PLAN 3.0.0
---

# Prompt Pack

One prompt per phase and tier, in execution order. Each prompt implements the work packages (WPs) of the same ID in `docs/process/IMPLEMENTATION_PLAN.md`; if a prompt and the plan disagree, the plan wins and the disagreement is reported.

## How to use

1. Start a fresh session in the repository. Paste the **Common header** (section 0) and then one prompt. In the repository the prompts also say to read the header from this file, so pasting only the prompt works once this file is committed.
2. Run prompts in order. Every prompt begins with a precondition check against the previous gate; if it fails, the session stops and reports.
3. Some WPs need things the agent cannot do: a Colab or Kaggle T4 (P1b, P2b), your `sudo` (P0), interviews (P7b). Those prompts split into agent steps and **user steps**, and tell the agent to stop and hand over precisely.
4. Each prompt ends with a report and a proposed commit message. The agent does not commit (only P0 does, as approved).

| Prompt | Tier | Plan WPs | Needs the user |
|---|---|---|---|
| P0 | 1 | P0-01..P0-04 | sudo for Docker |
| P1a | 1 | P1-02..P1-07, P1-09 | no |
| P1b | 1 | P1-01, P1-08, P1-11 | T4 runs |
| P1c | 2 | P1-10 | T4 timing |
| P2a | 1 | P2-01, P2-03, P2-04 | no |
| P2b | 1 | P2-05, P2-06, P2-07, P2-11 | T4 runs, long CPU runs |
| P2c | 2 | P2-02, P2-08, P2-09, P2-10 | no |
| P3a | 2 | P3-01, P3-02, P3-03, P3-06 | no |
| P3b | 2 | P3-04, P3-05 | long runs |
| P4 | 2 | P4-01..P4-07 | no |
| P5a | 2 | P5-01..P5-06, P5-13 | no |
| P5b | 2 | P5-07, P5-08 | no |
| P5c | 2 | P5-09..P5-12, P5-14 | no |
| P6a | 2 | P6-01 | faucet funds, explorer API key |
| P6b | 2 | P6-02..P6-05 | push for CI |
| P6c | 2 | P6-06..P6-09 | outside tester |
| P7a | 2 | P7-01, P7-05, P7-07 | no |
| P7b | 2 | P7-04, P7-06, P7-08 | interviews, rehearsal |
| P7c | 3 | P7-02 | T4 run |
| P7d | 3 | P7-03 | no |

## 0. Common header (paste before every prompt)

```text
You are working in the DeLoRA-Shield repository (uv workspace: delora-common, delora-client, delora-engine, delora-lab, delora-api, delora-worker, delora-contracts, delora-dashboard; branch feat/production-v1). Authoritative sources: docs/process/IMPLEMENTATION_PLAN.md (the plan; WP IDs such as P2-04), docs/requirements/REQUIREMENTS.md, docs/process/ROADMAP.md, docs/architecture/adr/, docs/requirements/THREAT_MODEL.md, docs/architecture/AUDIT_FINDINGS.md. Before starting read the plan's section 1 (definition of done), section 3 (design specifications) and section 5 (evaluation protocol).

RULES
1. Scope: implement only the work packages named in this prompt. Anything that does not trace to an FR or NFR ID or a plan WP is out of scope; report it instead of building it.
2. Approvals: the user approved every item in plan section 1. A [LOCK] work package still needs its ADR written first (status proposed) and its pre-registration filed before code. If evidence contradicts an ADR or the plan, stop and report. Do not change firewall maths, thresholds, verdict meanings, attack behaviour or proposal scope beyond what the WP says.
3. Honesty: never invent or hardcode results. Every number in docs comes from a generated file with a manifest (ADR-008). Report criteria that are not met as not met. Never retune on held-out data. If a premise in the prompt turns out to be false, stop and report it.
4. Ground-truth isolation (ADR-006): the engine never sees attacker labels. Ground truth is read only by evaluation and report code and by permitted API read models.
5. Console: additive only, single light theme, no purple, no gradients, no hardcoded numbers in delora-dashboard/src, fixtures recorded from the real API, accessibility and keyboard behaviour preserved.
6. Git: do not commit, push or tag unless this prompt says so. At the end propose commit message(s) and wait. Never force-push. End commit messages with the attribution trailer your session requires.
7. Secrets: never print, log or put on a command line any password, key or token. Use environment variables, stdin or keystore paths. Send no project or user details to external services.
8. Processes: stop only processes you started, by PID. Keep scratch files outside the repository.
9. Environment: export PATH=$HOME/.local/node24/bin:$HOME/.local/bin:$HOME/.foundry/bin:$PATH. Python via .venv/bin/python or uv run --frozen. There is no CUDA on this machine: GPU runs happen on Colab or Kaggle and are executed by the user. Docker is available only after plan WP P0-02.
10. Method: read the code before changing it. Keep DistilBERT and all existing behaviour byte-identical unless the WP says otherwise (existing tests and goldens prove it). Add tests with each change. Run the relevant checks after every WP and fix failures at the cause; never weaken a test to make it pass. Keep changes small and reviewable.

CHECKS: make lint, make typecheck, make test, make docs-check. API changes also make openapi and make api-types-check. Dashboard changes also make dashboard-lint, make dashboard-test and make dashboard-e2e. Contracts: forge build, forge test, forge fmt --check. Update CHANGELOG.md, and bump the front-matter version and Changelog section of every doc you change.

FINAL REPORT: per WP status (Done, Partial or Blocked); files changed; checks run with pass and fail counts; numbers produced and their manifest paths; deviations from the plan with reasons; open questions for the user; proposed commit message(s).
```

## P0. Baseline and governance (Tier 1)

```text
Follow the Common header in docs/process/PROMPT_PACK.md section 0 (read it first).

TASK: plan phase P0, WPs P0-01 to P0-04. This is the only prompt in the pack that may commit and push, and only as described in P0-01.

PRECONDITION: you are on branch feat/production-v1 and the I-25..I-34 work is present in the working tree. Run git status and git branch --show-current and confirm. If not, stop.

P0-01 Commit and push I-25..I-34 (approved by the user, including the push).
1. Inspect git status and git diff --stat. The tree has about 26 staged deletions of old screenshot baselines under delora-dashboard/e2e/__screenshots__, about 164 modified files and about 145 untracked files.
2. Secret scan before anything is staged: search the changed and untracked files for private keys, API tokens, passwords, JWTs and .env contents (grep for BEGIN PRIVATE KEY, api_key, secret, password=, token=, 0x followed by 64 hex characters). Confirm .env and backups/ are untracked and ignored. Report any hit and stop if one is real.
3. Do NOT commit these: the untracked .zap/ directory (add it to .gitignore) and DeLoRA_Shield_Complete_Chat.pdf (leave it untracked, do not delete it, tell the user it exists and may contain private conversation content).
4. Confirm the 26 deleted screenshot baselines are replaced by the new files in delora-dashboard/e2e/__screenshots__ (names like audit-1440x900-chromium-linux.png). Report the mapping; do not guess.
5. Run make lint, make typecheck, make test, make docs-check, make dashboard-lint, make dashboard-test and make api-types-check. All must pass before committing. A known timing test (test_i14_endpoints_fast_when_warm, test_endpoints_under_100ms) may flake under load; rerun it alone before calling it a failure.
6. Commit in logical groups using explicit paths: (a) accounts, sessions and roles (delora-api auth, db migration 0003, admin_cli, tests); (b) operations: metrics, health, backup, logging, worker graceful shutdown, deploy/observability; (c) Studio, lab queue, comparisons (I-27..I-32 code and tests); (d) client, engine and common changes; (e) dashboard source, fixtures, e2e and screenshots; (f) docs, ADR-013..016, runbook, CHANGELOG, Makefile, .env.example, CI changes, SECURITY.md. Conventional commit messages; each ends with the attribution trailer.
7. Push with git push -u origin feat/production-v1. Do not open a pull request (gh is not installed), do not create a tag, do not force-push. Give the user the Actions page URL derived from git remote get-url origin and tell them to watch the CI run; summarise any failing job from local reproduction if possible.

P0-02 Docker (user action). Docker needs sudo, which you do not have. Run docker --version and docker compose version. If missing, write a short numbered install note for the user (official Docker Engine apt repository steps and adding the user to the docker group) in your final report and move on. Do not block the other WPs.

P0-03 Requirements, roadmap and ADR stubs.
1. docs/requirements/REQUIREMENTS.md: add FR-14 (attack attribution: the firewall reports a suspected attack type, coordination and first-flagged round for each flagged client without changing verdicts; acceptance: confusion matrix with intervals on held-out seeds; milestone M3 completion) and FR-15 (deployable service: one command starts the stack, CI proves it, an outside person installs it; milestone M6). Add rows to the 40% traceability table (not in 40%: FR-14 is Tier 1 evidence in the plan but not an approved 40% item) and bump the version.
2. docs/process/ROADMAP.md: link the plan, add increments for the new WPs under the right milestones, keep the existing statuses honest.
3. Create ADR-017 (attack attribution, plan section 3.2), ADR-018 (federated causal-LM lab: rank classification, no frozen head, replay import, plan section 3.1), ADR-019 (Stage 2 temporal memory, FR-7, including the open design question of probation for the founding cohort in round 1) and ADR-020 (bridge, chain read model and contract changes, plan sections 3.3 and 3.4) from docs/architecture/adr/ADR-000-template.md, all with status proposed, a Changelog section each, and the context, decision, consequences and alternatives filled from the plan. Link them from docs/README.md and bump its version.

P0-04 Pre-registration protocol.
1. Create docs/results/prereg/ with TEMPLATE.md (id, hypothesis, configurations, development seeds, held-out seeds, metrics, pass and fail criteria, analysis plan, hardware, date, status).
2. Read the results generator (delora_lab/report.py and how RESULTS.md is built). Add a guard: any new headline section must reference a pre-registration id that exists as a file under docs/results/prereg/ and is dated before the manifest it reports; otherwise the generator fails with a clear message. Existing sections are grandfathered through an explicit legacy id list in code so make report still reproduces the current RESULTS.md byte for byte.
3. Tests: the guard fails without an id, passes with one, and the grandfathered output is unchanged. Update ADR-008 with a Changelog entry describing the extension.

ACCEPTANCE (gate P0): clean git status apart from the two excluded items; branch pushed; CI started; ADR-017..020 exist as proposed and docs-check passes; make report output unchanged; the guard test exists.
REPORT as in the Common header, plus: the list of commits made, the secret-scan result, the screenshot mapping, and the Docker status.
```

## P1a. Real-LLM code path, Tier 1 (agent-executable)

```text
Follow the Common header in docs/process/PROMPT_PACK.md section 0 (read it first).

TASK: plan phase P1, WPs P1-02, P1-03, P1-04, P1-05, P1-06, P1-07, P1-09. Do not run any TinyLlama training: this machine has no CUDA. Test every path on the registry model llama-tiny (hf-internal-testing/tiny-random-LlamaForCausalLM, random weights, CPU).

PRECONDITION: gate P0 passed (branch pushed, ADR-017..020 exist as proposed, prereg guard in place). Otherwise stop. First set ADR-018 to the content you are about to implement; if the design must change, edit the ADR first and say so.

READ FIRST: docs/architecture/adr/ADR-009-frozen-head.md, ADR-012-label-skew-projection.md, ADR-004-safetensors-only.md, ADR-006; delora-common/src/delora_common/registry.py, textdata.py, evaluation_ml.py, manifest.py, artifacts.py, config.py; delora-client/src/delora_client/simulation/round.py (SimContext, simulate_round, simulate_rounds), training/{lora_trainer,causal_lm,global_model,reference,delta}.py, attacks/*.py; delora-engine/src/delora_engine/evaluation/{global_eval,detection}.py; delora-api/src/delora_api/admin_cli.py and capabilities.py; delora-lab/src/delora_lab/runner.py. Note: global_model.py raises NotImplementedError for anything except DistilBERT sequence classification; the causal-LM path today trains one adapter on an Alpaca prompt (causal_lm.py).

P1-02 Prompt builder and label words (Waqar). In delora_common/textdata.py add a classification prompt builder for AG News (an instruction, the article text, and an answer cue) and label words from the dataset's label names. Add a function that returns the first-token ids of the label words for a tokenizer and asserts they are distinct; if they are not distinct for a tokenizer, fall back to comparing full-sequence log-probabilities and record which mode is used in the manifest. The prompt builder must run after attacks' poison_data so a trigger inserted into the text appears in the prompt. Tests on llama-tiny.

P1-03 Causal-LM federated path. Add a causal-LM branch in simulate_round and the training package, selected by ModelSpec.task, without touching the DistilBERT branch: (a) a global adapter initialiser (standard LoRA init, deterministic from the seed) with no frozen head, so ADR-009 is not used for causal-LM; (b) per-client training with train_causal_lora on prompt plus label word, computing the loss only on the label tokens (mask the prompt); fp32 LoRA on CPU for tests, 4-bit QLoRA when device is cuda; (c) deltas saved as safetensors by the existing artifact code with only q_proj and v_proj tensors (FR-2); (d) aggregation by the existing aggregator code. Add a golden test proving DistilBERT outputs are unchanged and an end-to-end simulate_round test on llama-tiny with 4 clients, 1 attacker and 2 rounds.

P1-04 Class references. Generalise training/reference.py ensure_class_references and reference_key to the causal-LM: one clean-data reference adapter per label word, trained on the coordinator's root samples (root_indices), cached by the same key scheme. Test on llama-tiny that references are deterministic for a seed and distinct per class.

P1-05 Evaluation. Implement rank-classification evaluation: for each prompt, compare next-token logits (or sequence log-probabilities in the fallback mode) over the label words. Return the same metric keys as the DistilBERT evaluator so downstream code is unchanged: clean accuracy, attack success on the triggered split (reuse triggered_eval_split semantics: non-target-class prompts with the trigger), target-class rate without the trigger (false trigger rate), and held-out loss. Tests on llama-tiny with a planted trigger that a briefly trained adapter can learn; assert the metrics are in range and the function is deterministic.

P1-06 Attacks on the causal-LM. Verify backdoor (poison_data), noise and sign-flip (post_process) work on the causal-LM path and on its tensors. Change only the prompt step if necessary. Extend delora-client/tests/test_attacks.py with llama-tiny cases: backdoor raises attack success after training on poisoned data, noise changes norm as configured, sign-flip negates the delta exactly.

P1-07 GPU entry point and guards. Make python -m delora_lab (or the existing runner CLI, read it first) run a configured federated experiment with device cuda, writing the standard run folder and a per-round checkpoint so an interrupted run resumes at the last completed round. Config validation: model tinyllama with device cpu is rejected with a clear Problem response in the Lab and Studio create endpoints (422, stable code) and the capabilities catalogue marks tinyllama as available only for imported runs on hosts without CUDA. Tests for the rejection and the resume.

P1-09 Run bundle import (Shahbaz). Add delora-admin import-run BUNDLE.zip in delora-api/src/delora_api/admin_cli.py. Safe extraction: reject absolute paths, parent-directory segments, symlinks and hardlinks (check external_attr), an unexpected top-level layout, any file extension outside an allowlist (json, jsonl, csv, md, txt, png, safetensors), more files or bytes than configured limits (settings, with defaults documented), and any adapter that is not a safetensors file (ADR-004). Validate the manifest and the sha256 of every file it lists; refuse on mismatch. The import is idempotent (same bundle twice changes nothing) and records source=imported in the run metadata. Expose source in the run summary the API returns (additive; regenerate openapi.json and schema.d.ts) and show a Replay tag in the console next to imported runs, built like components/shared/SimulatedTag.tsx. Tests: zip-slip, symlink, oversize, bad hash, duplicate import, unsupported file type, success path; a Vitest test for the tag.

CONSTRAINTS: no change to firewall stages, thresholds or verdicts; DistilBERT behaviour byte-identical; no hardcoded numbers in the dashboard; no secrets.

ACCEPTANCE (part of gate P1): simulate_round on llama-tiny runs on CPU in the test suite; all existing tests and goldens pass; import-run passes its security tests; make lint, typecheck, test, docs-check, openapi, api-types-check, dashboard-lint and dashboard-test pass. Update ADR-018 with the final decisions and docs (INTERFACES.md, API.md, CONFIGURATION.md as needed).
REPORT as in the Common header, plus the exact label-word mode chosen and any assumption about TinyLlama's tokenizer that could not be checked offline.
```

## P1b. Colab hand-off and TinyLlama runs, Tier 1 (agent plus user)

```text
Follow the Common header in docs/process/PROMPT_PACK.md section 0 (read it first).

TASK: plan phase P1, WPs P1-01, P1-08, P1-11. The agent prepares everything; the USER runs the notebooks on a free Colab or Kaggle T4 and returns files. You cannot run GPU code.

PRECONDITION: P1a is done and committed or at least passing, and python -m delora_lab resumes from a checkpoint. If not, stop.

AGENT STEPS (before the user runs anything)
1. P1-01 instrumentation. Edit notebooks/colab_qlora_tinyllama.ipynb so it writes a JSON file (seconds per optimisation step averaged over a stated number of steps, peak GPU memory, adapter size in bytes, library versions, GPU name, wall time) and a manifest through delora_common.manifest, and runs Stage 0 with policies/tinyllama.yaml on the saved adapter. Keep the notebook cell structure and the GPU fail-fast cell. Update docs/process/COLAB.md with an exact user checklist: which runtime, which cells, which files to download and where to put them.
2. P1-08 notebook. Create notebooks/colab_federated_tinyllama.ipynb: GPU check; clone this repository at a pinned commit SHA (a variable the user sets); install the delora-client gpu extra (read pyproject for the real extra name); mount Drive; run the federated experiment with the P1a CLI using a config file; copy the run folder and a checkpoint to Drive after every round; resume from Drive if the session was interrupted; zip the run folder at the end with a manifest listing sha256 of every file; print the bundle path. Provide the config files in configs/ (one for the clean calibration rounds, one for the attack set). Cohort size, steps per client and rounds are PLACEHOLDERS to be filled from the P1-01 measurement; do not guess them.
3. P1-11 pre-registration. Write docs/results/prereg/<id>.md for the TinyLlama attack run before any attack run exists: hypothesis (the firewall flags the backdoor ring), configuration (backdoor, ratio 0.4, the attacker set, the trigger and target label), seeds (development and held-out, disjoint, at least 3 held-out), metrics (clean accuracy, attack success with and without trigger, per-round recall and false-positive rate, Stage 1 time), pass and fail criteria (reuse the existing recall criterion of at least 80 percent where it applies; state anything new explicitly), hardware fields to be filled from P1-01. Leave the sizes as fields to fill after P1-01, and ask the user to confirm the filled prereg before the attack run.

USER STEPS (stop here and hand over; list them clearly in your report)
U1. Run the P1-01 notebook on a T4 and send back the JSON and manifest.
U2. After the agent fills the sizes and the user confirms the prereg, run the federated notebook for the clean calibration rounds and then the attack set, and send back the bundle zip files.

AGENT STEPS (after the files return, in a second session or the same one if the user pastes the paths)
4. Fill the sizes from the measured step time and agree the prereg with the user; record the measurement in COLAB.md.
5. Run delora-admin import-run on each bundle; verify the run appears in the API and console with the Replay tag; check the verdict tables and manifests.
6. Run the generator for the new section under the pre-registration id: hardware, duration, failures, per-round tables. If the run did not finish or criteria are not met, report exactly that.

ACCEPTANCE (gate P1): TinyLlama adapter measured on a T4 with a manifest; a federated TinyLlama run with attackers imported and replayed in the console; results generated under a pre-registration id; failures reported.
REPORT as in the Common header, plus: the measured step time and memory, the chosen cohort and round counts with the reason, and the exact commands and files the user must run and return.
```

## P1c. Behaviour probe, Tier 2

```text
Follow the Common header in docs/process/PROMPT_PACK.md section 0 (read it first).

TASK: plan WP P1-10, a worker job named probe plus a console panel. Uses llama-tiny in tests.

PRECONDITION: P1a done (causal-LM path and import-run exist).

READ FIRST: docs/architecture/adr/ADR-013-db-job-queue.md, delora-worker/src/delora_worker/{worker,lab,studio}.py (default_handlers, JobContext), delora-api/src/delora_api/db/queue.py and lab/manager.py, auth/roles.py (the ROUTES table and the test that fails on unclassified routes), the dashboard LabPage and Studio session page for style.

BUILD
1. Job kind probe: input is a run id and a round (or the final global adapter) and a fixed prompt set stored in configuration (a small set of triggered and clean prompts per label; the trigger and target come from the run's attack settings, never typed by the user). The handler loads the base model and the adapter, answers each prompt with greedy decoding and a small maximum token count, and stores a JSON result (prompt, response, whether the target label word appeared, latency, device). Use the job queue slot rules so a probe never starves lab jobs; honour the stop event.
2. API: POST to enqueue (Operator or Admin role; add to the ROUTES table), GET result, response models declared, OpenAPI and types regenerated. A probe on a host without CUDA for tinyllama is allowed but marked slow; reject models the host cannot load with a clear Problem response.
3. Console: a Probe panel on the run page showing the prompts, responses, and a clear label when the run is a replay. No hardcoded numbers; fixtures from the real API.
4. Tests: handler on llama-tiny (deterministic output shape), queue behaviour, role table, Vitest and a Playwright flow.
5. Latency: ask the user to run one probe on the laptop for TinyLlama if the weights are available offline; record the measured latency in docs, never an estimate.

ACCEPTANCE: probe runs end to end on llama-tiny in tests; roles enforced; docs and ADR-018 updated; checks pass.
REPORT as in the Common header.
```

## P2a. Detection engine and attribution, Tier 1

```text
Follow the Common header in docs/process/PROMPT_PACK.md section 0 (read it first).

TASK: plan phase P2, WPs P2-01, P2-03, P2-04. All three change firewall code. The user approved them. Each needs its ADR content final and a pre-registration filed BEFORE code, and each must leave existing verdicts byte-identical when the new feature is disabled.

PRECONDITION: gate P1 passed (or at least P1a done: the causal-LM path exists, so attribution can be tested on llama-tiny). Confirm ADR-017 is proposed.

READ FIRST: ADR-003, ADR-006, ADR-010, ADR-012; delora-engine/src/delora_engine/firewall/{stage0_validate,stage1_spectral,stage2_temporal,pipeline,round_result,verdicts}.py; delora-common/src/delora_common/policy.py and policies/default.yaml; delora-engine/tests (golden folder, test_stage1*.py); docs/results/RESULTS.md E-4 and E-2 sections; delora-lab/src/delora_lab/scaling.py.

P2-01 Exact spectrum without forming the product (Shahbaz).
1. Profile first. Run the E-4 setup (make e4) and find where the 4 to 19 seconds go. Do not assume. Two facts to check in the code: (a) the client Gram of products can be computed from r by r cross-products, <B_i A_i, B_j A_j>_F = trace((B_i^T B_j)(A_j A_i^T)) per layer, summed with the scale; see whether product_gram already does this; (b) the median-centred variant (product_median_centred_gram) may need real products because a coordinate-wise median is not a function of the factors, which may be the cost. Report the breakdown.
2. Implement the cheapest exact method for each need and keep the dense path as the reference: the Gram from cross-products; and for per-client singular values (needed by attribution) thin QR of B and of A^T, then the singular values of the r by r matrix R_B R_A^T, because Q_B and Q_A have orthonormal columns. If the median-centred variant needs dense products, say so and measure it.
3. Tests: match the dense path to a tolerance across ranks (1, 4, 8, 16), shapes (including 2048 by 256 like the TinyLlama v_proj) and random seeds; one test on a rank-deficient case.
4. Pre-register and run E-4 again (make e4) through the generator. Report NFR-1 (2 seconds for 20 clients) as met or not met with the measured time. If the new path is not used by default for the rule, say which rule variants use it.

P2-03 Norm bound and reference alignment (Shahbaz).
1. Update ADR-010/012 follow-up as a new ADR section or ADR-021 if the decision is large: a norm-bound check (robust z-score of the update norm against the cohort median and MAD) and a reference-alignment score (cosine of the client's update to the span or mean of the coordinator's class references, and to the cohort trimmed mean) used for QUARANTINE with a reason string. The norm bound must not produce REJECT (REJECT means invalid artifact). Both are policy fields, disabled by default so existing verdicts do not change; bump the policy version and hash handling (ADR-007).
2. Thresholds come from null calibration on honest rounds (as E-1), never invented. Add a calibration entry point in delora_lab/calibrate.py and record the method in the policy file.
3. Pre-registration: hypotheses (noise and sign-flip recall rise from 0; honest FPR does not rise beyond a stated bound), development and held-out seeds, ratios 0.2, 0.4, 0.6, alpha values as in the existing E-2 setup.
4. Tests: golden verdicts unchanged with the feature disabled; sign-flip and noise fixtures flagged with it enabled; honest skewed clients are not flagged on the existing honest fixtures.

P2-04 Attack attribution (Shahbaz).
1. Implement plan section 3.2 in a new delora-engine/src/delora_engine/firewall/attribution.py. Inputs: the same client matrix, scores and coordinator references Stage 1 already holds, plus the per-client singular values from P2-01. Output: the attribution dictionary exactly as specified (schema 1; payload, coordination with ring id and size, first_flagged_round, top layers with shares, confidence, features) written into VerdictRecord.extra["attribution"] by the existing record builder in verdicts.py. Computed only for clients flagged QUARANTINE or BLOCK.
2. Rules are written as hypotheses in the ADR first: sign_flip_like (cosine to the reference direction and to the cohort trimmed mean is strongly negative at a normal norm), noise_like (norm inflated or effective rank near full with cosine near zero), backdoor_like (low effective rank, high projected peer score and class energy concentrated on one class reference), unknown otherwise; coordination ring from a cluster of near-identical updates (pairwise cosine cluster) of size at least 2, else lone. Thresholds are fitted on development seeds only, then frozen, then scored on held-out seeds in P2b. Do not set numeric thresholds from intuition; derive them by a documented procedure and store them in the policy.
3. Guarantees tested explicitly: verdicts and scores are byte-identical with attribution on and off (compare records with extra removed); attribution never reads ground truth (extend the existing AST import test so the engine still imports no client or label code); output is deterministic.
4. Unit tests per feature and per rule on synthetic adapters built with the real attacks (noise, sign-flip, backdoor-like collinear updates) and on honest skewed fixtures; the schema is documented in docs/architecture/INTERFACES.md; set ADR-017 to accepted with the final rules.

CONSTRAINTS: additive only; policy changes are versioned; no change to existing verdict meanings; no result is quoted without a manifest.

ACCEPTANCE: gate P2 items for P2-01, P2-03, P2-04 as in the plan: tests match the dense path; pre-registered recall and false-positive numbers for noise and sign-flip with honest FPR reported; attribution unit tests pass with verdict invariance; all checks pass.
REPORT as in the Common header, plus: the E-4 profile breakdown, whether NFR-1 is met, and the unresolved cases where attribution returns unknown.
```

## P2b. Evaluation, calibration, v3 protocol, Tier 1 (agent plus user)

```text
Follow the Common header in docs/process/PROMPT_PACK.md section 0 (read it first).

TASK: plan phase P2, WPs P2-05, P2-06, P2-07, P2-11. Long runs: the laptop has no CUDA; TinyLlama runs are executed by the USER on a T4; DistilBERT v3 runs are CPU runs that can take hours, so time one run first.

PRECONDITION: P2a done (attribution exists and is frozen on development seeds only) and P1b done (TinyLlama honest rounds imported). Confirm ADR-017 is accepted.

READ FIRST: docs/results/prereg/TEMPLATE.md, ADR-008, docs/results/RESULTS.md (E-1, E-2, E-3 methods), delora-engine/src/delora_engine/evaluation/{detection,global_eval}.py, delora-lab/src/delora_lab/{runner,calibrate,report}.py, Makefile targets (holdout, e1, e2, e3, report).

P2-05 Attribution evaluation (Waqar).
1. New delora_engine/evaluation/stats.py: Wilson interval for proportions and a percentile bootstrap (fixed seed, at least 10000 resamples) for means and AUROC, with unit tests against known values.
2. New delora_engine/evaluation/attribution.py: read ground truth only here via the existing label loader (ADR-006); map attack names to payload classes (backdoor to backdoor_like, noise to noise_like, sign_flip to sign_flip_like, honest to none); build the confusion matrix over honest, backdoor, noise, sign-flip and unknown; per-class precision and recall with Wilson intervals; ring-versus-lone accuracy against the true colluding group; time to first flag. Unknown is reported as its own column, never silently dropped.
3. Pre-register the attribution evaluation: development seeds used for fitting in P2a, disjoint held-out seeds, ratios 0.2, 0.4, 0.6, attacks backdoor, noise, sign-flip, alphas as in E-2. Run the held-out scoring once after the rules are frozen. Publish the matrix even if poor.

P2-06 TinyLlama calibration (agent prepares, USER runs).
1. Prepare a config and a pre-registration for the null calibration on honest TinyLlama rounds (as E-1) and for held-out attack runs at the reduced size from the P1-01 measurement; extend delora_lab/calibrate.py so it writes policies/tinyllama.yaml with the calibration method recorded.
2. USER STEP: run the calibration and attack notebooks on a T4 and return the bundles. Stop and hand over with exact instructions.
3. After the return: import, calibrate, write the calibrated policy version, run the held-out scoring, generate the E-2 style table for TinyLlama.

P2-07 DistilBERT v3 protocol.
1. Time one configuration end to end (rounds, seeds) with the real code and report the time. Choose rounds (more than 3) and seeds (at least 5) so the total fits; if it does not fit on this laptop, split the work and say which part needs Colab or Kaggle CPU or GPU time.
2. Pre-register first, then run in the background as a monitored task, writing manifests. Produce per-round curves and intervals for every headline number.

P2-11 Reports and targets.
Add generator sections for attribution, TinyLlama results and the v3 protocol; add Makefile targets attribution and llm-run (document in CONFIGURATION.md and README); make report must reproduce every number from the manifests. Update docs/results/RESULTS.md only through the generator.

CONSTRAINTS: held-out data is scored once per frozen configuration; no retuning; criteria not met are reported as not met; failed or unfinished runs are published.

ACCEPTANCE (gate P2, the 40 percent checkpoint): attribution confusion matrix with intervals on held-out seeds; TinyLlama calibrated policy and a held-out table; DistilBERT v3 with intervals; make report reproduces everything; checks pass.
REPORT as in the Common header, plus: seeds and rounds used, run durations and hardware, every unmet criterion, and the exact files the user must return from Colab.
```

## P2c. Sketch, baselines, aggregation audit, ablation, Tier 2

```text
Follow the Common header in docs/process/PROMPT_PACK.md section 0 (read it first).

TASK: plan phase P2, WPs P2-02, P2-08, P2-09, P2-10.

PRECONDITION: P2a and P2b done.

READ FIRST: ADR-015, delora-engine/src/delora_engine/aggregation/{base,fedavg,robust,planned}.py, delora-api/src/delora_api/capabilities.py (aggregator catalogue), delora-lab runner comparison code, docs/process/RELATED_WORK.md, docs/results/RESULTS.md (V-1).

P2-02 Random-projection sketch (Shahbaz). Implement a seeded Gaussian or sparse random projection of the client matrix for very large adapters, as an optional representation beside the exact path. Test: pairwise cosine distortion on TinyLlama-size synthetic adapters (1,126,400 parameters at rank 8) is within the bound you derive from the Johnson-Lindenstrauss lemma for the chosen dimension, and report the measured distortion. State where it is used (large adapters only) and keep exact as the default.

P2-08 Baselines (Waqar). Replace the stubs in aggregation/planned.py and remove the stubs once implemented: (a) Multi-Krum per Blanchard et al., NeurIPS 2017 (select m updates with the smallest sum of squared distances to the n-f-2 nearest neighbours, average them); (b) FoolsGold per Fung, Yoon and Beschastnikh, RAID 2020 (arXiv 1808.04866): cosine similarity of historical update aggregates keyed by client_id, pardoning, logit-scaled weights; (c) FLTrust per Cao et al., NDSS 2021: trust score as ReLU of cosine to the server update, norm normalisation to the server update's norm. FLTrust needs a root update: use the coordinator's clean-data reference update already computed for ADR-012 (document this adaptation in the docstring and in ADR-015, because FLTrust's original server update is a gradient on a root dataset). Register them as comparison arms in the ADR-015 harness and the capabilities catalogue. Known-answer tests for each (a case where the answer is hand-computable, plus one where Sybils are identical and FoolsGold must down-weight them). Pre-register and run the comparison at ratios 0.2, 0.4, 0.6 on identical partitions and seeds as the firewall; publish attack success, clean accuracy, recall and false-positive rate. Do not claim superiority beyond what the table shows.

P2-09 Aggregation audit and product arm (Waqar). Measure the factor-averaging error on honest adapters: compare mean(B_i) mean(A_i) with mean(B_i A_i) as relative Frobenius error, per layer and overall, on the DistilBERT runs and on llama-tiny; record the result in ADR-015. Add an arm named product_mean_svd (mean of the products, truncated to rank r by SVD, split back into factors). Do not call it FedEx-LoRA, because FedEx-LoRA folds the residual into the frozen weights, which this lab does not do; say so in the docstring. Compare with and without the firewall in the harness and report clean accuracy and aggregation time.

P2-10 Ablation (Shahbaz). Pre-register and run an ablation of each score (peer, projected peer, spectral, norm bound, reference alignment) on the E-2 held-out setup: recall and false-positive rate with each score removed. Publish the table.

ACCEPTANCE: comparison table at 20, 40, 60 percent on identical partitions and seeds; audit finding in ADR-015; ablation table; known-answer tests pass; checks pass.
REPORT as in the Common header.
```

## P3a. Stage 2, probation, in-the-loop merge, Tier 2

```text
Follow the Common header in docs/process/PROMPT_PACK.md section 0 (read it first).

TASK: plan phase P3, WPs P3-01, P3-02, P3-03, P3-06. This implements FR-7 and FR-8 and finally makes BLOCK possible. [LOCK] items: ADR-019 must be final and a pre-registration filed before code.

PRECONDITION: gate P2 passed. Confirm ADR-019 is proposed.

READ FIRST: ADR-005, ADR-010, ADR-012, delora-engine/src/delora_engine/firewall/stage2_temporal.py (the docstring is the spec) and pipeline.py (how history is passed), delora-engine/src/delora_engine/audit/log.py, delora-client/src/delora_client/simulation/{round,roster}.py, the Studio session code in delora-api/src/delora_api/studio and delora-worker/src/delora_worker/studio.py, docs/results/RESULTS.md.

DESIGN QUESTIONS TO RESOLVE IN ADR-019 BEFORE CODE (decide and record; surface any that change the plan to the user)
1. Which vector persists: the unit direction of the client's update in the representation Stage 1 uses, or the label-skew-projected residual (ADR-012). Prefer the residual so honest label skew does not look persistent; justify with a test.
2. Probation: if every new identity is quarantined for k rounds, round 1 (all clients new) would quarantine everyone. Define the founding cohort (the roster present in the first round) as exempt, and treat only identities that appear later as new. State this rule in the ADR.
3. Where history lives: per run state keyed by client_id, persisted in the run folder (and the Studio session record), loaded at the start of each round, never keyed by list position (A6).
4. Parameters beta, k and the persistence threshold are policy fields calibrated on honest rounds with a documented procedure; no invented values.

BUILD
P3-01 Implement Stage 2 per the docstring: H_i(t) = beta H_i(t-1) + (1 - beta) x_i(t); a client is BLOCK only when Stage 1 quarantined it this round (spectral or projected-peer spike) AND cos(H_i(t-1), x_i(t)) exceeds the persistence threshold for k consecutive rounds; otherwise the Stage 1 decision stands. Set IMPLEMENTED = True so capabilities report it. Verdict records carry the Stage 2 reasons and the persistence counters. Existing behaviour with Stage 2 disabled stays byte-identical.
P3-02 Probation for identities that join after the founding cohort (rule from ADR-019). Test: a fresh client_id cannot shed a blocked history, and a founding honest client is not penalised.
P3-03 Firewall-in-the-loop merge (FR-8): trimmed-mean over ALLOW updates only, QUARANTINE and BLOCK excluded, in the round simulator, the lab and the Studio rounds; compare with the baseline arm.
P3-06 Attribution with persistence: first_flagged_round from history, ring membership across rounds, console reason strings for Stage 2 (additive).

TESTS: unit tests for the momentum recurrence on a hand-computed sequence; the BLOCK condition needs both parts; probation; history reload after a restart; determinism; golden verdicts with Stage 2 disabled; an end-to-end multi-round test on synthetic adapters where a persistent ring is blocked by round k and a one-round honest outlier is not.

ACCEPTANCE: BLOCK appears in a pre-registered multi-round run (the evaluation itself is P3b); checks pass; ADR-019 accepted with final parameters procedure; docs (INTERFACES.md, API.md, UI_GUIDE.md) updated.
REPORT as in the Common header, plus the resolved design questions.
```

## P3b. Adaptive attacker and Stage 2 evaluation, Tier 2

```text
Follow the Common header in docs/process/PROMPT_PACK.md section 0 (read it first).

TASK: plan phase P3, WPs P3-04 and P3-05. [LOCK] for the adaptive attacker: document the threat model and the pre-registration before code.

PRECONDITION: P3a done (Stage 2 and BLOCK exist).

READ FIRST: delora-client/src/delora_client/attacks/{base,adaptive,backdoor,noise}.py, delora-common/src/delora_common/config.py (AttackSettings), delora-api/src/delora_api/capabilities.py (attack catalogue), docs/requirements/THREAT_MODEL.md, the Shejwalkar et al. pitfalls paper (arXiv 2108.10241) checklist.

P3-04 Adaptive attacker. Replace the placeholder (it raises today). Threat model: a white-box attacker who knows the pipeline (Stage 0 to 2, the policy structure, the thresholds) but not honest clients' data. Parameters added to AttackSettings (additive, with defaults that keep current behaviour): a budget, and four tactics that can be combined: (a) decorrelation: project the poisoned update off the ring's mean direction and add per-client noise orthogonal to it until pairwise cosine reaches a target; (b) norm matching to an estimate of the cohort median; (c) spreading: attack only in some rounds or at a reduced strength; (d) sleepers: identities behave honestly for s rounds, then attack. The budget bounds how far the malicious update may move from an honest-looking update, in relative norm. Mark the attack implemented and expose its parameters in the capabilities catalogue and the Studio scenario builder (additive fields, schema regenerated).
Tests: with zero budget it equals the plain attack; with the tactics enabled the ring's pairwise cosine falls toward the target; norm matching holds; sleepers are honest until round s.

P3-05 Pre-registered evaluation. Hypotheses: Stage 2 blocks persistent rings; adaptive tactics reduce recall in a measurable way as the budget grows. Seeds: development and held-out. Metrics: time to first BLOCK, honest false-BLOCK rate with a Wilson interval, recall at ratios 0.2, 0.4, 0.6, attack success versus budget for each tactic, attribution accuracy for adaptive attackers. Compare with the baselines from P2c where they apply. Time one run first and size the matrix to fit; heavy parts go to Colab or Kaggle and are handed to the user with exact instructions. Publish all results, including those where the adaptive attacker wins.

ACCEPTANCE: BLOCK issued in pre-registered runs with a measured honest false-BLOCK rate and interval; attack success versus budget reported; checks pass.
REPORT as in the Common header, plus residual risks the results expose.
```

## P4. Contracts, Tier 2

```text
Follow the Common header in docs/process/PROMPT_PACK.md section 0 (read it first).

TASK: plan phase P4, WPs P4-01 to P4-07. You act as a senior smart-contract engineer. The contracts are an unreviewed prototype with 3 tests. ADR-020 (contract part) must be final before code.

PRECONDITION: the contracts do not need gate P3 to be built, but the design settles only BLOCK clients, which exist only after Stage 2, so confirm ADR-019 is at least proposed and ADR-020 is drafted. Foundry is at $HOME/.foundry/bin (forge, anvil).

READ FIRST: every file in delora-contracts/src, script, test; foundry.toml; docs/architecture/AUDIT_FINDINGS.md (A5, A7, A11); docs/requirements/REQUIREMENTS.md FR-9, FR-10, NFR-4; the plan section 3.4. Known defects: commitment lacks chainId and uses encodePacked with a string (FR-9 and A7 require abi.encode(roundId, sender, chainId, artifactHash, salt)); proposeAnomalyReport reverts with an empty malicious list; the reporter supplies honestNodes that receive 50 percent of slashed stake (checked only for revealed, not for duplicates or overlap with the malicious list); resolveAppeal is onlyOwner; payout loops are unbounded and executeSlash runs once per attacker so cost is attackers times honest; cache/fuzz/failures records a failure for a test that no longer exists. Redistribution credits internal vault balances (no external transfer), so it is already pull-style.

P4-01 Specification first. Write docs/architecture/CONTRACTS.md: trust model (who can do what: owner or timelock, reporter, arbiter, clients, anyone), the round and report state machines, invariants, what is provable on-chain versus what is a statistical judgement, parameters, and events. Finalise ADR-020 (contract part).
P4-02 Commitment. Use keccak256(abi.encode(roundId, sender, block.chainid, payloadHash, salt)); keep modelVersion in round info; update computeExpectedCommitment, tests and docs. Add a test that a commitment valid on one chain id fails on another (vm.chainId).
P4-03 Report and slash. Add a per-round participant cap (deploy-time constant) enforced in submitCommitment so loops are bounded. Change proposeAnomalyReport to (roundId, metricsHash, maliciousNodes, aggregatedCID): remove honestNodes; reject duplicates, empty lists and non-revealed nodes. Compute the honest set at execution as revealed minus flagged. Pool the confiscated stake across all attackers first, then credit the honest set in a single pass, with burn rounding dust to the burn address so nothing is stranded. Clean rounds are finalised by the owner through finalizeRound (guard against double finalisation); document that empty reports are not accepted. Add a gas test at the participant cap.
P4-04 Roles and timing. Add an arbiter role separate from owner; resolveAppeal is onlyArbiter; add an appeal deadline: if the arbiter has not resolved by the deadline the report is cancelled (safety over liveness, to avoid a false slash; record the rationale in the ADR, including the griefing trade-off and an optional appeal bond as a rejected alternative or a follow-up). Parameter setters (dispute window, reporter, arbiter) are owned by an OpenZeppelin TimelockController in non-local deployments; local deployments keep an EOA owner. Check the installed OpenZeppelin version first (the contracts use Ownable(msg.sender), the v5 style) and use its TimelockController.
P4-05 Tests. (a) a test for every custom error and require; (b) the conservation fuzz test: random numbers of attackers and honest nodes and random stakes, assert burned plus redistributed equals confiscated stake exactly, no stranded wei; reproduce the stale cached failure if you can and explain it before deleting cache/fuzz/failures; (c) invariant tests with a handler contract: total staked never exceeds the vault's token balance, a slashed address cannot withdraw, a round cannot be executed twice; (d) reentrancy attempt through a malicious token or receiver; (e) role tests for owner, reporter, arbiter and timelock; (f) appeal deadline paths; (g) set fuzz and invariant run counts in foundry.toml and record them.
P4-06 Static analysis and coverage. Run forge coverage, forge test --gas-report and Slither (install slither-analyzer into a temporary virtual environment outside the project dependencies). Fix or document every finding in CONTRACTS.md with a reason; no finding is ignored silently. Run forge fmt.
P4-07 Deployment. DeployLocal.s.sol and DeployArbitrumSepolia.s.sol write deployments/<chainId>.json (addresses, constructor parameters, block number); the API setting DELORA_API_CHAIN_CONTRACTS can be built from it (document); the Sepolia script deploys the timelock and transfers ownership with a configurable delay; private keys come from the environment or a keystore, never from the repository. Close A5, A7 and A11 in AUDIT_FINDINGS.md with evidence. Add a CI job contracts (forge build, forge test, forge fmt --check, Slither) to .github/workflows/ci.yml.

CONSTRAINTS: stay within FR-9 and FR-10 (100 percent confiscation, 50 percent burn and 50 percent redistribution, optimistic challenge window); do not add features that are not in the plan; the token is a valueless testnet token and the contracts are not audited, and the docs must say so.

ACCEPTANCE (gate P4): forge test, fuzz and invariants green; coverage and gas reported; no unexplained Slither finding; the deploy script runs from a clean checkout on Anvil and writes the addresses file; A5, A7, A11 closed; CI job added.
REPORT as in the Common header, plus coverage and gas numbers, every Slither finding with its disposition, and any further defects you found.
```

## P5a. Bridge, Tier 2

```text
Follow the Common header in docs/process/PROMPT_PACK.md section 0 (read it first).

TASK: plan phase P5, WPs P5-01 to P5-06 and P5-13: the delora-bridge process (Web3.py, FR-11). You act as a senior blockchain engineer. The API and engine must stay keyless and RPC-free; only this process holds keys.

PRECONDITION: gates P3 and P4 passed (BLOCK exists; contracts hardened; deployments/<chainId>.json written by the deploy scripts). ADR-020 (bridge part) is final before code.

READ FIRST: plan section 3.3 (round flow, data model), docs/architecture/CONTRACTS.md, delora-contracts/src and out/ ABIs (forge build), delora-api/src/delora_api/{db/models,db/migrate,db/migrations,readers,settings}.py, delora-worker/src/delora_worker (the worker pattern, graceful shutdown, log_context), delora-common/src/delora_common/logging_utils.py (secret redaction), delora-engine audit log format, docs/architecture/adr/ADR-013.

P5-01 Scaffold. New uv workspace package delora-bridge with src/delora_bridge/{__main__,settings,keys,chain_client,abi,state_machine,indexer,cli}.py, pyproject, workspace entry, pinned web3 dependency (check the current stable web3 and eth-account versions and constraints against the lock file), console script delora-bridge, make bridge target, settings with the DELORA_BRIDGE_ prefix, logging through delora_common.logging_utils. ABIs are generated from Foundry artefacts by a script (make abi) and committed under delora_bridge/abi; a test fails if they drift from out/.
P5-02 Migration 0004 and models in delora_api/db: chain_wallets(run_id, client_id, address), chain_rounds(run_id, round_id, chain_round_id, phase, report_hash, status, updated_at), chain_steps(run_id, round_id, step, client_id, tx_hash, status, attempts, error) with a unique key on (run_id, round_id, step, client_id with a stable empty value for owner steps), chain_events(chain_id, block_number, log_index, tx_hash, name, args_json) unique on (chain_id, tx_hash, log_index). SQLite and PostgreSQL both; up and down tests.
P5-03 Keys and enrolment. Keys only from a keystore path (encrypted JSON) with the passphrase from an environment variable or a file path, never a command-line argument and never logged. Roles: owner, reporter, arbiter, and per-client wallets derived from an encrypted master seed by index so a run's wallets are reproducible. The Anvil development accounts may be used only when the chain id is 31337; refuse them on any other chain. CLI delora-bridge enrol --run RUN: map client ids to addresses, mint test DLORA from the token owner, approve and depositStake. Tests assert that no secret appears in logs or exceptions.
P5-04 State machine. Implement the steps of plan section 3.3 with these rules: one chain_steps row per (run, round, step, client) before sending; read the chain state first and skip steps already done on chain; eth_call (simulate) before every send; nonce management per signer; wait the configured confirmations; retry with exponential backoff and a maximum attempts count that parks the step as failed with the error; resume from stored state after a crash. Trigger: determine the minimal reliable source of "round finished with verdicts" (completed round folders with the verdict table and audit log, or Studio round rows) by reading the lab and Studio code, document it in ADR-020, and make processing opt-in per run (delora-bridge attach --run RUN). metricsHash is keccak256 of the canonical JSON of the verdict table (sorted keys, attribution fields, policy hash, firewall version), and the same JSON is stored in the audit log so anyone can recompute it. Report only BLOCK clients; QUARANTINE and REJECT never go on chain; no BLOCK means the owner finalises the round. On a local chain (id 31337 only) support fast-forwarding time with evm_increaseTime and evm_mine through a setting so windows of seconds are not waited out.
P5-05 Event indexer. Poll logs from the deployed contract addresses; write chain_events only after the configured confirmations; deduplicate by the unique key; store block hash and re-check it for the last confirmations window so a reorg cannot leave phantom rows; update chain_rounds phases from events.
P5-06 CLI. status (rounds, steps, failed steps), dry-run (print what would be sent, send nothing), resolve-appeal --round N --uphold or --reject (arbiter key; this never exists as a web endpoint), enrol, attach, run.
P5-13 Integration tests on Anvil: start anvil on a free port from the test, deploy with the P4 script, run a round with 10 clients and 4 attackers from a prepared verdict table to the slash; assert on-chain stake balances and the burned and redistributed totals; run the bridge a second time over the same data and assert no new transactions; kill the bridge mid-round (after commitments) and restart to completion; an appeal path with the arbiter resolving by CLI. Add the test to CI (install Foundry in the job).

CONSTRAINTS: no key material in the repository, logs, errors or tests output; no change to API or engine behaviour; the bridge shares the database but never serves HTTP.

ACCEPTANCE (part of gate P5): the Anvil integration test passes locally and in CI; idempotency and crash-resume proven; migration tests pass; checks pass.
REPORT as in the Common header, plus gas used per step and the trigger chosen.
```

## P5b. Chain read model and attack API, Tier 2

```text
Follow the Common header in docs/process/PROMPT_PACK.md section 0 (read it first).

TASK: plan phase P5, WPs P5-07 and P5-08. Read-only API: no RPC, no keys, no signing.

PRECONDITION: P5a done (tables exist and are filled by the bridge).

READ FIRST: delora-api/src/delora_api/{routers,schemas,readers,projection,service,chain,events/broadcaster,events/payloads}.py, auth/roles.py (ROUTES and the test that fails for unclassified routes), docs/architecture/API.md (IF-API-15, 18, 19), TELEMETRY_EVENTS.md, ADR-006, delora-engine evaluation/detection.py, the Studio designated-role storage (delora-api/src/delora_api/studio).

P5-07 Chain read model (IF-API-20).
Endpoints (role Viewer or above): GET /api/v1/chain/rounds (paged, filter by run), GET /api/v1/chain/rounds/{run_id}/{round_id} (phase timeline, per-client commitment and reveal status, report hash, dispute deadline, outcome), GET /api/v1/chain/slashes (burned, redistributed, per attacker address, stake before and after, transaction hashes, explorer links from the network table). All response models declared; operation ids stable; Problem responses for unknown ids. Events: chain.round.updated {run_id, round_id, phase}, chain.slash.executed {run_id, round_id, attackers, burned, redistributed} and emit the reserved chain.status.changed; add payload models and the JSON schemas in TELEMETRY_EVENTS.md as that doc is generated or maintained today (read how). The API relays bridge rows to the broadcaster the way it relays worker rows (ADR-013); no polling of the chain. /chain/status keeps working and gains the contract addresses from deployments if configured (additive). Tests with rows inserted directly into the tables; role table updated; make openapi and make api-types.
P5-08 Attack read model (IF-API-21).
GET /api/v1/runs/{run_id}/attacks returns per round: the attack type and parameters from the run or scenario config; attackers present (designated roles from lab labels or the Studio DB); clients flagged per verdict; per-round recall and false-positive rate computed with the existing detection functions; attack success and clean accuracy from the lab results; each client's attribution (suspected attack, ring, first flagged round, top layers, confidence) next to the actual attack where ground truth is permitted (ADR-006: the engine never sees it; this read model joins it on the API side); time to first detection; slashed stake per client when chain rows exist. Role: same role as the existing endpoints that expose designated roles (read roles.py) and no lower. Replay and imported runs work the same.
Tests: a recorded run in the test fixtures, a Studio session, a run without chain rows, role denial, and a check that attribution fields equal the audit log values.

ACCEPTANCE: the route-classification test passes; OpenAPI snapshot and schema.d.ts regenerated; docs API.md (IF-API-20 and 21) and TELEMETRY_EVENTS.md updated; checks pass.
REPORT as in the Common header, plus the final response shapes.
```

## P5c. Console: Chain page, Attack Monitor, 3D PCA, Tier 2

```text
Follow the Common header in docs/process/PROMPT_PACK.md section 0 (read it first).

TASK: plan phase P5, WPs P5-09, P5-10, P5-11, P5-12, P5-14. Console work for you to design carefully: additive only, single light theme, no purple, no gradients, no hardcoded numbers in delora-dashboard/src, fixtures recorded from the real API, keyboard and axe checks preserved.

PRECONDITION: P5a and P5b done; Anvil and the bridge can run a round locally so fixtures can be recorded.

READ FIRST: docs/ui/UI_GUIDE.md, docs/ui/README.md, delora-dashboard/src/app/routes.ts, src/api/queries.ts and the generated schema.d.ts, src/pages/{ChainPage,SpectralPage,ClientsPage,StudioSessionPage}.tsx, src/components/{chain,spectral,clients,round,charts,studio,shared}, src/test/msw/handlers.ts, scripts/record-fixtures.ts, scripts/check-no-literals and check-single-theme, playwright.config.ts, package.json (existing chart libraries).

P5-09 Chain page. Add: a round phase timeline (commit, reveal, report, dispute with a countdown computed from the API's deadline and the browser clock, execute); a commitments and reveals table per client with status; the report (hash, flagged clients); slashing events (burned, redistributed, per attacker, stake before and after); explorer links on a public network; the existing simulated and network watermarks; live updates from the chain.* events with the existing refetch-on-event pattern (never draw numbers straight from an event, ADR-008). Empty, loading and error states like the other pages.
P5-10 Attack Monitor. New route /attacks (routes.ts entry with the access key getRunAttacks) and page AttacksPage with components under src/components/attacks/: a client-by-round matrix (cell = verdict with text and icon, not color alone; marker for designated attackers where the API returns them); a per-round KPI strip (recall, false-positive rate, attack success, clean accuracy) from the API; an attack configuration panel; a suspected-versus-actual attack column with correct and incorrect marks from the API; time to first detection; slashed stake per client; live updates over the WebSocket; a Replay tag for imported runs. Replace attackers={null} in the Studio session page with the designated roles where the API returns them for the user's role. Keyboard navigation and screen-reader table semantics for the matrix.
P5-11 Spectral additions (FR-12). A 3D PCA of the client updates coloured by verdict, plus scree and a verdict log, using the existing Stage 1 report data from the API. Check package.json first and prefer libraries already present; if a 3D library must be added, justify its bundle size and keep the page within the existing performance spec. Provide a 2D projection and a data table as the accessible alternative, respect reduced-motion, and keep the single theme.
P5-12 Attribution in Clients and Spectral. Add the attribution columns (suspected attack, coordination, confidence, first flagged round) to the Clients table and the spectral client detail; unknown is shown as unknown.
P5-14 Tests and docs. Record fixtures from the real API with the bridge and Anvil running (chain rounds, slashes, attacks) with the recorder's hostname scrub; MSW handlers; Vitest for every new component and hook; Playwright flows for the Chain page and the Attack Monitor including a live round; axe and keyboard specs extended; visual baselines regenerated only for new pages; update UI_GUIDE.md, docs/ui/README.md, API.md and TELEMETRY_EVENTS.md as needed.

ACCEPTANCE (gate P5): on Anvil a 10-client round with 4 attackers runs from training to slash and the Chain page and Attack Monitor update without a manual refresh; a second bridge run adds no duplicate rows in the UI; make dashboard-lint, dashboard-test, dashboard-e2e, api-types-check pass; no literal-number lint failures.
REPORT as in the Common header, plus screenshots paths and the performance numbers measured.
```

## P6a. Arbitrum Sepolia, Tier 2

```text
Follow the Common header in docs/process/PROMPT_PACK.md section 0 (read it first).

TASK: plan WP P6-01. A real testnet run. You prepare and execute what you can; the USER provides funds and keys.

PRECONDITION: gates P4 and P5 passed. Check https://status.arbitrum.io before starting and report the status. Confirm the Arbitrum Sepolia chain id (421614) and the current official RPC and explorer from Arbitrum's documentation; do not rely on memory.

USER STEPS: (1) create a fresh deployer account and an encrypted keystore outside the repository; (2) fund it from a public faucet (faucet limits are small and change; fund one account and let the bridge distribute); (3) provide a block-explorer API key as an environment variable for source verification; (4) never paste keys or passphrases into the chat.

AGENT STEPS
1. Write the runbook docs/ops/SEPOLIA.md: prerequisites, environment variables (names only), the deploy command (the P4 Sepolia script with the timelock delay chosen for a demo), verification command, bridge configuration (confirmations suitable for Sepolia, real window lengths of a few minutes), enrolment of a small cohort (for example 6 clients, 2 attackers: gas per transaction is small but ETH is scarce; compute the ETH needed from measured gas on Anvil and the chain's current gas price before asking the user to fund).
2. Execute with the user's keystore: deploy, verify source on the explorer, enrol, run one full round through the bridge (commit, reveal, report, dispute window, execute), confirm balances on chain, capture the transaction links.
3. Record the run in the console: the Chain page shows the explorer links; label it a testnet run with a valueless token.
4. Report real timings and costs. If the faucet or network blocks you, stop and report; Anvil remains the primary demo.

CONSTRAINTS: testnet only; the token has no value; no mainnet; the contracts are not audited and the docs say so; no key material in logs.

ACCEPTANCE: contracts verified on the explorer; one slash visible there and in the Chain page; the runbook reproduces the run.
REPORT as in the Common header, plus the transaction links and measured gas and time per step.
```

## P6b. Containers, compose, CI, release, Tier 2

```text
Follow the Common header in docs/process/PROMPT_PACK.md section 0 (read it first).

TASK: plan phase P6, WPs P6-02, P6-03, P6-04, P6-05. This covers the addendum items I-35 to I-37 builds. Docker must be installed (P0-02); if docker is missing, write everything, validate with a YAML and shell linter, and report that local verification is pending.

PRECONDITION: gates P1 to P5 passed (the bridge and chain profile exist). The user has approved pushing the branch for CI.

READ FIRST: docs/ops/CONFIGURATION.md, RUNBOOK.md, BACKUP.md, docs/security/THREAT_MODEL_CONSOLE.md (CSP header), docs/architecture/adr/ADR-016, .github/workflows/ci.yml, delora-api/src/delora_api/{__main__,settings}.py, deploy/observability/, scripts/zap_no_high.py and .zap/ rules, pyproject files (the torch CPU index, the gpu extra), delora-dashboard/package.json and vite config.

P6-02 Images. deploy/docker/api.Dockerfile: one image for the api, worker and bridge commands (python -m delora_api, python -m delora_worker, python -m delora_bridge), built with uv from the lock file (uv sync --frozen), multi-stage, non-root user, HEALTHCHECK against /api/v1/healthz, read-only root filesystem friendly, no secrets in layers. deploy/docker/web.Dockerfile: Node build with VITE_API_URL=/ then static files on nginx. .dockerignore excluding .venv, node_modules, runs, data, backups, .git, .zap. Measure and record the image sizes; the worker pulls torch and transformers, so size is expected to be large; do not guess it.
P6-03 Compose. deploy/compose.yml with profiles: default (postgres, api, worker, proxy), chain (anvil, one-shot contract deploy writing deployments to a volume, bridge), observability (prometheus and grafana from deploy/observability). Healthchecks with depends_on condition service_healthy; named volumes for Postgres, runs, backups; the API entrypoint runs python -m delora_api db upgrade before serving; secrets from an .env file or Docker secrets (document both; DELORA_SECRET_KEY and the database password are required and have no defaults). nginx: proxy_set_header Host $host, forwarded client IP, the console CSP header, HSTS, gzip, timeouts, websocket upgrade for /api/v1/ws, request size limits; TLS from mounted certificate files with a documented self-signed path for labs; DELORA_COOKIE_SECURE=true; FORWARDED_ALLOW_IPS set to the proxy network; /metrics not exposed through the proxy. Makefile targets up, down, logs, up-chain, up-obs. README quick start updated.
P6-04 CI. Extend .github/workflows/ci.yml with jobs: docker (build images; compose up --wait; probe healthz and readyz through the proxy; create the first admin with the password on stdin from a generated random value, never printed; run Playwright auth.spec against the stack; run one Anvil round through the bridge with the chain profile), zap (baseline scan of the running stack using the existing zap_no_high logic), audit (pip-audit, npm audit with a high threshold, Trivy image scan, gitleaks), contracts (if P4 did not already add it). Pin third-party actions by full commit SHA or at least a major version, and check the current versions on their repositories instead of using remembered ones. Upload ZAP and Trivy reports as artefacts. Fix findings; each accepted finding is documented with a reason and an expiry in docs/security/.
P6-05 Release workflow. .github/workflows/release.yml on workflow_dispatch and on a version tag: build and push images to GHCR with an SBOM attestation and provenance, attach the SBOM to the release. Do NOT create a tag. Dry-run on a test branch through workflow_dispatch with push disabled and report the result.

CONSTRAINTS: never commit generated secrets; no latest tags in compose; document every port; the stack is one Linux host, not high availability, not Kubernetes, not audited.

ACCEPTANCE: make up is healthy locally (if Docker exists) and in CI; the compose smoke, ZAP, audit and contracts jobs are green on the pushed branch; the release dry run builds images and an SBOM.
REPORT as in the Common header, plus image sizes, CI run URLs and accepted findings.
```

## P6c. Install guide, drills, observability, load, outside install, Tier 2

```text
Follow the Common header in docs/process/PROMPT_PACK.md section 0 (read it first).

TASK: plan phase P6, WPs P6-06, P6-07, P6-08, P6-09.

PRECONDITION: P6b done; make up healthy.

READ FIRST: docs/ops/{RUNBOOK,BACKUP,CONFIGURATION}.md, deploy/compose.yml, deploy/observability/, delora-api/src/delora_api/ops, docs/requirements/REQUIREMENTS.md NFRs.

P6-06 INSTALL.md at the repository root and docs/ops/INSTALL.md pointer: requirements, ports, .env fields (names and meaning, no values), TLS options, first admin creation with the password on stdin, upgrade and rollback procedure (image tags, migration direction, restoring a backup before an upgrade), supported topology and limits (one Linux host with Docker; not high availability, not Kubernetes, not audited, not mainnet). Then on the compose stack perform and TIME: a backup and restore drill (delora-admin backup and restore; verify data after), an upgrade drill and a rollback drill. Record commands, durations and results in docs/ops/DRILLS.md. Failures are written down and fixed.
P6-07 Verification of open I-34 items: run the I-34 tests against PostgreSQL in the compose stack; start Prometheus and confirm the targets are up with the DELORA_METRICS_TOKEN; load the Grafana dashboard JSON in the observability profile and confirm provisioning and that each of the 12 panels renders data (use the Grafana HTTP API from a script); fix configs or JSON where they fail. Record results in docs/ops/RUNBOOK.md.
P6-08 Load and chaos (I-37). k6 scripts under deploy/k6/ for login, read endpoints, WebSocket subscribers and the enqueue path with a stated number of virtual users chosen from what the host can run; measure p50, p95 and p99 latencies and error rate; chaos checks: kill the worker mid-job, restart the database, stop the bridge mid-round, fill the disk meter threshold, send a malformed WebSocket frame; each check states the expected behaviour first and the observed result after. Record everything in docs/ops/PERFORMANCE.md with host specifications. No claim without a measured number.
P6-09 Outside install (USER step). Write a one-page script for an outside tester (a classmate or lab colleague): a clean Linux VM, only INSTALL.md, no help. The user conducts it and returns the tester's notes. The agent then fixes every point where they got stuck and repeats the drill if needed.

ACCEPTANCE (gate P6): make up green in CI; INSTALL.md followed by an outside person succeeds; drills, performance and chaos documented with measured numbers; checks pass.
REPORT as in the Common header, plus the drill timings and the tester's issues with their fixes.
```

## P7a. Full matrix, standards mapping, thesis assets, Tier 2

```text
Follow the Common header in docs/process/PROMPT_PACK.md section 0 (read it first).

TASK: plan phase P7, WPs P7-01, P7-05, P7-07.

PRECONDITION: gates P1 to P6 passed. All attacks, Stage 2, baselines and attribution exist.

READ FIRST: docs/requirements/REQUIREMENTS.md FR-13, docs/results/RESULTS.md and manifests, delora-lab/src/delora_lab/{runner,report}.py, Makefile targets (experiments, report), docs/process/RELATED_WORK.md, docs/requirements/THREAT_MODEL.md, docs/security/.

P7-01 One command (make matrix) runs the full matrix: attacks (backdoor, noise, sign-flip, adaptive), attacker ratios (0.2, 0.4, 0.6), Dirichlet alpha values (as in the existing configuration), aggregators (fedavg, median, trimmed mean, Multi-Krum, FoolsGold, FLTrust, product_mean_svd, firewall), seeds per the protocol, with attribution accuracy. It is resumable (completed cells are skipped by manifest hash), writes one manifest per cell, supports a --profile reduced for the laptop and a documented full profile for Colab or Kaggle, and a --dry-run that prints the cell count and estimated time computed from a measured cell. Pre-register the matrix once. The generator renders the matrix tables with intervals. Run the reduced profile locally and hand the user exact instructions for the full profile.
P7-05 docs/security/STANDARDS_MAPPING.md: tables mapping the firewall and chain controls to OWASP Top 10 for LLM Applications 2025 LLM03 (supply chain) and LLM04 (data and model poisoning), to the NIST AI RMF 1.0 functions (Govern, Map, Measure, Manage), and to EU AI Act Article 15 themes (accuracy, robustness, cybersecurity). Read each primary source before writing; do not paste from memory; note the Digital Omnibus timeline uncertainty and cite the Official Journal text if you can retrieve it. Every row says "supports", never "satisfies" or "complies", and states what evidence in this repository backs it and what is not covered.
P7-07 Thesis assets: a script that regenerates every figure and table used in the report from the manifests into docs/results/figures and a thesis table file; a manifest index mapping figure and table ids to manifests; a check that fails if a figure lacks a manifest.

ACCEPTANCE: make matrix --profile reduced runs end to end and the generator produces the tables; the standards mapping cites sources; every thesis figure has a manifest; checks pass.
REPORT as in the Common header, plus the cell count, measured time per cell and the profile the user must run on a GPU.
```

## P7b. Interviews, claims ledger, viva pack, freeze, Tier 2

```text
Follow the Common header in docs/process/PROMPT_PACK.md section 0 (read it first).

TASK: plan phase P7, WPs P7-04, P7-06, P7-08. Interviews and rehearsals are USER steps; you prepare and then consolidate.

PRECONDITION: P7a done. For the freeze, every other gate passed.

P7-04 Interviews (start early, in parallel with other phases). Prepare docs/process/INTERVIEW_GUIDE.md: purpose, who to ask (a federated NLP lab member, a data team member at a bank or hospital, an MLOps engineer who uses third-party adapters), a short consent and anonymisation note (names removed, no employer names unless permitted), the question list (what evidence would convince them the firewall is safe, what failure would be unacceptable, what deployment constraints they have, what they do today against poisoned updates, what they think of on-chain penalties and false slashes), and a one-page template for results. After the user returns notes, write the one-page requirements delta and extract at most two quotes with permission; do not invent quotes.
P7-06 Claims ledger and viva pack.
1. docs/process/CLAIMS_LEDGER.md: every claim made in the report, slides and README, with the evidence (RESULTS section, test name, ADR, CI run, manifest) and a status measured, designed or planned. Remove or reword any claim without evidence. Include the "say and do not say" lists from the plan section 8.
2. docs/process/VIVA_PACK.md: the hard questions (why not median or trimmed mean, the recall at 20 percent, small evaluation, comparison with FedGraph FLAME FLTrust, untargeted attacks, adaptive attackers, why blockchain, who decides a slash, false slashes, audit status, privacy and the coordinator seeing updates, why LoRA, scaling to larger models, what the client must provide, how numbers are reproduced, what attribution can and cannot say, what the TinyLlama replay is) with short answers that quote the final numbers from the manifests and state limits plainly.
3. The demo script (about 8 minutes) with a recorded fallback for each step and an offline path from the recorded fixtures; rehearse twice from a clean make up (USER step; the agent runs the technical rehearsal and fixes what breaks).
P7-08 Freeze. Run the full verification list: make lint, typecheck, test, docs-check, dashboard-lint, dashboard-test, dashboard-e2e (including auth.spec against the compose stack), forge test, the CI run on the branch, make up, the outside-install notes, the demo twice. Reconcile CHANGELOG, README, docs/README and RESULTS. Report every failure plainly. Do not tag; propose the tag and release notes and wait for approval.

ACCEPTANCE (gate P7): every number in the report comes from a generated file; every claim maps to evidence; both members can answer the viva questions without notes (user confirms); the freeze list is run and reported.
REPORT as in the Common header.
```

## P7c. Second open model, Tier 3

```text
Follow the Common header in docs/process/PROMPT_PACK.md section 0 (read it first).

TASK: plan WP P7-02, optional. The user approved adding a second open model outside the two named in the proposal. Treat it as an extension, not a replacement.

PRECONDITION: P2b done (TinyLlama calibration and the causal-LM path work).

STEPS
1. Choose a candidate with a permissive licence and the same adapter structure (attention q_proj and v_proj projections). Verify from its published configuration, not from memory: hidden size, number of layers, query and value projection shapes (including grouped-query attention), tokenizer and licence. If it does not match, reject it and document why; that is an acceptable outcome.
2. Add a registry entry (name, hf_id, arch, task, lora_target_modules, num_labels, n_layers, layer_template, module_dims, head_modules if any) following ADR-002, plus a test-only tiny counterpart if one exists; extend the registry test and Stage 0 expectations; a policy file policies/<model>.yaml marked uncalibrated until calibrated.
3. Run the label-word first-token check for its tokenizer and record the mode.
4. Pre-register a reduced run (honest calibration rounds and one attack set), write the Colab config and hand the USER the instructions to run it on a T4; after the bundles return, import, calibrate and generate the results under the pre-registration id.
5. Update the docs (ADR-002 Changelog, CONFIGURATION.md, README model table) and the console capabilities listing.

ACCEPTANCE: results published or a documented rejection; no existing behaviour changes; checks pass.
REPORT as in the Common header, plus the verified configuration values and the licence.
```

## P7d. Flower plug-in, Tier 3

```text
Follow the Common header in docs/process/PROMPT_PACK.md section 0 (read it first).

TASK: plan WP P7-03, optional: make the firewall usable in front of an existing federated server so a client can adopt it.

PRECONDITION: P2a and P3a done (attribution and Stage 2 exist).

STEPS
1. Read the current Flower documentation and release notes for the Strategy interface and the simulation engine before coding; do not rely on memory of an older version. Pin a version range in an optional dependency group (not a core dependency of delora-client).
2. Add delora_client.screen: screen(updates, policy, references=None, history=None) returning verdict records and the allowed updates, a thin wrapper over the engine pipeline with the same inputs the lab uses (safetensors adapter dictionaries keyed by client_id). No engine behaviour changes. Document the data contract in INTERFACES.md.
3. Add a Flower strategy class that wraps a base strategy, calls screen on the client results of each round, drops non-ALLOW updates before aggregation, and exposes verdicts and attribution through metrics. Keep Flower imports inside the optional module so the base install is unaffected.
4. examples/flower_firewall/: a runnable example with 10 simulated clients and 2 attackers (backdoor), firewall on and off, on llama-tiny or distilbert-tiny so it runs on a laptop CPU, with a README that states what it demonstrates and what it does not.
5. Tests for screen() and the strategy using a stub client manager if a full simulation is too slow for the unit suite; the example is run once and its output recorded, not asserted by number.

ACCEPTANCE: the example runs end to end on CPU with the firewall on and off; tests pass; the base install does not import Flower; docs updated.
REPORT as in the Common header, plus the Flower version used.
```

## Changelog

- 1.0.0 (2026-12-17): first version. Common header and 20 prompts covering plan phases P0 to P7 by tier.
