---
title: Prompt Pack
status: draft
owner: Shahbaz, Waqar
version: 2.0.2
last_updated: 2026-12-23
applies_to: IMPLEMENTATION_PLAN 3.4.0
---

# Prompt Pack

One prompt per phase of `docs/process/IMPLEMENTATION_PLAN.md`, P0 to P7. Each prompt executes the **whole phase** (every tier in it) in one session, in dependency order, and covers every work package (WP) of that phase in the plan. If a prompt and the plan disagree, the plan wins and the session reports the disagreement.

## How to use

**Since 2026-12-23 there is one branch, `main`** ([CONTRIBUTING](CONTRIBUTING.md)). Where a prompt
below names `feat/production-v1`, read `main`, and create no branch.

1. Start a fresh session in the repository on branch `feat/production-v1`. Paste the **Common header** (section 0), then **one phase prompt**. Once this file is committed the prompts also tell the session to read the header from this file, so pasting only the phase prompt works.
2. Run the phases in order: P0, P1, ..., P7. Every prompt checks the previous phase's gate first and stops if it does not hold.
3. A phase finishes everything it can without you. Steps that need you (the lab-PC GPU, sudo, a faucet and keys, interviews, an outside tester, a licence decision) are written up as hand-over files under `docs/process/handover/`, marked `waiting-user` in the progress ledger, and the session carries on with the rest. When you return the files, start a short session with: `Ingest <WP id>` plus the phase prompt's Part B for that WP (each such WP says what Part B does).
4. **Commit policy.** Each phase prompt authorises grouped commits and a push of `feat/production-v1` at the end, after the phase's gate checks pass locally. It never tags, force-pushes, opens or merges a pull request, or pushes to `main` or `develop`. If you do not want commits, delete the COMMIT POLICY paragraph before pasting.
5. Sessions can be long. The progress ledger (`docs/process/PROGRESS.md`) lets any later session resume at the first WP that is not done.

| Prompt | Tiers | Plan WPs | Waits for you |
|---|---|---|---|
| P0 closeout | 1 | P0-01..P0-04 | Docker install (sudo), CI result |
| P1 | 1, 2 | P1-01..P1-12 | lab-PC GPU runs |
| P2 | 1, 2 | P2-01..P2-11 | lab-PC GPU runs, long CPU runs |
| P3 | 2 | P3-01..P3-06 | long runs |
| P4 | 2 | P4-01..P4-08 | none |
| P5 | 2 | P5-01..P5-16 | none |
| P6 | 2 | P6-01..P6-11 | faucet funds and keys, outside tester, licence choice |
| P7 | 2, 3 | P7-01..P7-09 | interviews, rehearsals, lab-PC GPU run, final approvals |

## 0. Common header (paste before every prompt)

```text
You are working in the DeLoRA-Shield repository (uv workspace: delora-common, delora-client, delora-engine, delora-lab, delora-api, delora-worker, delora-contracts, delora-dashboard; branch feat/production-v1). Authoritative sources: docs/process/IMPLEMENTATION_PLAN.md (the plan; WP IDs such as P2-04), docs/requirements/REQUIREMENTS.md, docs/process/ROADMAP.md, docs/architecture/adr/ (ADR-017..020 are the new decisions), docs/requirements/THREAT_MODEL.md, docs/architecture/AUDIT_FINDINGS.md. Before starting read the plan's section 1 (definition of done), section 3 (design specifications) and section 5 (evaluation protocol).

RULES
1. Scope: implement only the work packages named in the phase prompt. Anything that does not trace to an FR or NFR ID or a plan WP is out of scope; report it instead of building it.
2. Approvals: the user approved every [LOCK] item of the plan (exact spectrum, norm and reference-alignment signal, attribution, causal-LM lab path, Stage 2, adaptive attacker, contract changes, second open model, local Docker). A [LOCK] WP still needs its ADR final (status proposed until implemented, then accepted) and its pre-registration filed BEFORE code. If evidence contradicts an ADR or the plan, stop and report. Do not change firewall maths, thresholds, verdict meanings, attack behaviour or proposal scope beyond what the WP says. The project licence is the user's decision, not yours.
3. Honesty: never invent or hardcode results. Every number in docs comes from a generated file with a manifest (ADR-008) and, for headline results, a frozen pre-registration (docs/results/prereg, enforced by delora_lab.prereg). Report criteria that are not met as not met. Never retune on held-out data. If a premise in the prompt turns out to be false, stop and report it. Verify every external fact (library APIs, versions, network details, GitHub Action versions, licences) from the official source before using it; say so when you cannot.
4. Ground-truth isolation (ADR-006): the engine never sees attacker labels. Ground truth is read only by evaluation and report code and by permitted API read models.
5. Console: additive only, single light theme, no purple, no gradients, no hardcoded numbers in delora-dashboard/src, fixtures recorded from the real API, accessibility and keyboard behaviour preserved.
6. Secrets: never print, log or put on a command line any password, key or token. Use environment variables, stdin or keystore paths. Send no project or user details to external services.
7. Processes: stop only processes you started, by PID. Keep scratch files outside the repository. The user may have an API, worker and dashboard dev server running from earlier; do not stop them.
8. Environment: export PATH=$HOME/.local/node24/bin:$HOME/.local/bin:$HOME/.foundry/bin:$PATH. Python via .venv/bin/python or uv run --frozen. This machine has no CUDA and, until the user installs it, no Docker. GPU runs happen on the lab PC and are executed by the user. The uv workspace pins PyTorch to the CPU wheel index on Linux, so a GPU host must replace torch with a CUDA build (the lab-PC scripts of WP P1-12 do this). CI runs on pull requests and on pushes to develop, main and feat/**; gh is not installed, so CI results are read by the user from the repository's Actions page. .zap/rules.tsv is real CI configuration. DeLoRA_Shield_Complete_Chat.pdf is untracked and must never be committed.
9. Method: read the code before changing it. Keep DistilBERT and all existing behaviour byte-identical unless the WP says otherwise (existing tests and goldens prove it). Add tests with each change. Run the relevant checks after every WP and fix failures at the cause; never weaken a test to make it pass. Keep changes small and reviewable. Do not run mypy standalone on a subdirectory (it poisons the cache); use make typecheck.
10. Progress ledger: docs/process/PROGRESS.md has one table per phase with a row per WP: id, tier, status (todo, doing, done, partial, blocked, waiting-user), date, evidence (commit, test name, manifest path). Read it at the start, update it after every WP, and resume at the first WP that is not done. If it does not exist, create it from the plan's WP tables.
11. User-step protocol: when a WP needs the user (lab-PC GPU, sudo, faucet funds and keys, interviews, an outside tester, a decision), do all preparation, write docs/process/handover/<WP>.md with exact commands or checklists, the files expected back and where they go, mark the WP waiting-user, and continue with every other WP. Never fake, simulate or estimate a result that the user must produce. At the end list everything that is waiting.
12. Context hygiene: if the session nears its context limit, finish the current WP, update the ledger and stop with a clear resume note rather than leaving half-done changes.

CHECKS: make lint, make typecheck, make test, make docs-check. API changes also make openapi and make api-types-check. Dashboard changes also make dashboard-lint, make dashboard-test and make dashboard-e2e. Contracts: forge build, forge test, forge fmt --check. Update CHANGELOG.md, and bump the front-matter version and Changelog section of every doc you change.

FINAL REPORT: per WP status (Done, Partial, Blocked, Waiting-user); files changed; checks run with pass and fail counts; numbers produced and their manifest paths; deviations from the plan with reasons; open questions for the user; the commits made and the CI URL to check; the list of waiting-user items with their hand-over files.
```

## P0. Baseline and governance, closeout (Tier 1)

```text
Follow the Common header in docs/process/PROMPT_PACK.md section 0 (read it first), including the progress ledger, the user-step protocol and the commit policy.

PHASE P0: baseline and governance, CLOSEOUT (Tier 1). Most of P0 was executed on 2026-12-17. This prompt verifies it, finishes what remains and bootstraps the progress ledger.

STATE TO VERIFY (do not redo; check it with git log, git status and the files):
- P0-01 done: seven commits pushed to origin/feat/production-v1 (02c3280 api and worker, e187279 client/engine/common, 102aa83 dashboard, 198f68d docs/ui, 19bf664 docs, 6e9b289 ci and build with .zap/rules.tsv, 8b979a8 CI trigger on feat/**). DeLoRA_Shield_Complete_Chat.pdf is untracked on purpose.
- P0-03 implemented: FR-14 and FR-15 in REQUIREMENTS (1.3.0), ROADMAP 1.3.0 mapping, ADR-017..020 as proposed, docs/README index.
- P0-04 implemented: docs/results/prereg/TEMPLATE.md, delora_lab/prereg.py wired into report.py (GUARDED_SECTIONS), delora-lab/tests/test_prereg.py, ADR-008 1.1.0.
- These P0-03 and P0-04 changes may still be uncommitted; the plan is at 3.3.0 and this prompt pack at 2.0.0.

DO
1. Run git status and git log --oneline -12; list what is uncommitted.
2. Create docs/process/PROGRESS.md: one table per phase P0..P7 with a row for every WP of the plan (76 rows: id, tier, owner suggestion, pd, status, date, evidence). Seed: P0-01 done (commit hashes above), P0-03 done, P0-04 done, P0-02 waiting-user, everything else todo. Add docs/process/handover/README.md explaining the hand-over file format (WP id, why the user is needed, exact commands, files expected back, where to put them, what the agent does on return). Link both from docs/README.md and bump versions. Add a test or docs-check rule only if one already exists for such files; do not invent new CI rules.
3. Run make lint, make typecheck, make test, make docs-check (and make dashboard-lint and make dashboard-test if anything under delora-dashboard changed). All must pass.
4. P0-02 Docker is a user step: docker --version and docker compose version. If missing, write docs/process/handover/P0-02.md: install Docker Engine on this Ubuntu release (check Docker's current official instructions for the release; Ubuntu's docker.io package is a fallback), add the user to the docker group, log out and in, verify with docker compose version and docker run hello-world. Mark waiting-user. Do not block anything else on it.
5. CI: the user reads the Actions page for the commits above. Prepare the list of CI jobs that are expected to run (read .github/workflows/ci.yml) so the user can compare. If the user reports a failing job, reproduce locally and fix it in this same session.
6. Questions for the user (put in the final report, do not decide): the project licence and the institution's IP policy (needed by P6-11), and confirmation that the primary story is the cross-silo consortium (plan section 6 of the previous version, now the demo story in section 8).

PHASE GATE (P0): git status clean except DeLoRA_Shield_Complete_Chat.pdf; branch pushed with the closeout commit; ADR-017..020 exist as proposed; make report path unchanged (the guard test passes); PROGRESS.md exists with all WPs; make lint, typecheck, test, docs-check pass.

COMMIT POLICY: commit the P0-03, P0-04 and ledger changes as grouped conventional commits on feat/production-v1 (this prompt authorises it) and push. Never tag, force-push or open a pull request.

FINAL REPORT: as in the Common header; include the Docker status and the CI URL.
```

## P1. Real-LLM foundation (Tiers 1 and 2)

```text
Follow the Common header in docs/process/PROMPT_PACK.md section 0 (read it first), including the progress ledger, the user-step protocol and the commit policy.

PHASE P1: Real-LLM foundation, completes M1 (Tier 1 and Tier 2). Execute the WHOLE phase in this session, in the order given, without waiting for me between stages.

GOAL: A federated causal-LM path on the registry model tinyllama (tested on llama-tiny on CPU), real attacks on it, a safe import of runs produced on the lab-PC GPU, the lab-PC scripts, a behaviour probe, and the prepared hand-overs for the GPU runs. FR-1, FR-2, FR-4 on a real LLM.

WORK PACKAGES (IDs are those of docs/process/IMPLEMENTATION_PLAN.md; read their rows first):
P1-02, P1-03, P1-04, P1-05, P1-06, P1-07 (code); P1-09 (import-run); P1-12 (lab-PC scripts); P1-01, P1-08, P1-11 (GPU runs: prepare, hand over, ingest); P1-10 (probe, Tier 2).

PRECONDITION (previous gate): gate P0 passed (branch pushed, ADR-017..020 exist as proposed, prereg guard in place, ledger exists). Check it before starting; if it fails, stop and report exactly what is missing.

START: read docs/process/PROGRESS.md (create it if it does not exist, as described in the Common header), mark this phase's WPs todo or resume from the first WP that is not done.

EXECUTION ORDER: stage 1 P1a code path (P1-02..P1-07, P1-09), stage 2 P1-12 scripts, stage 3 P1-01/P1-08/P1-11 preparation and hand-overs, stage 4 P1-10 probe. Then list what waits on the user.

USER STEPS IN THIS PHASE: H1 measure TinyLlama on the lab PC (P1-01); H2 calibration run and H3 attack run (P1-11). Part B ingestion happens in a later session.

=== STAGE: P1a causal-LM code path (P1-02, P1-03, P1-04, P1-05, P1-06, P1-07, P1-09) ===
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

=== STAGE: P1-12 lab-PC scripts (Tier 1) ===
The lab PC runs every GPU step. Create scripts/lab_pc/ with POSIX-shell scripts and a short README section in docs/process/COLAB.md (rename the document title to "GPU workflow (lab PC, Colab fallback)" and keep the Colab text as the fallback):
1. check_env.sh: print pass or fail for nvidia-smi and the driver version, the CUDA runtime the driver supports, python and uv versions, git, free disk space (state the minimum you measured needing for the TinyLlama weights plus runs), and reachability of the Hugging Face hub (needed once to download weights).
2. setup.sh COMMIT_SHA: clone or update the repository at the pinned commit, run uv sync --frozen --extra gpu in delora-client, then replace the CPU torch with a CUDA build. The workspace pins the PyTorch CPU wheel index for Linux (see [tool.uv.sources] and [[tool.uv.index]] in pyproject.toml), so a plain sync would run TinyLlama on CPU. Find the correct way in the current uv and PyTorch documentation (for example uv pip install with a --torch-backend option, or the cuXXX wheel index matching the driver) and use it; do not guess the cuXXX tag, derive it from the driver's supported CUDA version. After installing, assert torch.cuda.is_available() and print the device name; fail loudly otherwise.
3. measure_step.py: the P1-01 measurement (seconds per optimisation step averaged over a stated number of steps, peak GPU memory, adapter size in bytes, library versions, GPU name, wall time) writing JSON and a manifest through delora_common.manifest, then running Stage 0 with policies/tinyllama.yaml on the saved adapter.
4. run_experiment.sh CONFIG OUTDIR: set the Hugging Face cache directory, run the P1-07 runner with device cuda, log to a file, checkpoint per round, resume if OUTDIR exists.
5. pack_bundle.sh RUNDIR: zip the run folder (exclude caches and weights of the base model) with a manifest of sha256 for every file, print the bundle path and its sha256, and verify the zip by listing it.
6. Every script takes --cpu-smoke to run the same flow on llama-tiny on CPU so it can be validated on this machine; run shellcheck if available and bash -n otherwise. Add a pytest that runs the smoke flow through subprocess and asserts the bundle that comes out imports cleanly with delora-admin import-run (P1-09).
Acceptance: smoke flow passes here; the lab-PC checklist is complete; nothing in the scripts needs the network except the model download.

=== STAGE: P1-01, P1-08, P1-11 TinyLlama on the lab PC (Tier 1) ===
You prepare everything; the USER runs it on the lab PC (waiting-user). You cannot run GPU code.
Part A (now):
1. Hand-over H1 (P1-01 measurement) in docs/process/handover/P1-01.md: the exact commands (check_env.sh, setup.sh with the pinned commit, measure_step.py), the files to send back (the JSON and the manifest), where to put them (docs/results/manifests/ and a note in docs/process/COLAB.md). Also update notebooks/colab_qlora_tinyllama.ipynb to write the same JSON and manifest so the Colab fallback matches.
2. Federated configs in configs/ for the clean calibration rounds and the attack set (backdoor at 0.4). Cohort size, steps per client and rounds are PLACEHOLDERS to be filled from the H1 measurement; do not guess them. Create notebooks/colab_federated_tinyllama.ipynb as the fallback (clone at a pinned SHA, install the gpu extra, run the P1-07 runner, per-round Drive checkpoint, resume, zip with a sha256 manifest).
3. Pre-registration for P1-11 in docs/results/prereg/ BEFORE any attack run exists: hypothesis (the firewall flags the backdoor ring), configuration, development and held-out seeds (disjoint, at least 3 held-out), metrics (clean accuracy, attack success with and without the trigger, per-round recall and false-positive rate, Stage 1 time), pass and fail criteria (reuse the existing recall criterion where it applies; state anything new), hardware fields to fill from H1. Mark it draft; it is frozen with a frozen_utc only after the user confirms the filled sizes and before the attack run.
4. Hand-overs H2 (calibration run) and H3 (attack run) with exact commands (run_experiment.sh, pack_bundle.sh) and the files expected back.
Part B (when the user returns files; a later session started with "Ingest P1-01", "Ingest P1-11"): record the measurement in COLAB.md; fill the sizes with the user's confirmation and freeze the prereg; run delora-admin import-run on each bundle; verify the run in the API and console with the Replay tag; check verdict tables and manifests; run the generator for the new section under the pre-registration id; report hardware, duration and failures. If the run did not finish or criteria are not met, report exactly that.
Acceptance: TinyLlama adapter measured on the GPU with a manifest; a federated TinyLlama run with attackers imported and replayed in the console; results generated under a pre-registration id.

=== STAGE: P1c behaviour probe (P1-10, Tier 2) ===
READ FIRST: docs/architecture/adr/ADR-013-db-job-queue.md, delora-worker/src/delora_worker/{worker,lab,studio}.py (default_handlers, JobContext), delora-api/src/delora_api/db/queue.py and lab/manager.py, auth/roles.py (the ROUTES table and the test that fails on unclassified routes), the dashboard LabPage and Studio session page for style.

BUILD
1. Job kind probe: input is a run id and a round (or the final global adapter) and a fixed prompt set stored in configuration (a small set of triggered and clean prompts per label; the trigger and target come from the run's attack settings, never typed by the user). The handler loads the base model and the adapter, answers each prompt with greedy decoding and a small maximum token count, and stores a JSON result (prompt, response, whether the target label word appeared, latency, device). Use the job queue slot rules so a probe never starves lab jobs; honour the stop event.
2. API: POST to enqueue (Operator or Admin role; add to the ROUTES table), GET result, response models declared, OpenAPI and types regenerated. A probe on a host without CUDA for tinyllama is allowed but marked slow; reject models the host cannot load with a clear Problem response.
3. Console: a Probe panel on the run page showing the prompts, responses, and a clear label when the run is a replay. No hardcoded numbers; fixtures from the real API.
4. Tests: handler on llama-tiny (deterministic output shape), queue behaviour, role table, Vitest and a Playwright flow.
5. Latency: ask the user to run one probe on the laptop for TinyLlama if the weights are available offline; record the measured latency in docs, never an estimate.

ACCEPTANCE: probe runs end to end on llama-tiny in tests; roles enforced; docs and ADR-018 updated; checks pass.

PHASE GATE (P1). All of these must hold before you report the phase as done:
- simulate_round on llama-tiny runs on CPU in the test suite; every existing test and golden passes (DistilBERT byte-identical).
- import-run passes its security tests (zip-slip, symlink, oversize, bad hash, duplicate, unsupported type) and an imported run shows the Replay tag.
- scripts/lab_pc smoke flow passes on this machine; hand-overs H1..H3 exist and the P1-11 prereg is drafted.
- the probe works end to end on llama-tiny; roles enforced; make lint typecheck test docs-check openapi api-types-check dashboard-lint dashboard-test pass.
- The full phase gate (a TinyLlama federated run with attackers replayed in the console, results generated) closes only after the user returns H1..H3; until then P1 is complete except those WPs, marked waiting-user.

DOCS TO UPDATE: ADR-018 (final decisions), INTERFACES.md, API.md, CONFIGURATION.md, COLAB.md, TELEMETRY_EVENTS.md if events changed. Bump front-matter versions and Changelog sections; CHANGELOG.md; PROGRESS.md.

COMMIT POLICY: run the gate checks locally first. If they pass, make grouped conventional commits on feat/production-v1 (one group per area, each ending with the session's attribution trailer) and push the branch; this prompt authorises that. Never tag, never force-push, never open or merge a pull request, never push to main or develop. Then report the CI run URL for the user to check (CI runs on pushes to feat/**; gh is not installed). If a gate check fails, do not commit the failing work as done: commit only what passes, mark the WP partial in the ledger and say so.

FINAL REPORT: as in the Common header, plus the list of WPs waiting on the user with the hand-over file for each.
```

## P2. Detection and attribution (Tiers 1 and 2)

```text
Follow the Common header in docs/process/PROMPT_PACK.md section 0 (read it first), including the progress ledger, the user-step protocol and the commit policy.

PHASE P2: M3 completion: detection and attribution (Tier 1 and Tier 2). Execute the WHOLE phase in this session, in the order given, without waiting for me between stages.

GOAL: Exact and fast spectrum, detection of untargeted attacks, attack attribution, calibrated TinyLlama policy, a multi-seed DistilBERT protocol with intervals, baselines and an aggregation audit. This is the 40 percent checkpoint package.

WORK PACKAGES (IDs are those of docs/process/IMPLEMENTATION_PLAN.md; read their rows first):
P2-01, P2-03, P2-04 (engine, Tier 1); P2-05, P2-06, P2-07, P2-11 (evaluation, Tier 1); P2-02, P2-08, P2-09, P2-10 (Tier 2).

PRECONDITION (previous gate): gate P1 passed for the code parts (causal-LM path, import-run, lab-PC scripts); TinyLlama honest rounds from the lab PC are needed only for P2-06 and may arrive later. Check it before starting; if it fails, stop and report exactly what is missing.

START: read docs/process/PROGRESS.md (create it if it does not exist, as described in the Common header), mark this phase's WPs todo or resume from the first WP that is not done.

EXECUTION ORDER: stage 1 P2a engine (P2-01, P2-03, P2-04); stage 2 P2b preparation (prereg, configs and hand-over for P2-06, timing of P2-07); stage 3 P2c (P2-02, P2-08, P2-09, P2-10); stage 4 P2b analysis, runs, generator and targets (P2-05, P2-07, P2-11, and P2-06 ingestion if the files are back).

Sequencing note: do P2-01, P2-03 and P2-04 first because the evaluation depends on them. Immediately after P2-04 is frozen on development seeds, write the P2-06 pre-registration, configs and the lab-PC hand-over (the user can start the GPU runs while you continue). Start the P2-07 timing run in the background early. Then do P2c (sketch, baselines, aggregation audit, ablation) while long runs are in flight, and finish with the P2b analysis, generator and make targets once results are available.

USER STEPS IN THIS PHASE: H4 TinyLlama null calibration and held-out attack runs on the lab PC (P2-06); long DistilBERT runs may also be moved to the lab PC if the laptop cannot finish them (decide from the timing run).

=== STAGE: P2a detection engine and attribution (P2-01, P2-03, P2-04) ===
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

=== STAGE: P2b evaluation, calibration, v3 protocol (P2-05, P2-06, P2-07, P2-11) ===
READ FIRST: docs/results/prereg/TEMPLATE.md, ADR-008, docs/results/RESULTS.md (E-1, E-2, E-3 methods), delora-engine/src/delora_engine/evaluation/{detection,global_eval}.py, delora-lab/src/delora_lab/{runner,calibrate,report}.py, Makefile targets (holdout, e1, e2, e3, report).

P2-05 Attribution evaluation (Waqar).
1. New delora_engine/evaluation/stats.py: Wilson interval for proportions and a percentile bootstrap (fixed seed, at least 10000 resamples) for means and AUROC, with unit tests against known values.
2. New delora_engine/evaluation/attribution.py: read ground truth only here via the existing label loader (ADR-006); map attack names to payload classes (backdoor to backdoor_like, noise to noise_like, sign_flip to sign_flip_like, honest to none); build the confusion matrix over honest, backdoor, noise, sign-flip and unknown; per-class precision and recall with Wilson intervals; ring-versus-lone accuracy against the true colluding group; time to first flag. Unknown is reported as its own column, never silently dropped.
3. Pre-register the attribution evaluation: development seeds used for fitting in P2a, disjoint held-out seeds, ratios 0.2, 0.4, 0.6, attacks backdoor, noise, sign-flip, alphas as in E-2. Run the held-out scoring once after the rules are frozen. Publish the matrix even if poor.

P2-06 TinyLlama calibration (agent prepares, USER runs).
1. Prepare a config and a pre-registration for the null calibration on honest TinyLlama rounds (as E-1) and for held-out attack runs at the reduced size from the P1-01 measurement; extend delora_lab/calibrate.py so it writes policies/tinyllama.yaml with the calibration method recorded.
2. USER STEP (waiting-user): run the calibration and attack runs with scripts/lab_pc on the lab-PC GPU and return the bundles; write the hand-over file with exact commands and continue with the other WPs.
3. After the return: import, calibrate, write the calibrated policy version, run the held-out scoring, generate the E-2 style table for TinyLlama.

P2-07 DistilBERT v3 protocol.
1. Time one configuration end to end (rounds, seeds) with the real code and report the time. Choose rounds (more than 3) and seeds (at least 5) so the total fits; if it does not fit on this laptop, split the work and say which part needs the lab PC.
2. Pre-register first, then run in the background as a monitored task, writing manifests. Produce per-round curves and intervals for every headline number.

P2-11 Reports and targets.
Add generator sections for attribution, TinyLlama results and the v3 protocol; add Makefile targets attribution and llm-run (document in CONFIGURATION.md and README); make report must reproduce every number from the manifests. Update docs/results/RESULTS.md only through the generator.

CONSTRAINTS: held-out data is scored once per frozen configuration; no retuning; criteria not met are reported as not met; failed or unfinished runs are published.

ACCEPTANCE (gate P2, the 40 percent checkpoint): attribution confusion matrix with intervals on held-out seeds; TinyLlama calibrated policy and a held-out table; DistilBERT v3 with intervals; make report reproduces everything; checks pass.

=== STAGE: P2c sketch, baselines, aggregation audit, ablation (P2-02, P2-08, P2-09, P2-10, Tier 2) ===
READ FIRST: ADR-015, delora-engine/src/delora_engine/aggregation/{base,fedavg,robust,planned}.py, delora-api/src/delora_api/capabilities.py (aggregator catalogue), delora-lab runner comparison code, docs/process/RELATED_WORK.md, docs/results/RESULTS.md (V-1).

P2-02 Random-projection sketch (Shahbaz). Implement a seeded Gaussian or sparse random projection of the client matrix for very large adapters, as an optional representation beside the exact path. Test: pairwise cosine distortion on TinyLlama-size synthetic adapters (1,126,400 parameters at rank 8) is within the bound you derive from the Johnson-Lindenstrauss lemma for the chosen dimension, and report the measured distortion. State where it is used (large adapters only) and keep exact as the default.

P2-08 Baselines (Waqar). Replace the stubs in aggregation/planned.py and remove the stubs once implemented: (a) Multi-Krum per Blanchard et al., NeurIPS 2017 (select m updates with the smallest sum of squared distances to the n-f-2 nearest neighbours, average them); (b) FoolsGold per Fung, Yoon and Beschastnikh, RAID 2020 (arXiv 1808.04866): cosine similarity of historical update aggregates keyed by client_id, pardoning, logit-scaled weights; (c) FLTrust per Cao et al., NDSS 2021: trust score as ReLU of cosine to the server update, norm normalisation to the server update's norm. FLTrust needs a root update: use the coordinator's clean-data reference update already computed for ADR-012 (document this adaptation in the docstring and in ADR-015, because FLTrust's original server update is a gradient on a root dataset). Register them as comparison arms in the ADR-015 harness and the capabilities catalogue. Known-answer tests for each (a case where the answer is hand-computable, plus one where Sybils are identical and FoolsGold must down-weight them). Pre-register and run the comparison at ratios 0.2, 0.4, 0.6 on identical partitions and seeds as the firewall; publish attack success, clean accuracy, recall and false-positive rate. Do not claim superiority beyond what the table shows.

P2-09 Aggregation audit and product arm (Waqar). Measure the factor-averaging error on honest adapters: compare mean(B_i) mean(A_i) with mean(B_i A_i) as relative Frobenius error, per layer and overall, on the DistilBERT runs and on llama-tiny; record the result in ADR-015. Add an arm named product_mean_svd (mean of the products, truncated to rank r by SVD, split back into factors). Do not call it FedEx-LoRA, because FedEx-LoRA folds the residual into the frozen weights, which this lab does not do; say so in the docstring. Compare with and without the firewall in the harness and report clean accuracy and aggregation time.

P2-10 Ablation (Shahbaz). Pre-register and run an ablation of each score (peer, projected peer, spectral, norm bound, reference alignment) on the E-2 held-out setup: recall and false-positive rate with each score removed. Publish the table.

ACCEPTANCE: comparison table at 20, 40, 60 percent on identical partitions and seeds; audit finding in ADR-015; ablation table; known-answer tests pass; checks pass.

PHASE GATE (P2). All of these must hold before you report the phase as done:
- E-4 re-run reports NFR-1 as met or unmet; exact path matches the dense path in tests.
- Pre-registered recall and false-positive numbers for noise and sign-flip with honest FPR reported; policy version bumped; verdicts byte-identical with new features disabled.
- Attribution unit tests pass and verdicts are byte-identical with attribution on and off; attribution confusion matrix with intervals on held-out seeds exists (once rules are frozen and run once).
- DistilBERT v3 results with at least 5 seeds and intervals; baselines table at 20, 40 and 60 percent on identical partitions and seeds; ablation table; aggregation audit in ADR-015.
- make attribution, make llm-run and make report work; checks pass. The TinyLlama calibrated policy and held-out table close after the user returns H4.

DOCS TO UPDATE: ADR-017 (accepted with the final rules and outcome), ADR-010/012 follow-up or ADR-021, ADR-015, INTERFACES.md, CONFIGURATION.md, policies/*.yaml, RESULTS.md only through the generator. Bump front-matter versions and Changelog sections; CHANGELOG.md; PROGRESS.md.

COMMIT POLICY: run the gate checks locally first. If they pass, make grouped conventional commits on feat/production-v1 (one group per area, each ending with the session's attribution trailer) and push the branch; this prompt authorises that. Never tag, never force-push, never open or merge a pull request, never push to main or develop. Then report the CI run URL for the user to check (CI runs on pushes to feat/**; gh is not installed). If a gate check fails, do not commit the failing work as done: commit only what passes, mark the WP partial in the ledger and say so.

FINAL REPORT: as in the Common header, plus the list of WPs waiting on the user with the hand-over file for each.
```

## P3. Stage 2, merge, adaptive attacker (Tier 2)

```text
Follow the Common header in docs/process/PROMPT_PACK.md section 0 (read it first), including the progress ledger, the user-step protocol and the commit policy.

PHASE P3: M4: Stage 2, probation, in-the-loop merge, adaptive attacker (Tier 2). Execute the WHOLE phase in this session, in the order given, without waiting for me between stages.

GOAL: Stage 2 temporal memory so BLOCK exists, probation, the firewall-in-the-loop trimmed-mean merge, an implemented adaptive attacker, and their pre-registered evaluation including the honest false-BLOCK rate.

WORK PACKAGES (IDs are those of docs/process/IMPLEMENTATION_PLAN.md; read their rows first):
P3-01, P3-02, P3-03, P3-06 (Stage 2 and merge); P3-04 (adaptive attacker); P3-05 (evaluation).

PRECONDITION (previous gate): gate P2 passed (attribution frozen and evaluated, calibrated policies exist for DistilBERT; baselines available). Check it before starting; if it fails, stop and report exactly what is missing.

START: read docs/process/PROGRESS.md (create it if it does not exist, as described in the Common header), mark this phase's WPs todo or resume from the first WP that is not done.

EXECUTION ORDER: stage 1 P3a (P3-01, P3-02, P3-03, P3-06), stage 2 P3b (P3-04, P3-05). Resolve ADR-019's two open design questions before any Stage 2 code.

USER STEPS IN THIS PHASE: long evaluation runs that the laptop cannot finish go to the lab PC through a hand-over file.

=== STAGE: P3a Stage 2, probation, in-the-loop merge (P3-01, P3-02, P3-03, P3-06) ===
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

=== STAGE: P3b adaptive attacker and Stage 2 evaluation (P3-04, P3-05) ===
READ FIRST: delora-client/src/delora_client/attacks/{base,adaptive,backdoor,noise}.py, delora-common/src/delora_common/config.py (AttackSettings), delora-api/src/delora_api/capabilities.py (attack catalogue), docs/requirements/THREAT_MODEL.md, the Shejwalkar et al. pitfalls paper (arXiv 2108.10241) checklist.

P3-04 Adaptive attacker. Replace the placeholder (it raises today). Threat model: a white-box attacker who knows the pipeline (Stage 0 to 2, the policy structure, the thresholds) but not honest clients' data. Parameters added to AttackSettings (additive, with defaults that keep current behaviour): a budget, and four tactics that can be combined: (a) decorrelation: project the poisoned update off the ring's mean direction and add per-client noise orthogonal to it until pairwise cosine reaches a target; (b) norm matching to an estimate of the cohort median; (c) spreading: attack only in some rounds or at a reduced strength; (d) sleepers: identities behave honestly for s rounds, then attack. The budget bounds how far the malicious update may move from an honest-looking update, in relative norm. Mark the attack implemented and expose its parameters in the capabilities catalogue and the Studio scenario builder (additive fields, schema regenerated).
Tests: with zero budget it equals the plain attack; with the tactics enabled the ring's pairwise cosine falls toward the target; norm matching holds; sleepers are honest until round s.

P3-05 Pre-registered evaluation. Hypotheses: Stage 2 blocks persistent rings; adaptive tactics reduce recall in a measurable way as the budget grows. Seeds: development and held-out. Metrics: time to first BLOCK, honest false-BLOCK rate with a Wilson interval, recall at ratios 0.2, 0.4, 0.6, attack success versus budget for each tactic, attribution accuracy for adaptive attackers. Compare with the baselines from P2c where they apply. Time one run first and size the matrix to fit; heavy parts go to the lab PC through scripts/lab_pc and a hand-over file. Publish all results, including those where the adaptive attacker wins.

ACCEPTANCE: BLOCK issued in pre-registered runs with a measured honest false-BLOCK rate and interval; attack success versus budget reported; checks pass.

PHASE GATE (P3). All of these must hold before you report the phase as done:
- BLOCK appears in a pre-registered multi-round run; the honest false-BLOCK rate is reported with a Wilson interval; time to first BLOCK reported.
- The adaptive attack is implemented, exposed in the capabilities catalogue and the Studio builder (additive), and attack success versus budget is reported for each tactic.
- Golden verdicts with Stage 2 disabled are byte-identical; history survives a restart; probation test passes; checks pass.

DOCS TO UPDATE: ADR-019 (accepted with final parameters procedure), INTERFACES.md, API.md, UI_GUIDE.md, THREAT_MODEL.md (adaptive attacker), RESULTS.md only through the generator. Bump front-matter versions and Changelog sections; CHANGELOG.md; PROGRESS.md.

COMMIT POLICY: run the gate checks locally first. If they pass, make grouped conventional commits on feat/production-v1 (one group per area, each ending with the session's attribution trailer) and push the branch; this prompt authorises that. Never tag, never force-push, never open or merge a pull request, never push to main or develop. Then report the CI run URL for the user to check (CI runs on pushes to feat/**; gh is not installed). If a gate check fails, do not commit the failing work as done: commit only what passes, mark the WP partial in the ledger and say so.

FINAL REPORT: as in the Common header, plus the list of WPs waiting on the user with the hand-over file for each.
```

## P4. Contracts (Tier 2)

```text
Follow the Common header in docs/process/PROMPT_PACK.md section 0 (read it first), including the progress ledger, the user-step protocol and the commit policy.

PHASE P4: M5: contracts (Tier 2). Execute the WHOLE phase in this session, in the order given, without waiting for me between stages.

GOAL: Specified, hardened and well-tested contracts that can settle BLOCK clients: chainId in the commitment, bounded loops, an on-chain honest set, pooled single-pass redistribution, a separate arbiter with a deadline, a timelock for parameters, fuzz and invariant tests, Slither, coverage, gas, deployment artefacts and a chain threat model.

WORK PACKAGES (IDs are those of docs/process/IMPLEMENTATION_PLAN.md; read their rows first):
P4-01..P4-07 (contracts, tests, deploy) and P4-08 (threat model and pause decision).

PRECONDITION (previous gate): gate P3 passed or at least ADR-019 proposed and ADR-020 drafted (the contracts do not need Stage 2 to be built, but only BLOCK clients are ever reported). Foundry is at $HOME/.foundry/bin. Check it before starting; if it fails, stop and report exactly what is missing.

START: read docs/process/PROGRESS.md (create it if it does not exist, as described in the Common header), mark this phase's WPs todo or resume from the first WP that is not done.

EXECUTION ORDER: stage 1 P4-01 spec and ADR-020 first, then P4-02..P4-07 as in the stage text, then stage 2 P4-08.

USER STEPS IN THIS PHASE: none.

=== STAGE: P4 contracts (P4-01..P4-07) ===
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

=== STAGE: P4-08 chain and bridge threat model, pause decision (Tier 2) ===
After the contract work above:
1. Add a chain and bridge section to docs/requirements/THREAT_MODEL.md (and link it from docs/security/): assets, actors and trust boundaries; threats with a control and a test or a stated residual risk each: reporter key compromise, arbiter key compromise, a false BLOCK leading to a false slash, appeal griefing (and the deadline default), commit front-running and copying, chain reorganisation, replay across chains, loss of a key, malicious token or receiver (reentrancy), participant-cap denial of service, timelock misconfiguration, bridge crash and duplicate sends. Use STRIDE like THREAT_MODEL_CONSOLE.md. Name the Foundry test or the later integration test that covers each control; if none exists yet, add it or mark it as a P5 test.
2. Evaluate an emergency pause (OpenZeppelin Pausable on report execution and appeals only, never on withdrawals of unslashed stake) against the added trust it puts in the pauser. Record the decision and rationale in ADR-020; implement it only if adopted and then with tests.
Acceptance: every threat row has a control and a test or a stated residual risk; ADR-020 records the pause decision.

PHASE GATE (P4). All of these must hold before you report the phase as done:
- forge test, fuzz and invariants green in CI; coverage and gas reported; no unexplained Slither finding.
- The deploy script runs from a clean checkout on Anvil and writes deployments/<chainId>.json; A5, A7 and A11 closed in AUDIT_FINDINGS.md.
- The CI contracts job (forge build, test, fmt check, Slither) is added to .github/workflows/ci.yml and passes locally as far as possible (no Docker needed).
- THREAT_MODEL chain section complete.

DOCS TO UPDATE: docs/architecture/CONTRACTS.md, ADR-020 (contract part accepted), AUDIT_FINDINGS.md, THREAT_MODEL.md, REQUIREMENTS traceability. Bump front-matter versions and Changelog sections; CHANGELOG.md; PROGRESS.md.

COMMIT POLICY: run the gate checks locally first. If they pass, make grouped conventional commits on feat/production-v1 (one group per area, each ending with the session's attribution trailer) and push the branch; this prompt authorises that. Never tag, never force-push, never open or merge a pull request, never push to main or develop. Then report the CI run URL for the user to check (CI runs on pushes to feat/**; gh is not installed). If a gate check fails, do not commit the failing work as done: commit only what passes, mark the WP partial in the ledger and say so.

FINAL REPORT: as in the Common header, plus the list of WPs waiting on the user with the hand-over file for each.
```

## P5. Bridge and live console (Tier 2)

```text
Follow the Common header in docs/process/PROMPT_PACK.md section 0 (read it first), including the progress ledger, the user-step protocol and the commit policy.

PHASE P5: M6: bridge and live console (Tier 2). Execute the WHOLE phase in this session, in the order given, without waiting for me between stages.

GOAL: The firewall settles on a real chain: the delora-bridge process, the chain and attack read models, and the live console (Chain page, Attack Monitor, 3D PCA, attribution columns), with an Anvil end-to-end integration test and a bridge runbook.

WORK PACKAGES (IDs are those of docs/process/IMPLEMENTATION_PLAN.md; read their rows first):
P5-01..P5-06, P5-13 (bridge and integration test); P5-07, P5-08 (API); P5-09..P5-12, P5-14 (console and docs); P5-15 (runbook); P5-16 (update files on IPFS with Pinata).

PRECONDITION (previous gate): gates P3 and P4 passed (BLOCK exists; hardened contracts with deployments/<chainId>.json). ADR-020 bridge part is final before code. Check it before starting; if it fails, stop and report exactly what is missing.

START: read docs/process/PROGRESS.md (create it if it does not exist, as described in the Common header), mark this phase's WPs todo or resume from the first WP that is not done.

EXECUTION ORDER: stage 1 P5a bridge and Anvil integration, stage 2 P5b read models, stage 3 P5c console (needs the bridge running locally to record fixtures), stage 4 P5-15 runbook and P5-16.

USER STEPS IN THIS PHASE: none. (Anvil runs locally; Docker is not needed for this phase.)

=== STAGE: P5a bridge (P5-01..P5-06, P5-13) ===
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

=== STAGE: P5b chain and attack read models (P5-07, P5-08) ===
READ FIRST: delora-api/src/delora_api/{routers,schemas,readers,projection,service,chain,events/broadcaster,events/payloads}.py, auth/roles.py (ROUTES and the test that fails for unclassified routes), docs/architecture/API.md (IF-API-15, 18, 19), TELEMETRY_EVENTS.md, ADR-006, delora-engine evaluation/detection.py, the Studio designated-role storage (delora-api/src/delora_api/studio).

P5-07 Chain read model (IF-API-20).
Endpoints (role Viewer or above): GET /api/v1/chain/rounds (paged, filter by run), GET /api/v1/chain/rounds/{run_id}/{round_id} (phase timeline, per-client commitment and reveal status, report hash, dispute deadline, outcome), GET /api/v1/chain/slashes (burned, redistributed, per attacker address, stake before and after, transaction hashes, explorer links from the network table). All response models declared; operation ids stable; Problem responses for unknown ids. Events: chain.round.updated {run_id, round_id, phase}, chain.slash.executed {run_id, round_id, attackers, burned, redistributed} and emit the reserved chain.status.changed; add payload models and the JSON schemas in TELEMETRY_EVENTS.md as that doc is generated or maintained today (read how). The API relays bridge rows to the broadcaster the way it relays worker rows (ADR-013); no polling of the chain. /chain/status keeps working and gains the contract addresses from deployments if configured (additive). Tests with rows inserted directly into the tables; role table updated; make openapi and make api-types.
P5-08 Attack read model (IF-API-21).
GET /api/v1/runs/{run_id}/attacks returns per round: the attack type and parameters from the run or scenario config; attackers present (designated roles from lab labels or the Studio DB); clients flagged per verdict; per-round recall and false-positive rate computed with the existing detection functions; attack success and clean accuracy from the lab results; each client's attribution (suspected attack, ring, first flagged round, top layers, confidence) next to the actual attack where ground truth is permitted (ADR-006: the engine never sees it; this read model joins it on the API side); time to first detection; slashed stake per client when chain rows exist. Role: same role as the existing endpoints that expose designated roles (read roles.py) and no lower. Replay and imported runs work the same.
Tests: a recorded run in the test fixtures, a Studio session, a run without chain rows, role denial, and a check that attribution fields equal the audit log values.

ACCEPTANCE: the route-classification test passes; OpenAPI snapshot and schema.d.ts regenerated; docs API.md (IF-API-20 and 21) and TELEMETRY_EVENTS.md updated; checks pass.

=== STAGE: P5c console (P5-09, P5-10, P5-11, P5-12, P5-14) ===
READ FIRST: docs/ui/UI_GUIDE.md, docs/ui/README.md, delora-dashboard/src/app/routes.ts, src/api/queries.ts and the generated schema.d.ts, src/pages/{ChainPage,SpectralPage,ClientsPage,StudioSessionPage}.tsx, src/components/{chain,spectral,clients,round,charts,studio,shared}, src/test/msw/handlers.ts, scripts/record-fixtures.ts, scripts/check-no-literals and check-single-theme, playwright.config.ts, package.json (existing chart libraries).

P5-09 Chain page. Add: a round phase timeline (commit, reveal, report, dispute with a countdown computed from the API's deadline and the browser clock, execute); a commitments and reveals table per client with status; the report (hash, flagged clients); slashing events (burned, redistributed, per attacker, stake before and after); explorer links on a public network; the existing simulated and network watermarks; live updates from the chain.* events with the existing refetch-on-event pattern (never draw numbers straight from an event, ADR-008). Empty, loading and error states like the other pages.
P5-10 Attack Monitor. New route /attacks (routes.ts entry with the access key getRunAttacks) and page AttacksPage with components under src/components/attacks/: a client-by-round matrix (cell = verdict with text and icon, not color alone; marker for designated attackers where the API returns them); a per-round KPI strip (recall, false-positive rate, attack success, clean accuracy) from the API; an attack configuration panel; a suspected-versus-actual attack column with correct and incorrect marks from the API; time to first detection; slashed stake per client; live updates over the WebSocket; a Replay tag for imported runs. Replace attackers={null} in the Studio session page with the designated roles where the API returns them for the user's role. Keyboard navigation and screen-reader table semantics for the matrix.
P5-11 Spectral additions (FR-12). A 3D PCA of the client updates coloured by verdict, plus scree and a verdict log, using the existing Stage 1 report data from the API. Check package.json first and prefer libraries already present; if a 3D library must be added, justify its bundle size and keep the page within the existing performance spec. Provide a 2D projection and a data table as the accessible alternative, respect reduced-motion, and keep the single theme.
P5-12 Attribution in Clients and Spectral. Add the attribution columns (suspected attack, coordination, confidence, first flagged round) to the Clients table and the spectral client detail; unknown is shown as unknown.
P5-14 Tests and docs. Record fixtures from the real API with the bridge and Anvil running (chain rounds, slashes, attacks) with the recorder's hostname scrub; MSW handlers; Vitest for every new component and hook; Playwright flows for the Chain page and the Attack Monitor including a live round; axe and keyboard specs extended; visual baselines regenerated only for new pages; update UI_GUIDE.md, docs/ui/README.md, API.md and TELEMETRY_EVENTS.md as needed.

ACCEPTANCE (gate P5): on Anvil a 10-client round with 4 attackers runs from training to slash and the Chain page and Attack Monitor update without a manual refresh; a second bridge run adds no duplicate rows in the UI; make dashboard-lint, dashboard-test, dashboard-e2e, api-types-check pass; no literal-number lint failures.

=== STAGE: P5-15 bridge runbook (Tier 2) ===
After the bridge, API and console work: write docs/ops/BRIDGE_RUNBOOK.md and link it from RUNBOOK.md. Procedures, each tried once on Anvil with the result recorded: rotating the owner, reporter, arbiter and client keys (including the timelock path), recovering a stuck or failed step, replacing a pending transaction (speed up and cancel with the same nonce), behaviour and recovery during a chain outage, switching networks (Anvil to Sepolia) with a fresh database state, the arbiter's appeal procedure with the CLI, and a safe stop and restart of the bridge mid-round. Include what to check in the Chain page and in delora-bridge status after each procedure.
Acceptance: every procedure was run on Anvil and its result is written in the runbook.

PHASE GATE (P5). All of these must hold before you report the phase as done:
- On Anvil a 10-client round with 4 attackers runs from training to slash; a second bridge run sends no duplicate transactions; killing the bridge mid-round and restarting completes it; an appeal path with the arbiter works by CLI.
- The Chain page and Attack Monitor update without a manual refresh; no duplicate rows after a second run.
- Route-classification test passes; OpenAPI and schema.d.ts regenerated; make dashboard-lint, dashboard-test, dashboard-e2e, api-types-check pass; the Anvil integration test is wired into CI (Foundry installed in the job).
- No key material appears in logs, errors or test output (tests assert it).

DOCS TO UPDATE: ADR-020 (accepted), API.md IF-API-20 and IF-API-21, TELEMETRY_EVENTS.md, UI_GUIDE.md, docs/ui/README.md, CONFIGURATION.md and .env.example (bridge variables), RUNBOOK.md, BRIDGE_RUNBOOK.md. Bump front-matter versions and Changelog sections; CHANGELOG.md; PROGRESS.md.

COMMIT POLICY: run the gate checks locally first. If they pass, make grouped conventional commits on feat/production-v1 (one group per area, each ending with the session's attribution trailer) and push the branch; this prompt authorises that. Never tag, never force-push, never open or merge a pull request, never push to main or develop. Then report the CI run URL for the user to check (CI runs on pushes to feat/**; gh is not installed). If a gate check fails, do not commit the failing work as done: commit only what passes, mark the WP partial in the ledger and say so.

FINAL REPORT: as in the Common header, plus the list of WPs waiting on the user with the hand-over file for each.
```

## P6. Sepolia and deployable (Tier 2)

```text
Follow the Common header in docs/process/PROMPT_PACK.md section 0 (read it first), including the progress ledger, the user-step protocol and the commit policy.

PHASE P6: Sepolia and deployable (Tier 2). Execute the WHOLE phase in this session, in the order given, without waiting for me between stages.

GOAL: A service that one person can install and operate: images, compose with the chain and observability profiles, CI proof (compose smoke, ZAP, audits, contracts), release workflow with SBOM, INSTALL.md, timed drills, load and chaos numbers, alerts, licences and notices, and one recorded run on Arbitrum Sepolia.

WORK PACKAGES (IDs are those of docs/process/IMPLEMENTATION_PLAN.md; read their rows first):
P6-02, P6-03, P6-04, P6-05 (containers, compose, CI, release); P6-06, P6-07, P6-08, P6-09 (install guide, drills, observability, load, outside install); P6-10 (alerting); P6-11 (licences and notices); P6-01 (Sepolia).

PRECONDITION (previous gate): gates P1 to P5 passed (the bridge and chain profile exist, the Anvil integration test passes). Check it before starting; if it fails, stop and report exactly what is missing.

START: read docs/process/PROGRESS.md (create it if it does not exist, as described in the Common header), mark this phase's WPs todo or resume from the first WP that is not done.

EXECUTION ORDER: stage 1 P6b (P6-02..P6-05), stage 2 P6c (P6-06, P6-07, P6-08, prepare P6-09), stage 3 P6-10 alerting, stage 4 P6-11 licences (hand-over for the licence choice), stage 5 P6a Sepolia (runbook and hand-over, execute on ingest).

Sequencing note: Docker is needed to verify most of this phase. If docker is missing, write everything, validate what can be validated (YAML parse, shellcheck, hadolint if available, promtool if available), and mark the Docker-dependent acceptance items waiting-user with a hand-over that lists the exact commands; the CI jobs verify them on push. P6-01 (Sepolia) needs the user's keystore, funds and an explorer key: prepare the runbook and hand-over first, run it in an 'Ingest P6-01' session. Never ask for or accept keys or passphrases in the chat; the user sets environment variables and a keystore path.

USER STEPS IN THIS PHASE: Docker install (P0-02), the outside tester (P6-09), the licence choice (P6-11), the Sepolia keystore, funds and explorer key (P6-01).

=== STAGE: P6b containers, compose, CI, release (P6-02, P6-03, P6-04, P6-05) ===
READ FIRST: docs/ops/CONFIGURATION.md, RUNBOOK.md, BACKUP.md, docs/security/THREAT_MODEL_CONSOLE.md (CSP header), docs/architecture/adr/ADR-016, .github/workflows/ci.yml, delora-api/src/delora_api/{__main__,settings}.py, deploy/observability/, scripts/zap_no_high.py and .zap/ rules, pyproject files (the torch CPU index, the gpu extra), delora-dashboard/package.json and vite config.

P6-02 Images. deploy/docker/api.Dockerfile: one image for the api, worker and bridge commands (python -m delora_api, python -m delora_worker, python -m delora_bridge), built with uv from the lock file (uv sync --frozen), multi-stage, non-root user, HEALTHCHECK against /api/v1/healthz, read-only root filesystem friendly, no secrets in layers. deploy/docker/web.Dockerfile: Node build with VITE_API_URL=/ then static files on nginx. .dockerignore excluding .venv, node_modules, runs, data, backups, .git, .zap. Measure and record the image sizes; the worker pulls torch and transformers, so size is expected to be large; do not guess it.
P6-03 Compose. deploy/compose.yml with profiles: default (postgres, api, worker, proxy), chain (anvil, one-shot contract deploy writing deployments to a volume, bridge), observability (prometheus and grafana from deploy/observability). Healthchecks with depends_on condition service_healthy; named volumes for Postgres, runs, backups; the API entrypoint runs python -m delora_api db upgrade before serving; secrets from an .env file or Docker secrets (document both; DELORA_SECRET_KEY and the database password are required and have no defaults). nginx: proxy_set_header Host $host, forwarded client IP, the console CSP header, HSTS, gzip, timeouts, websocket upgrade for /api/v1/ws, request size limits; TLS from mounted certificate files with a documented self-signed path for labs; DELORA_COOKIE_SECURE=true; FORWARDED_ALLOW_IPS set to the proxy network; /metrics not exposed through the proxy. Makefile targets up, down, logs, up-chain, up-obs. README quick start updated.
P6-04 CI. Extend .github/workflows/ci.yml with jobs: docker (build images; compose up --wait; probe healthz and readyz through the proxy; create the first admin with the password on stdin from a generated random value, never printed; run Playwright auth.spec against the stack; run one Anvil round through the bridge with the chain profile), zap (baseline scan of the running stack using the existing zap_no_high logic), audit (pip-audit, npm audit with a high threshold, Trivy image scan, gitleaks), contracts (if P4 did not already add it). Pin third-party actions by full commit SHA or at least a major version, and check the current versions on their repositories instead of using remembered ones. Upload ZAP and Trivy reports as artefacts. Fix findings; each accepted finding is documented with a reason and an expiry in docs/security/.
P6-05 Release workflow. .github/workflows/release.yml on workflow_dispatch and on a version tag: build and push images to GHCR with an SBOM attestation and provenance, attach the SBOM to the release. Do NOT create a tag. Dry-run on a test branch through workflow_dispatch with push disabled and report the result.

CONSTRAINTS: never commit generated secrets; no latest tags in compose; document every port; the stack is one Linux host, not high availability, not Kubernetes, not audited.

ACCEPTANCE: make up is healthy locally (if Docker exists) and in CI; the compose smoke, ZAP, audit and contracts jobs are green on the pushed branch; the release dry run builds images and an SBOM.

=== STAGE: P6c install guide, drills, observability, load, outside install (P6-06, P6-07, P6-08, P6-09) ===
READ FIRST: docs/ops/{RUNBOOK,BACKUP,CONFIGURATION}.md, deploy/compose.yml, deploy/observability/, delora-api/src/delora_api/ops, docs/requirements/REQUIREMENTS.md NFRs.

P6-06 INSTALL.md at the repository root and docs/ops/INSTALL.md pointer: requirements, ports, .env fields (names and meaning, no values), TLS options, first admin creation with the password on stdin, upgrade and rollback procedure (image tags, migration direction, restoring a backup before an upgrade), supported topology and limits (one Linux host with Docker; not high availability, not Kubernetes, not audited, not mainnet). Then on the compose stack perform and TIME: a backup and restore drill (delora-admin backup and restore; verify data after), an upgrade drill and a rollback drill. Record commands, durations and results in docs/ops/DRILLS.md. Failures are written down and fixed.
P6-07 Verification of open I-34 items: run the I-34 tests against PostgreSQL in the compose stack; start Prometheus and confirm the targets are up with the DELORA_METRICS_TOKEN; load the Grafana dashboard JSON in the observability profile and confirm provisioning and that each of the 12 panels renders data (use the Grafana HTTP API from a script); fix configs or JSON where they fail. Record results in docs/ops/RUNBOOK.md.
P6-08 Load and chaos (I-37). k6 scripts under deploy/k6/ for login, read endpoints, WebSocket subscribers and the enqueue path with a stated number of virtual users chosen from what the host can run; measure p50, p95 and p99 latencies and error rate; chaos checks: kill the worker mid-job, restart the database, stop the bridge mid-round, fill the disk meter threshold, send a malformed WebSocket frame; each check states the expected behaviour first and the observed result after. Record everything in docs/ops/PERFORMANCE.md with host specifications. No claim without a measured number.
P6-09 Outside install (USER step). Write a one-page script for an outside tester (a classmate or lab colleague): a clean Linux VM, only INSTALL.md, no help. The user conducts it and returns the tester's notes. The agent then fixes every point where they got stuck and repeats the drill if needed.

ACCEPTANCE (gate P6): make up green in CI; INSTALL.md followed by an outside person succeeds; drills, performance and chaos documented with measured numbers; checks pass.

=== STAGE: P6-10 alerting (Tier 2) ===
Read delora-api/src/delora_api/ops/metrics.py and deploy/observability/prometheus.yml first; every alert must use a metric that really exists (add the bridge metrics if P5 did not, behind the same per-app registry and token). Create deploy/observability/alerts.yml with Prometheus alerting rules: API down, no worker online, job queue backlog older than a threshold, disk usage above the System page's threshold, failed or parked bridge steps, high 5xx rate, readiness failing. Choose thresholds from measured behaviour in the P6-08 load test and state the measurement; do not invent them. Reference the rules file from prometheus.yml (rule_files). Validate with promtool check rules (use the prom/prometheus image in CI or the binary if installed; if neither is available locally, validate in CI and say so). Add a test or script that fires each alert once against a running stack (stop the worker, fill the queue, and so on) in the observability profile and records the result. Document log rotation and retention for the compose logging driver and for the API's JSON logs in docs/ops/RUNBOOK.md.
Acceptance: promtool passes and each alert fired once with the result recorded.

=== STAGE: P6-11 licences and notices (Tier 2) ===
1. Licence decision is the USER's. Write docs/process/handover/P6-11.md: list the realistic options (a permissive open-source licence such as MIT or Apache-2.0, a copyleft licence, or all rights reserved because this is a university client project) with one-line consequences, point out that the institution's IP policy and the client agreement may decide it, and ask for the choice. Do NOT add a LICENSE file until the user has chosen; when the choice arrives (a later session, Ingest P6-11), add LICENSE and the licence fields in the package metadata (pyproject files and package.json).
2. scripts/gen_notices.py generates THIRD_PARTY_NOTICES.md from the lock files: Python (uv.lock, using a licence tool run from a temporary environment, for example pip-licenses), npm (production dependencies, for example license-checker), and the Foundry libraries (read each lib/*/LICENSE). Output is deterministic and committed; a CI step regenerates it and fails on drift.
3. docs/security/LICENSE_POLICY.md: allowed licence classes, classes that need review (for example weak copyleft), disallowed classes, and how an exception is recorded. CI fails on a disallowed or unknown licence.
4. docs/ai/MODEL_CARD.md and a data statement: models used (distilbert, TinyLlama and any second model), their licences and terms read from the official model pages (verify, do not rely on memory), the AG News dataset's terms, intended use, limits, evaluation summary linked to RESULTS, and the statement that adapters trained here carry the licences of their base models.
Acceptance: notices regenerate from a script and CI checks drift and licence classes; the model card cites sources; LICENSE exists only after the user chose.

=== STAGE: P6a Arbitrum Sepolia (P6-01) ===
USER STEPS: (1) create a fresh deployer account and an encrypted keystore outside the repository; (2) fund it from a public faucet (faucet limits are small and change; fund one account and let the bridge distribute); (3) provide a block-explorer API key as an environment variable for source verification; (4) never paste keys or passphrases into the chat.

AGENT STEPS
1. Write the runbook docs/ops/SEPOLIA.md: prerequisites, environment variables (names only), the deploy command (the P4 Sepolia script with the timelock delay chosen for a demo), verification command, bridge configuration (confirmations suitable for Sepolia, real window lengths of a few minutes), enrolment of a small cohort (for example 6 clients, 2 attackers: gas per transaction is small but ETH is scarce; compute the ETH needed from measured gas on Anvil and the chain's current gas price before asking the user to fund).
2. Execute with the user's keystore: deploy, verify source on the explorer, enrol, run one full round through the bridge (commit, reveal, report, dispute window, execute), confirm balances on chain, capture the transaction links.
3. Record the run in the console: the Chain page shows the explorer links; label it a testnet run with a valueless token.
4. Report real timings and costs. If the faucet or network blocks you, stop and report; Anvil remains the primary demo.

CONSTRAINTS: testnet only; the token has no value; no mainnet; the contracts are not audited and the docs say so; no key material in logs.

ACCEPTANCE: contracts verified on the explorer; one slash visible there and in the Chain page; the runbook reproduces the run.

PHASE GATE (P6). All of these must hold before you report the phase as done:
- make up is healthy locally (if Docker exists) and in CI; compose smoke, ZAP baseline, dependency, image and secret scans and the contracts job are green on the pushed branch; the release dry run builds images and an SBOM.
- INSTALL.md exists; backup and restore, upgrade and rollback drills are timed in docs/ops/DRILLS.md; PERFORMANCE.md has measured numbers with host specifications; alerts validated.
- THIRD_PARTY_NOTICES.md regenerates and CI checks it; the model card cites sources; LICENSE added only if the user chose.
- Sepolia: contracts verified on the explorer and one slash visible there and in the Chain page, when the user supplies keys and funds; otherwise marked waiting-user.
- The outside install by a person outside the team succeeded without help (waiting-user until reported).

DOCS TO UPDATE: INSTALL.md, docs/ops/{INSTALL,DRILLS,PERFORMANCE,SEPOLIA,RUNBOOK,CONFIGURATION}.md, docs/security/ (accepted findings, LICENSE_POLICY), docs/ai/MODEL_CARD.md, README quick start, CHANGELOG. Bump front-matter versions and Changelog sections; CHANGELOG.md; PROGRESS.md.

COMMIT POLICY: run the gate checks locally first. If they pass, make grouped conventional commits on feat/production-v1 (one group per area, each ending with the session's attribution trailer) and push the branch; this prompt authorises that. Never tag, never force-push, never open or merge a pull request, never push to main or develop. Then report the CI run URL for the user to check (CI runs on pushes to feat/**; gh is not installed). If a gate check fails, do not commit the failing work as done: commit only what passes, mark the WP partial in the ledger and say so.

FINAL REPORT: as in the Common header, plus the list of WPs waiting on the user with the hand-over file for each.
```

## P7. Matrix, applicability, defence (Tiers 2 and 3)

```text
Follow the Common header in docs/process/PROMPT_PACK.md section 0 (read it first), including the progress ledger, the user-step protocol and the commit policy.

PHASE P7: M7: matrix, applicability, defence (Tier 2 and Tier 3). Execute the WHOLE phase in this session, in the order given, without waiting for me between stages.

GOAL: Everything the defence and a client need at the end: the full reproducible matrix, standards mapping, thesis assets, interviews, the user guide, optional second model and Flower plug-in, the claims ledger, viva pack, rehearsed demo and the frozen verification list.

WORK PACKAGES (IDs are those of docs/process/IMPLEMENTATION_PLAN.md; read their rows first):
P7-01, P7-05, P7-07, P7-09 (Tier 2 build); P7-04 (interviews); P7-06, P7-08 (ledger, viva, freeze); P7-02 (second model, Tier 3); P7-03 (Flower plug-in, Tier 3).

PRECONDITION (previous gate): gates P1 to P6 passed (all attacks, Stage 2, baselines, attribution, bridge, deployable stack). Check it before starting; if it fails, stop and report exactly what is missing.

START: read docs/process/PROGRESS.md (create it if it does not exist, as described in the Common header), mark this phase's WPs todo or resume from the first WP that is not done.

EXECUTION ORDER: interview guide first (P7-04), then P7-01, P7-05, P7-07, P7-09, then Tier 3 (P7-02, P7-03), then P7-06 and P7-08.

Sequencing note: start P7-04 first (it costs the user calendar time): write the interview guide and hand-over, then continue. Then P7-01 and P7-05 and P7-07, P7-09, the Tier 3 items (P7-02 second model, P7-03 Flower plug-in), and last P7-06 and P7-08 (claims ledger, viva pack, freeze) because they depend on everything else. The freeze must not tag; propose the tag and release notes and wait for approval.

USER STEPS IN THIS PHASE: interviews (P7-04), the lab-PC full-profile matrix and the second-model run (P7-01 full profile, P7-02), the rehearsals and viva confirmation (P7-06), final approval of the tag (P7-08).

=== STAGE: P7b interviews, claims ledger, viva pack, freeze (P7-04, P7-06, P7-08) ===
P7-04 Interviews (start early, in parallel with other phases). Prepare docs/process/INTERVIEW_GUIDE.md: purpose, who to ask (a federated NLP lab member, a data team member at a bank or hospital, an MLOps engineer who uses third-party adapters), a short consent and anonymisation note (names removed, no employer names unless permitted), the question list (what evidence would convince them the firewall is safe, what failure would be unacceptable, what deployment constraints they have, what they do today against poisoned updates, what they think of on-chain penalties and false slashes), and a one-page template for results. After the user returns notes, write the one-page requirements delta and extract at most two quotes with permission; do not invent quotes.
P7-06 Claims ledger and viva pack.
1. docs/process/CLAIMS_LEDGER.md: every claim made in the report, slides and README, with the evidence (RESULTS section, test name, ADR, CI run, manifest) and a status measured, designed or planned. Remove or reword any claim without evidence. Include the "say and do not say" lists from the plan section 8.
2. docs/process/VIVA_PACK.md: the hard questions (why not median or trimmed mean, the recall at 20 percent, small evaluation, comparison with FedGraph FLAME FLTrust, untargeted attacks, adaptive attackers, why blockchain, who decides a slash, false slashes, audit status, privacy and the coordinator seeing updates, why LoRA, scaling to larger models, what the client must provide, how numbers are reproduced, what attribution can and cannot say, what the TinyLlama replay is) with short answers that quote the final numbers from the manifests and state limits plainly.
3. The demo script (about 8 minutes) with a recorded fallback for each step and an offline path from the recorded fixtures; rehearse twice from a clean make up (USER step; the agent runs the technical rehearsal and fixes what breaks).
P7-08 Freeze. Run the full verification list: make lint, typecheck, test, docs-check, dashboard-lint, dashboard-test, dashboard-e2e (including auth.spec against the compose stack), forge test, the CI run on the branch, make up, the outside-install notes, the demo twice. Reconcile CHANGELOG, README, docs/README and RESULTS. Report every failure plainly. Do not tag; propose the tag and release notes and wait for approval.

ACCEPTANCE (gate P7): every number in the report comes from a generated file; every claim maps to evidence; both members can answer the viva questions without notes (user confirms); the freeze list is run and reported.

=== STAGE: P7a matrix, standards mapping, thesis assets (P7-01, P7-05, P7-07) ===
READ FIRST: docs/requirements/REQUIREMENTS.md FR-13, docs/results/RESULTS.md and manifests, delora-lab/src/delora_lab/{runner,report}.py, Makefile targets (experiments, report), docs/process/RELATED_WORK.md, docs/requirements/THREAT_MODEL.md, docs/security/.

P7-01 One command (make matrix) runs the full matrix: attacks (backdoor, noise, sign-flip, adaptive), attacker ratios (0.2, 0.4, 0.6), Dirichlet alpha values (as in the existing configuration), aggregators (fedavg, median, trimmed mean, Multi-Krum, FoolsGold, FLTrust, product_mean_svd, firewall), seeds per the protocol, with attribution accuracy. It is resumable (completed cells are skipped by manifest hash), writes one manifest per cell, supports a --profile reduced for the laptop and a documented full profile for the lab PC, and a --dry-run that prints the cell count and estimated time computed from a measured cell. Pre-register the matrix once. The generator renders the matrix tables with intervals. Run the reduced profile locally and hand the user exact instructions for the full profile.
P7-05 docs/security/STANDARDS_MAPPING.md: tables mapping the firewall and chain controls to OWASP Top 10 for LLM Applications 2025 LLM03 (supply chain) and LLM04 (data and model poisoning), to the NIST AI RMF 1.0 functions (Govern, Map, Measure, Manage), and to EU AI Act Article 15 themes (accuracy, robustness, cybersecurity). Read each primary source before writing; do not paste from memory; note the Digital Omnibus timeline uncertainty and cite the Official Journal text if you can retrieve it. Every row says "supports", never "satisfies" or "complies", and states what evidence in this repository backs it and what is not covered.
P7-07 Thesis assets: a script that regenerates every figure and table used in the report from the manifests into docs/results/figures and a thesis table file; a manifest index mapping figure and table ids to manifests; a check that fails if a figure lacks a manifest.

ACCEPTANCE: make matrix --profile reduced runs end to end and the generator produces the tables; the standards mapping cites sources; every thesis figure has a manifest; checks pass.

=== STAGE: P7-09 user guide (Tier 2) ===
Read docs/architecture/adr/ADR-016-accounts-and-sessions.md (roles), docs/ui/UI_GUIDE.md, docs/ops/RUNBOOK.md and the console pages. Write docs/ops/USER_GUIDE.md for the people who will use the system: the roles and what each can do; a screen-by-screen guide (Overview, Spectral, Clients, Studio, Attack Monitor, Benchmarks, Audit, Policy, Chain, System, Settings, admin pages) with what each number means and where it comes from; step-by-step workflows (run a quick lab experiment, design and run a Studio scenario, watch an attack and its detection, read a slash on the Chain page, import and replay a GPU run, resolve an appeal as an arbiter, take and restore a backup); a glossary (verdicts ALLOW, QUARANTINE, BLOCK, REJECT; the attacks; attribution classes and what they cannot prove; Replay; Simulated); an FAQ including honest limits. Link it from README and from the Settings page help text (additive). Have the stage verified by following each workflow yourself on a running local stack and by the user later (waiting-user for the teammate read-through).
Acceptance: every workflow was executed by you on the local stack and its screenshots or outputs are referenced; the teammate read-through is waiting-user.

=== STAGE: P7c second open model (P7-02, Tier 3) ===
STEPS
1. Choose a candidate with a permissive licence and the same adapter structure (attention q_proj and v_proj projections). Verify from its published configuration, not from memory: hidden size, number of layers, query and value projection shapes (including grouped-query attention), tokenizer and licence. If it does not match, reject it and document why; that is an acceptable outcome.
2. Add a registry entry (name, hf_id, arch, task, lora_target_modules, num_labels, n_layers, layer_template, module_dims, head_modules if any) following ADR-002, plus a test-only tiny counterpart if one exists; extend the registry test and Stage 0 expectations; a policy file policies/<model>.yaml marked uncalibrated until calibrated.
3. Run the label-word first-token check for its tokenizer and record the mode.
4. Pre-register a reduced run (honest calibration rounds and one attack set), write the config and a hand-over file for the lab PC; after the bundles return, import, calibrate and generate the results under the pre-registration id.
5. Update the docs (ADR-002 Changelog, CONFIGURATION.md, README model table) and the console capabilities listing.

ACCEPTANCE: results published or a documented rejection; no existing behaviour changes; checks pass.

=== STAGE: P7d Flower plug-in (P7-03, Tier 3) ===
STEPS
1. Read the current Flower documentation and release notes for the Strategy interface and the simulation engine before coding; do not rely on memory of an older version. Pin a version range in an optional dependency group (not a core dependency of delora-client).
2. Add delora_client.screen: screen(updates, policy, references=None, history=None) returning verdict records and the allowed updates, a thin wrapper over the engine pipeline with the same inputs the lab uses (safetensors adapter dictionaries keyed by client_id). No engine behaviour changes. Document the data contract in INTERFACES.md.
3. Add a Flower strategy class that wraps a base strategy, calls screen on the client results of each round, drops non-ALLOW updates before aggregation, and exposes verdicts and attribution through metrics. Keep Flower imports inside the optional module so the base install is unaffected.
4. examples/flower_firewall/: a runnable example with 10 simulated clients and 2 attackers (backdoor), firewall on and off, on llama-tiny or distilbert-tiny so it runs on a laptop CPU, with a README that states what it demonstrates and what it does not.
5. Tests for screen() and the strategy using a stub client manager if a full simulation is too slow for the unit suite; the example is run once and its output recorded, not asserted by number.

ACCEPTANCE: the example runs end to end on CPU with the firewall on and off; tests pass; the base install does not import Flower; docs updated.

PHASE GATE (P7). All of these must hold before you report the phase as done:
- make matrix --profile reduced runs end to end and the generator produces the tables with intervals; the full profile is documented and handed over.
- STANDARDS_MAPPING cites primary sources and says supports, never satisfies; every thesis figure and table has a manifest and a check fails otherwise; USER_GUIDE workflows verified.
- The Flower example runs on CPU with the firewall on and off and the base install does not import Flower (Tier 3); the second-model results are published or its rejection documented (Tier 3).
- CLAIMS_LEDGER and VIVA_PACK exist; the freeze verification list is run and every failure reported; no tag created.

DOCS TO UPDATE: docs/process/{CLAIMS_LEDGER,VIVA_PACK,INTERVIEW_GUIDE}.md, docs/security/STANDARDS_MAPPING.md, docs/ops/USER_GUIDE.md, docs/results (figures and tables via generator), README, CHANGELOG. Bump front-matter versions and Changelog sections; CHANGELOG.md; PROGRESS.md.

COMMIT POLICY: run the gate checks locally first. If they pass, make grouped conventional commits on feat/production-v1 (one group per area, each ending with the session's attribution trailer) and push the branch; this prompt authorises that. Never tag, never force-push, never open or merge a pull request, never push to main or develop. Then report the CI run URL for the user to check (CI runs on pushes to feat/**; gh is not installed). If a gate check fails, do not commit the failing work as done: commit only what passes, mark the WP partial in the ledger and say so.

FINAL REPORT: as in the Common header, plus the list of WPs waiting on the user with the hand-over file for each.
```

## Changelog

- 2.0.2 (2026-12-23): one branch, `main`.
- 2.0.1 (2026-12-23): P5-16 added to the P5 prompt.
- 2.0.0 (2026-12-17): rebuilt as one prompt per phase (P0 to P7), each executing the whole phase with a progress ledger, a user-step protocol, the lab PC for GPU runs, and six new work packages (P1-12, P4-08, P5-15, P6-10, P6-11, P7-09). Replaces the 20 sub-phase prompts of 1.1.0.
- 1.1.0 (2026-12-17): P0 executed; `.zap/rules.tsv` is committed; GPU steps target the lab PC.
- 1.0.0 (2026-12-17): first version.
