---
title: Feature inventory (refinement Phase 0)
status: accepted
owner: Shahbaz
version: 1.8.5
last_updated: 2026-12-31
applies_to: v0.5.0-dev
---

# Feature inventory

Everything the project offered on 2026-12-22, before the refinement, and whether it works. The
refinement may add to this list but not remove or rename anything on it (rule R2).

## How the list is kept

| File | Holds | Checked by |
|---|---|---|
| `tests/baseline/surface.json` | names of all 740 items (559 on 2026-12-22, the rest added since) | `tests/test_surface.py`, `python scripts/surface.py` |
| `tests/baseline/openapi.json` | the API document of that day | `test_baseline_contract.py::test_openapi_only_grew` |
| `tests/baseline/responses/` | one real answer of each endpoint | `test_baseline_contract.py::test_every_endpoint_answers_as_recorded` |
| `delora-engine/tests/golden/verdicts_golden.json` | every verdict, reason, score and attribution of four fixed rounds, and the hash of each policy | `delora-engine/tests/test_golden_verdicts.py` |
| `docs/refinement/before/` | 23 views at 1440x900 and 1920x1080 | side-by-side review in Phase 3 |

All of these tests run in CI (`uv run --frozen pytest`). New items are added with
`python scripts/surface.py --write`, which refuses to run while something is missing.

## Status words

- **working**: a test runs it, or its recorded run is in RESULTS.md with a manifest.
- **partly working**: it does what it says, but something the refinement guide expects is missing.
- **waiting**: complete, but needs a run or a deployment that does not exist yet.
- **not run yet**: the code and its tests are written and pass the compiler and the linters; nobody
  has run the tests since. From 2026-12-23 on, everything built after commit `f0d9788` carried this
  word. Every suite was run on 2026-12-27, so no row carries it any more.

Nothing was found **broken**.

## Findings (review by both team members)

### Partly working or missing

| # | Finding | How to see it | Proposed phase |
|---|---|---|---|
| P-1 | The Clients page has no CSV export, and the Audit log has no CSV or JSONL export. Only the Studio session and User activity pages export. | Open Clients or Audit log: the table toolbar has Views, Columns and Compact rows only. | **Fixed in Phase 3** (`ClientsPage.refined.test.tsx`, `AuditPage.test.tsx`, `test_audit_scorings.py`) |
| P-2 | Studio builder, session and comparison pages show an unrelated run in the top bar's run picker. | Open any Studio session; compare the picker with the page title. See `before/studio-session-1440x900.png`. | **Fixed in Phase 2** (`frame.spec.ts`, `links.spec.ts`) |
| P-3 | The "Page not found" page has no page header and no breadcrumb. | Open `/no-such-page`. | **Fixed in Phase 2** (`router.test.tsx`, `notices.test.tsx`) |
| P-4 | At 1440 px the Reason column of Clients and the "First used" column of Policy versions run past the panel edge and need sideways scrolling. | `before/clients-1440x900.png`, `before/policy-1440x900.png`. | **Fixed in Phase 3** (`pages.spec.ts`) |
| P-5 | No container images, compose file or `make up` (FR-15). | `make up` is not a target. | **Fixed in Phase 5** (`scripts/check_containers.sh`, CI job `containers`) |
| P-6 | No installation guide, third-party notices, LIMITATIONS or release verification document. | `docs/` listing. | **Fixed in Phases 5 and 6**: [INSTALL](../../INSTALL.md), [notices](../../THIRD_PARTY_NOTICES.md), [LIMITATIONS](../LIMITATIONS.md), [RELEASE_VERIFICATION](../RELEASE_VERIFICATION.md) |
| P-7 | The README and the console's Chain page still describe the 40% submission: contracts are written and tested, but the text says they arrive in M5. | README "Status"; `before/chain-and-ledger-1440x900.png`. | **Fixed**: the console in Phase 3 (`ChainPage.refined.test.tsx`), the README in Phase 6 |
| P-8 | `make demo` prints "rejected 0" in its summary although two planted files were REJECTed: the evaluator counts only clients that have a ground-truth label. The verdict table above it is right. | Run `make demo`, compare step 4 with step 5. | **Fixed in Phase 6**: the planted files are named separately (`test_aggregation_audit_detection.py`) |

### Found and fixed during the refinement

Faults that were there before and that Phase 0 did not see. Each has a test that failed first.

| Phase | Fault | Test |
|---|---|---|
| 2 | A run folder with a dot in its name (most P2-07 and P3-05 training runs) could not be imported and was missing from the run list. | `test_run_names.py`, `test_import_run_p1_09.py` |
| 2 | On a machine with the GPU build of PyTorch, any `make` command put the CPU build back. | `test_lab_pc_scripts.py` |
| 2 | The run environment was called MIXED after a kernel update of the same laptop. | `test_api.py` |
| 2 | An old Detection Lab link sometimes opened the wrong Studio tab; a new round could take back a click on another page. | `useRunSelection.test.tsx`, `useRoundFollower.test.tsx`, `links.spec.ts` |
| 2 | Letters typed in an open list ran the console's shortcuts; quick presses of `[` and `]` lost steps. | `command.test.tsx`, `useShellRun.test.tsx`, `demo.spec.ts` |
| 2 | Pages were wider than a small window (up to 903 px); the collapsed navigation had lost its styles. | `frame.spec.ts`, `frame.test.tsx` |
| 3 | One round judged by a measurement policy (TinyLlama) answered 500 for the list of **all** runs. | `test_measurement_round.py`, `test_unreadable_files.py` |
| 3 | A half-written file after a power cut hid every other run. | `test_unreadable_files.py` |
| 3 | A client that was allowed without Stage 1 was shown as "failed Stage 0". | `test_api.py` |
| 3 | The Attack monitor said "no ground truth" for a run without a firewall and "0 attackers" for a round under way. | `test_attacks_p5_08.py` |
| 3 | A measured round was drawn by the wrong score, and its page spoke of a missing threshold. | `measured.test.tsx` |
| 3 | The Policy link of a synthetic round ended in a 404. | `test_policy_synthetic.py` |
| 3 | Chain page: events of one block in the wrong order, amounts in wei, deadlines as raw seconds, a command that could not run as copied. | `ChainPage.refined.test.tsx`, `chain.test.ts` |
| 3 | Words around the 3D plot covered each other in 10 of 117 rounds. | `plotFrame.test.ts` |
| 3 | On a new computer the System, Users and User activity pages answered 500 until another page had been opened. | `test_console_admin.py` |
| 3 | A name typed at the sign-in page could put a spreadsheet formula into the Admin's CSV file. | `test_console_admin.py` |
| 4 | A real quick run of several rounds started each next round from the average of **all** updates, also those the firewall had taken out. | `test_lab_progress.py` |
| 4 | Spectral showed a red error for every run that was copied without its update files. | none: the state is a text; seen in the browser on 2026-12-24 |
| 5 | A link to a Studio tab or to a quick run opened the tab the reader had last. | `table.test.tsx`; seen in the browser on 2026-12-24 |
| 5 | A wheel of the node program would have lacked `delora_client.data`: `.gitignore` hides every folder named `data`, and the packager follows it. | the image build; its import check on 2026-12-24 |
| 5 | An empty console told the reader to run `make demo` also where that command writes to another folder. | `NoRunsYet.test.tsx`; seen in the browser on 2026-12-24 |

### Waiting for a run or a deployment

| # | Item | Waits for |
|---|---|---|
| W-1 | Event `chain.status.changed` is defined and handled by the console, but nothing sends it. | **Closed**: the API sends it since the bridge exists (P5) |
| W-2 | Slashed stake on the Attack monitor and the ledger on the Chain page. | **Closed**: both show what the bridge settled (P5). A slash of a real round waits for W-3 |
| W-3 | `make p3-05-stage2-heldout`: `policies/stage2.yaml` is written by `make p3-05-stage2-fit`, which needs the development runs. Until then no shipped policy can answer BLOCK. | training runs (P3-05) |
| W-4 | Benchmark gate "ASR at 40% Sybils with the firewall" says Not measured. Its stated reason in `experiments/gates.yaml` ("no run aggregates only ALLOWed updates yet") is out of date; the multi-round measurement is P2-07. | training runs (P2-07) |
| W-5 | TinyLlama results (FR-1, second model). | the university lab PC |

### Locked code, reported and not changed (rule R3)

| # | Finding | Effect |
|---|---|---|
| L-1 | `global_model.head_train_samples: 2000` trains the DistilBERT head on 1600 samples. `prepare_global` marks the samples reserved for clients as class -1; `balanced_indices` counts that as a fifth class and gives it a fifth of the budget, which is then dropped. | Every recorded DistilBERT run used the same 1600-sample head (`runs/_shared/global/*/info.json`), so comparisons between arms are fair. The report must say 1600, or the head must be retrained and every result redone. `test_experiment_clis.py` pins the present behaviour. |
| L-2 | With fewer than `policy.stage1.min_clients` valid updates, Stage 1 is skipped and all valid updates are ALLOWed. | By design; the console's round stepper says so. It belongs in LIMITATIONS: a very small round is only format-checked. |

### Where the refinement guide disagrees with the repository

| # | Guide | Repository | Suggestion |
|---|---|---|---|
| D-1 | Ground truth is an overlay, off by default. | Off on Spectral, on by default on the Attack monitor (that page exists to compare with it). | Still open: the team decides. Nothing was changed. |
| D-2 | Presets named "Clean network", "Sybil 20%", "Mixed attacks". | "Clean 20", "Sybil ring 20%", ... with fixed ids. | Keep; ids and names are public. |
| D-3 | Studio roles are labelled "Assigned role (you set this)". | "Designated role (you assigned)". | Keep one wording; same meaning. |
| D-4 | `feat/<phase>-<topic>` branches from develop, pull requests, tag `v1.0.0-rc.1`. | One branch, `main`, by the team's decision of 2026-12-23. No tag yet. | Keep the team's rule; the team tags. |
| D-5 | FR-1 to FR-13. | FR-14 (attribution) and FR-15 (deployable service) were added in REQUIREMENTS 1.3.0. | The baseline covers all fifteen. |

## Console pages

Screenshots are in `docs/refinement/before/<name>-<size>.png`. The ten pages of the main
navigation also have an accessibility (axe) and an API-error check in `e2e/routes.spec.ts`.

| Route | Page | Unit tests | Browser tests | Status |
|---|---|---|---|---|
| `/` | Overview | `OverviewPage.test.tsx` | flows, perf, visual | working |
| `/spectral` | Spectral (3D, 2D, verdict log) | `SpectralPage.test.tsx` | flows, perf, visual | working |
| `/clients` | Clients and the client drawer | `ClientsPage.test.tsx`, `ClientsPage.refined.test.tsx`, `table.test.tsx` | keyboard, visual | working since Phase 3 |
| `/attacks` | Attack monitor | `AttacksPage.test.tsx`, `AttacksPage.refined.test.tsx` | attacks, chain, visual | working, with the stake that was lost (P5) |
| `/studio` | Studio: scenarios, sessions, comparisons, quick run | `StudioPage.test.tsx`, `LabPage.test.tsx` | studio, flows, visual | working |
| `/studio/scenarios/:scenarioId` | Scenario builder | `StudioPage.test.tsx` | studio, frame, links | working since Phase 2 |
| `/studio/sessions/:sessionId` | Session | `StudioSessionPage.test.tsx` | studio, attacks, frame, links | working since Phase 2 |
| `/studio/comparisons/:comparisonId` | Comparison | `ComparisonPage.test.tsx` | studio, frame, links | working since Phase 2 |
| `/benchmarks` | Benchmarks | `I22Pages.test.tsx` | visual | working (W-4) |
| `/audit` | Audit log | `I22Pages.test.tsx`, `AuditPage.test.tsx` | flows, visual | working since Phase 3 |
| `/policy` | Policy versions and comparison | `I22Pages.test.tsx`, `PolicyPage.refined.test.tsx` | visual | working since Phase 3 |
| `/chain` | Chain and ledger | `ChainPage.test.tsx`, `ChainPage.refined.test.tsx`, `ChainPage.ledger.test.tsx`, `ledger.test.ts`, `abi.test.ts` | chain, visual | working, with the rounds of the bridge (P5) and their seals (ADR-028) |
| `/model` | How a round's model was made (added in Phase 3) | `ModelPage.test.tsx`, `displays.test.tsx`; its data: `test_lineage.py` | routes | working |
| `/live` | Live nodes (added in Phase 4, ADR-023) | `LiveNodesPage.test.tsx`, `liveText.test.ts`; its data: `test_live.py` | routes, nodes | working; rounds between two computers were never tried |
| `/settings` | Settings and design reference | `I22Pages.test.tsx` | routes, visual | working |
| `/admin/users` | Users (server mode) | `AccountPages.test.tsx` | auth | working |
| `/admin/activity` | User activity | `AccountPages.test.tsx` | auth | working |
| `/admin/system` | System | `SystemPage.test.tsx` | none | working |
| `/lab` | Redirect to `/studio?mode=quick` | `router.test.tsx` | none | working |
| `/login` | Opens the Overview once signed in (added in Phase 2) | `router.test.tsx` | links | working |
| any other | Page not found | `router.test.tsx` | links, frame | working since Phase 2 |

Not in the default browser run: `auth.spec.ts` needs a server-mode API and is skipped without one;
it passed on 2026-12-22 against a scratch server.

### Shared features

| Feature | Test | Status |
|---|---|---|
| Run and round picker, last page viewed | `table.test.tsx`, `command.test.tsx`, `RunPicker.test.tsx` | working |
| Command palette, 14 shortcuts (`r` added in Phase 2), help | `command.test.tsx`, `command.spec.ts`, `demo.spec.ts` | working |
| Status panel, navigation by job (Phase 2) | `frame.test.tsx`, `frame.spec.ts` | working |
| Live connection, replay, resync, back-off | `events.test.ts`, `test_api_i15.py` | working |
| Saved views, column choice, density, column resize | `table.test.tsx` | working |
| Notices (toasts), error, empty and not-yet states | `table.test.tsx`, `shared.test.tsx` | working |
| Role-aware navigation and buttons | `AccountPages.test.tsx` | working |
| Behaviour probe (causal-LM runs) | `probe.test.tsx`, `flows.spec.ts`, `test_probe_p1_10.py` | working |
| Session report, scoreboard and verdict files, scenario YAML | `ComparisonPage.test.tsx`, `test_studio_i32.py` | working |

## API endpoints

Each has a recorded answer (the two probe endpoints that need a language-model run are recorded by
their own test instead), and `test_auth_i33.py` calls each one as every role. Paths are under
`/api/v1` unless they start otherwise.

| Endpoint | Least role | Behaviour tests | Status |
|---|---|---|---|
| `GET /admin/system` | Admin | `test_api.py`, `test_api_i14.py`, `test_api_i15.py` | working |
| `GET /admin/user-actions` | Admin | `test_auth_i33.py` | working |
| `GET /admin/user-actions/export` | Admin | `test_studio_i32.py` | working |
| `GET /admin/users` | Admin | `test_ops_i34.py` | working |
| `POST /admin/users` | Admin | `test_ops_i34.py` | working |
| `PATCH /admin/users/{user_id}` | Admin | `test_ops_i34.py` | working |
| `POST /auth/login` | Public | `test_ops_i34.py`, `test_probe_p1_10.py`, `test_worker.py` | working |
| `POST /auth/logout` | Signed in | `test_probe_p1_10.py` | working |
| `GET /auth/me` | Public | `test_api.py`, `test_ops_i34.py` | working |
| `POST /auth/password` | Signed in | `test_ops_i34.py` | working |
| `GET /capabilities` | Viewer | `test_api_i27.py`, `test_host_rule_p1_07.py`, `test_studio_i29.py` | working |
| `GET /chain/status` | Viewer | `test_api_i15.py`, `test_settings_keys.py` | working |
| `GET /chain/rounds`, `GET /chain/rounds/{run_id}/{round_id}`, `GET /chain/slashes` | Viewer | `test_chain_p5_07.py` | working (P5) |
| `GET /experiments` | Viewer | `test_api.py`, `test_api_i14.py`, `test_api_i15.py` | working |
| `GET /experiments/{experiment_id}/audit` | Viewer | `test_api.py`, `test_api_i14.py` | working |
| `GET /experiments/{experiment_id}/clients/{client_id}/history` | Viewer | `test_api_i14.py` | working |
| `GET /experiments/{experiment_id}/probes` | Viewer | `test_probe_p1_10.py` | working |
| `POST /experiments/{experiment_id}/probes` | Operator | `test_probe_p1_10.py` | working |
| `GET /experiments/{experiment_id}/rounds` | Viewer | `test_api.py`, `test_api_i14.py`, `test_api_i15.py` | working |
| `GET /experiments/{experiment_id}/rounds/{round_id}` | Viewer | `test_api.py`, `test_api_i14.py`, `test_api_i15.py` | working |
| `GET /experiments/{experiment_id}/rounds/{round_id}/clients` | Viewer | `test_api.py`, `test_api_i14.py`, `test_attacks_p5_08.py` | working |
| `GET /experiments/{experiment_id}/rounds/{round_id}/evaluation` | Viewer | `test_api_i14.py`, `test_attacks_p5_08.py` | working |
| `GET /experiments/{experiment_id}/rounds/{round_id}/projection` | Viewer | `test_api_i14.py` | working |
| `GET /health` | Public | `test_api.py`, `test_ops_i34.py`, `test_settings_keys.py` | working |
| `GET /healthz` | Public | `test_ops_i34.py` | working |
| `GET /lab/jobs` | Viewer | `test_api_i15.py`, `test_host_rule_p1_07.py`, `test_probe_p1_10.py` | working |
| `POST /lab/jobs` | Operator | `test_api_i15.py`, `test_host_rule_p1_07.py`, `test_probe_p1_10.py` | working |
| `DELETE /lab/jobs/{job_id}` | Operator | `test_api_i15.py`, `test_host_rule_p1_07.py`, `test_probe_p1_10.py` | working |
| `GET /lab/jobs/{job_id}` | Viewer | `test_api_i15.py`, `test_host_rule_p1_07.py`, `test_probe_p1_10.py` | working |
| `POST /lab/jobs/{job_id}/retry` | Operator | `test_worker.py` | working |
| `GET /me/preferences` | Viewer | `test_auth_i33.py` | working |
| `PUT /me/preferences` | Analyst | `test_auth_i33.py` | working |
| `GET /policies` | Admin | `test_api_i14.py` | working |
| `GET /policies/{version}` | Admin | `test_api_i14.py` | working |
| `GET /probes/{job_id}` | Viewer | `test_probe_p1_10.py` | working |
| `GET /readyz` | Public | `test_ops_i34.py` | working |
| `GET /results` | Viewer | `test_api_i14.py`, `test_api_i15.py` | working |
| `GET /runs/{run_id}/attacks` | Viewer | `test_attacks_p5_08.py`, `test_studio_i29.py` | working |
| `GET /studio/comparisons` | Viewer | `test_studio_i32.py` | working |
| `POST /studio/comparisons` | Operator | `test_studio_i32.py` | working |
| `GET /studio/comparisons/{comparison_id}` | Viewer | `test_studio_i32.py` | working |
| `POST /studio/comparisons/{comparison_id}/stop` | Operator | `test_studio_i29.py` | working |
| `GET /studio/presets` | Viewer | `test_studio_i29.py`, `test_studio_i32.py`, `test_worker.py` | working |
| `POST /studio/presets/{preset_id}/instantiate` | Operator | `test_studio_i29.py`, `test_studio_i32.py`, `test_worker.py` | working |
| `GET /studio/scenarios` | Viewer | `test_host_rule_p1_07.py`, `test_ops_i34.py`, `test_studio_i29.py` | working |
| `POST /studio/scenarios` | Operator | `test_host_rule_p1_07.py`, `test_ops_i34.py`, `test_studio_i29.py` | working |
| `POST /studio/scenarios/import` | Operator | `test_studio_i32.py` | working |
| `DELETE /studio/scenarios/{scenario_id}` | Operator | `test_host_rule_p1_07.py`, `test_ops_i34.py`, `test_studio_i29.py` | working |
| `GET /studio/scenarios/{scenario_id}` | Viewer | `test_host_rule_p1_07.py`, `test_ops_i34.py`, `test_studio_i29.py` | working |
| `PATCH /studio/scenarios/{scenario_id}` | Operator | `test_host_rule_p1_07.py`, `test_ops_i34.py`, `test_studio_i29.py` | working |
| `POST /studio/scenarios/{scenario_id}/duplicate` | Operator | `test_studio_i29.py` | working |
| `GET /studio/scenarios/{scenario_id}/export` | Analyst | `test_studio_i32.py` | working |
| `POST /studio/scenarios/{scenario_id}/import` | Operator | `test_studio_i32.py` | working |
| `GET /studio/scenarios/{scenario_id}/nodes` | Viewer | `test_host_rule_p1_07.py`, `test_ops_i34.py`, `test_studio_i29.py` | working |
| `POST /studio/scenarios/{scenario_id}/nodes` | Operator | `test_host_rule_p1_07.py`, `test_ops_i34.py`, `test_studio_i29.py` | working |
| `POST /studio/scenarios/{scenario_id}/nodes/bulk` | Operator | `test_host_rule_p1_07.py`, `test_ops_i34.py`, `test_studio_i29.py` | working |
| `DELETE /studio/scenarios/{scenario_id}/nodes/{node_id}` | Operator | `test_host_rule_p1_07.py`, `test_ops_i34.py`, `test_studio_i29.py` | working |
| `PATCH /studio/scenarios/{scenario_id}/nodes/{node_id}` | Operator | `test_host_rule_p1_07.py`, `test_ops_i34.py`, `test_studio_i29.py` | working |
| `GET /studio/sessions` | Viewer | `test_host_rule_p1_07.py`, `test_ops_i34.py`, `test_studio_i29.py` | working |
| `POST /studio/sessions` | Operator | `test_host_rule_p1_07.py`, `test_ops_i34.py`, `test_studio_i29.py` | working |
| `GET /studio/sessions/{session_id}` | Viewer | `test_host_rule_p1_07.py`, `test_ops_i34.py`, `test_studio_i29.py` | working |
| `GET /studio/sessions/{session_id}/export` | Analyst | `test_studio_i32.py` | working |
| `POST /studio/sessions/{session_id}/nodes` | Operator | `test_host_rule_p1_07.py`, `test_ops_i34.py`, `test_studio_i29.py` | working |
| `POST /studio/sessions/{session_id}/nodes/bulk` | Operator | `test_host_rule_p1_07.py`, `test_ops_i34.py`, `test_studio_i29.py` | working |
| `DELETE /studio/sessions/{session_id}/nodes/{node_id}` | Operator | `test_host_rule_p1_07.py`, `test_ops_i34.py`, `test_studio_i29.py` | working |
| `PATCH /studio/sessions/{session_id}/nodes/{node_id}` | Operator | `test_host_rule_p1_07.py`, `test_ops_i34.py`, `test_studio_i29.py` | working |
| `POST /studio/sessions/{session_id}/pause` | Operator | `test_studio_i29.py` | working |
| `GET /studio/sessions/{session_id}/report` | Analyst | `test_studio_i32.py` | working |
| `POST /studio/sessions/{session_id}/resume` | Operator | `test_studio_i29.py`, `test_studio_i32.py`, `test_worker.py` | working |
| `GET /studio/sessions/{session_id}/rounds` | Viewer | `test_api.py`, `test_api_i14.py`, `test_api_i15.py` | working |
| `POST /studio/sessions/{session_id}/run` | Operator | `test_api.py`, `test_api_i15.py`, `test_attacks_p5_08.py` | working |
| `GET /studio/sessions/{session_id}/scoreboard` | Viewer | `test_studio_i29.py`, `test_studio_i32.py` | working |
| `POST /studio/sessions/{session_id}/step` | Operator | `test_studio_i29.py` | working |
| `POST /studio/sessions/{session_id}/stop` | Operator | `test_studio_i29.py` | working |
| `GET /studio/sessions/{session_id}/timeline` | Viewer | `test_studio_i29.py` | working |
| `GET /system` | Viewer | `test_api.py`, `test_api_i14.py`, `test_api_i15.py` | working |
| `GET /metrics` | Public | `test_api.py`, `test_ops_i34.py` | working |
| `GET /experiments/{experiment_id}/audit/export` | Analyst | `test_audit_scorings.py` | working (Phase 3) |
| `GET /experiments/{experiment_id}/rounds/{round_id}/lineage` | Viewer | `test_lineage.py` | working (Phase 3); a round under way: `test_live.py` |
| `GET /live/runs`, `GET /live/runs/{run_id}` | Viewer | `test_live.py` | working |
| `POST /live/runs`, `POST /live/runs/{run_id}/nodes`, `DELETE /live/runs/{run_id}/nodes/{node_id}`, `POST /live/runs/{run_id}/close`, `POST /live/runs/{run_id}/stop` | Operator | `test_live.py` | working |
| `GET /live/node`, `GET /live/node/adapter`, `GET /live/node/head`, `PUT /live/node/rounds/{round_id}/update` | the node's own key | `test_live.py` | working |

## Live events

One WebSocket, `/api/v1/ws/events`. Payload fields are in `surface.json`; what each event refreshes in
the console is tested in `events.test.ts`.

| Event | Sent by | Test | Status |
|---|---|---|---|
| `round.started`, `client.validated`, `stage1.completed`, `verdict.issued`, `round.completed` | runs folder watcher | `test_api_i15.py` | working |
| `round.aggregated`, `results.updated` | runs folder watcher | `test_api_i15.py`, `live.spec.ts` | working |
| `round.measured` (Phase 3) | runs folder watcher | `test_api_i15.py` | working |
| `lab.job.progress`, `lab.job.finished` | worker | `test_api_i15.py`, `test_worker.py` | working |
| `studio.session.started`, `studio.round.completed`, `studio.session.finished` | worker | `test_studio_i29.py` | working |
| `studio.node.added`, `studio.node.changed`, `studio.node.removed` | API | `test_studio_i29.py` | working |
| `resync` | API | `test_api_i15.py` | working |
| `chain.status.changed` | API, when the bridge or its chain changes its state | `test_settings_keys.py` (payload), `test_chain_p5_07.py` | working (P5) |
| `chain.round.updated`, `chain.slash.executed` | bridge, passed on by the API | `test_chain_p5_07.py`, `test_bridge_indexer.py` | working (P5) |

## Commands

`tests/test_commands.py` runs `--help` of every Python command and parses every shell script.

| Command (`python -m ...`) | What it does | Behaviour test |
|---|---|---|
| `delora_api` (serve, `openapi`, `db upgrade`, `db downgrade`, `db current`) | API server, API document, database migrations | `test_api_i15.py`, `test_worker.py`, `test_settings_keys.py` |
| `delora_api.admin_cli` = `delora-admin` (`create-user`, `reset-password`, `unlock`, `list-users`, `backup`, `restore`, `import-run`) | administration | `test_auth_i33.py`, `test_ops_i34.py`, `test_import_run_p1_09.py` |
| `delora_worker` = `delora-worker` | job worker; `--check` says whether this computer's worker is alive (Phase 5) | `test_worker.py`; the containers use `--check` |
| `delora_bridge` = `delora-bridge` (`run`, `check`, `status`, `attach`, `detach`, `enrol`, `dry-run`, `verify`, `retry`, `replace`, `appeal`, `resolve-appeal`, `keys`, `rehearse`) | the bridge to the contracts (P5) | `test_bridge_cli.py` and the other `test_bridge_*.py`; each command run by hand on 2026-12-24 ([BRIDGE_RUNBOOK](../ops/BRIDGE_RUNBOOK.md#what-was-tried)) |
| `delora_engine.firewall`, `delora_engine.firewall.round_result` | firewall on one round; write missing round results | `test_stage1.py`, `test_round_result.py` |
| `delora_client.simulate`, `.train`, `.data.partition`, `.training.reference` | simulator, single client, partitions, class references | `test_training_tiny.py`, `test_roster.py`, `test_partition.py` |
| `delora_common.config_reference` | configuration tables | `test_config_reference.py` |
| `delora_lab.runner`, `.calibrate`, `.report`, `.bundle`, `.trust`, `.ablation`, `.aggregation_audit` | experiments, thresholds, RESULTS.md | `test_lab.py` and the `test_*_p2_*.py` files |
| `delora_lab.backdoor_check`, `.scaling` | attack strength, Stage 1 time | `test_experiment_clis.py` (new in Phase 0) |
| `delora_lab.federated`, `.v3_protocol`, `.attribution_fit`, `.attribution_eval`, `.stage2_fit`, `.stage2_eval`, `.adaptive_eval` | multi-round, attribution and Stage 2 protocols | `test_federated.py`, `test_v3_protocol_p2_07.py`, `test_attribution_eval.py`, `test_stage2_*_p3_05.py`, `test_adaptive_eval_p3_05.py` |
| `scripts/lab_pc/*.sh` | training on this computer or the lab PC | `test_lab_pc_scripts.py` |
| `delora_client.node` | a node of a live run on its owner's computer (Phase 4) | `test_live.py` for what the server refuses; eight nodes completed one round by hand on 2026-12-24 |
| `scripts/watch_load.py` | many pages on one run (`make watch-load`), added in Phase 1 | run on 2026-12-23 ([PERFORMANCE](../ui/PERFORMANCE.md)) |
| `scripts/demo_40.sh` | the live demo | none; run on 2026-12-22 from a clean clone on the i5-8250U with models cached: real training, 7 min 38 s, 4 of 4 attackers quarantined, no honest client flagged, both planted bad files REJECTed (P-8) |

| `scripts/check_containers.sh`, `scripts/scan_images.sh` | look at a running installation from outside; scan the images (Phase 5) | run on 2026-12-24 for both set-ups; CI job `containers` |
| `scripts/third_party.py`, `scripts/release_notes.py`, `scripts/set_version.py` | third-party notices; notes for a release (Phase 5); one version for all parts | run on 2026-12-24; CI job `supply-chain`, workflow `release` |
| `scripts/export_abi.py` | the contracts' interfaces for the bridge (P5) | run on 2026-12-24; CI job `contracts` |
| `scripts/api_reference.py` | the API reference from the API's own description (Phase 6) | run on 2026-12-24; `make docs-check`, CI job `python` |

## Make targets

`test_commands.py` expands every target and checks that the files and modules it names exist.

| Targets | Evidence | Status |
|---|---|---|
| `help`, `lint`, `typecheck`, `test`, `docs-check`, `config-ref`, `openapi`, `report`, `db-upgrade`, `db-current`, `api-types`, `api-types-check`, `dashboard-lint`, `dashboard-test`, `dashboard-build`, `dashboard-e2e`, `contracts-test`, `contracts-lint`, `contracts-gas` | run on 2026-12-22; generated files came out unchanged | working |
| `api`, `worker`, `dev`, `create-admin`, `backup`, `fixtures`, `backfill`, `format`, `setup`, `dashboard-install`, `clean`, `contracts-coverage`, `test-slow` | the command behind each is tested or runs in CI; the target itself was not run on that day | working |
| `partitions`, `baseline`, `backdoor-check`, `vulnerability`, `e1`, `calibrate`, `holdout`, `e2`, `e3`, `e4`, `sanity`, `scaling`, `experiments`, `untargeted-dev`, `calibrate-norm-alignment`, `p2-03-heldout`, `attribution`, `attribution-fit`, `p2-05-heldout`, `p2-08-compare`, `p2-08-trust`, `p2-09-product`, `p2-10-ablation`, `aggregation-audit` | recorded runs with manifests in RESULTS.md. Not run again: they take minutes to hours, and held-out data is scored once. | working |
| `watch-load` | added in Phase 1; run on 2026-12-23 with 10 and 50 pages ([PERFORMANCE](../ui/PERFORMANCE.md)) | working |
| `up`, `down`, `images`, `server-env`, `up-server`, `scan-images`, `scan-libraries`, `scan-secrets`, `notices`, `notices-check` | added in Phase 5; run on 2026-12-24 ([BACKUP](../ops/BACKUP.md#drill) has the times of the drill) | working |
| `logs` | added in Phase 5; shows what `docker compose logs` shows | working |
| `chain`, `bridge`, `rehearse`, `abi` | added in P5; run on 2026-12-24 in a new copy of the project | working |
| `simulate`, `demo` | see `scripts/demo_40.sh` above; both call the same simulator | working |
| `p2-07-local` | one of eight seed-14 runs finished; paused by the team | working |
| `p2-07-rescore`, `p3-05-dev-local`, `p3-05-stage2-fit`, `p3-05-stage2-heldout`, `p3-05-adaptive-collect`, `llm-run` | code tested on small models; no real run yet | waiting (W-3, W-5) |

## Configuration keys

Experiment and policy keys are described in [CONFIG_REFERENCE](../config/CONFIG_REFERENCE.md), which
is generated from the code and checked by a test. Keys that no test named got one in Phase 0
(`test_policy_keys.py`, `test_experiment_clis.py`, `test_settings_keys.py`). `top_k` and
`alignment_trim` are tested through the functions that use them.

| Section | Keys | Tests that name them |
|---|---|---|
| Experiment (top level) | `attack`, `data`, `global_model`, `lora`, `model`, `name`, `policy`, `reference`, `runs_dir`, `simulation`, `sweep`, `train` | `test_federated.py`, `test_experiment_clis.py`, `test_comparison_p2_08.py` |
| Policy (top level) | `attribution`, `lora_r`, `model`, `stage0`, `stage1`, `stage2`, `version` | `test_common.py`, `test_norm_alignment_p2_03.py`, `test_stage2_fit_p3_05.py` |
| attack | `adaptive_attack_every`, `adaptive_budget`, `adaptive_norm_match`, `adaptive_sleep_rounds`, `adaptive_strength`, `adaptive_target_cos`, `attacker_ratio`, `flip_scale`, `local_batch_size`, `local_epochs`, `name`, `noise_sigma`, `poison_fraction`, `poison_source`, `selection_seed`, `sybil_mode`, `target_label`, `trigger`, `trigger_placement` | `test_adaptive_p3_04.py`, `test_attacks.py`, `test_api_i27.py` |
| data | `dataset`, `dirichlet_alpha`, `max_samples_per_client`, `min_samples`, `n_clients`, `pool_size`, `seed`, `test_samples` | `test_experiment_clis.py`, `test_causal_lm_federated.py`, `test_baseline_contract.py` |
| global_model | `head_epochs`, `head_lr`, `head_train_samples`, `seed` | `test_experiment_clis.py`, `test_baseline_contract.py`, `test_api_i15.py` |
| lora | `alpha`, `dropout`, `r` | `test_common.py`, `test_studio_i32.py`, `test_attribution_eval.py` |
| policy.attribution | `backdoor_concentration`, `backdoor_eff_rank`, `backdoor_projected_peer`, `fitted_on`, `flip_cos_reference`, `flip_cos_trimmed`, `flip_norm_abs_z`, `noise_cos_abs`, `noise_eff_rank`, `noise_norm_z`, `ring_cos`, `scales`, `top_layers` | `test_attribution_eval.py`, `test_attribution_p2_04.py`, `test_stage2_p3_01.py` |
| policy.stage0 | `allowed_dtypes`, `allowed_extensions`, `max_file_bytes`, `require_declared_hash` | `test_policy_keys.py`, `test_common.py`, `test_stage0.py` |
| policy.stage1 | `alignment`, `alignment_trim`, `centring`, `decision_rule`, `enabled`, `min_clients`, `norm_bound`, `peer_neighbours`, `representation`, `sketch_dim`, `sketch_seed`, `tau_align_cohort`, `tau_align_reference`, `tau_norm_z`, `tau_peer`, `tau_projected_peer`, `tau_ratio`, `tau_spectral`, `top_k`, `w_peer`, `w_spectral` | `test_norm_alignment_p2_03.py`, `test_ablation_p2_10.py`, `test_calibrate_norm_alignment.py` (not named: alignment_trim, top_k) |
| policy.stage2 | `beta`, `fitted_on`, `k`, `tau_persist` | `test_stage2_api_p3_01.py`, `test_stage2_p3_01.py`, `test_federated.py` |
| reference | `reserved_data_seeds`, `samples_per_class`, `seed`, `seeds` | `test_adaptive_eval_p3_05.py`, `test_federated.py`, `test_causal_lm_federated.py` |
| simulation | `aggregator`, `eval_trigger_samples`, `n_rounds`, `trimmed_beta` | `test_federated.py`, `test_studio_i32.py`, `test_product_p2_09.py` |
| sweep | `aggregators`, `attacker_ratios`, `attacks`, `dirichlet_alphas`, `engine_variants`, `mode`, `rounds_from`, `seeds` | `test_lab.py`, `test_experiment_clis.py`, `test_api_i27.py` |
| train | `batch_size`, `device`, `epochs`, `lr`, `max_length`, `max_samples`, `num_threads`, `seed` | `test_causal_lm_federated.py`, `test_training_tiny.py`, `test_experiment_clis.py` |

Environment variables, described in [CONFIGURATION](../ops/CONFIGURATION.md):

`CHAIN_SIMULATED`, `DATABASE_URL`, `DELORA_API_ACTIVE_POLICY`, `DELORA_API_CHAIN_CONTRACTS`, 
`DELORA_API_CHAIN_ID`, `DELORA_API_CHAIN_REPORTER`, `DELORA_API_CHAIN_RPC_URL`, 
`DELORA_API_CHAIN_SIMULATED`, `DELORA_API_COOKIE_SECURE`, `DELORA_API_CORS_ORIGINS`, 
`DELORA_API_DATABASE_URL`, `DELORA_API_EVENTS_POLL_S`, `DELORA_API_GATES_FILE`, 
`DELORA_API_HOST`, `DELORA_API_IMPORT_MAX_BYTES`, `DELORA_API_IMPORT_MAX_FILES`, 
`DELORA_API_IMPORT_MAX_FILE_BYTES`, `DELORA_API_INDEX_TTL_S`, `DELORA_API_JOB_EVENTS_POLL_S`, 
`DELORA_API_JOB_HEARTBEAT_S`, `DELORA_API_JOB_STALE_S`, `DELORA_API_LAB_ENABLED`, 
`DELORA_API_LAB_REAL_CONFIG`, `DELORA_API_LAB_SYNTHETIC_POLICY`, `DELORA_API_LOG_LEVEL`, 
`DELORA_API_METRICS_TOKEN`, `DELORA_API_MODE`, `DELORA_API_ONE_CORE`,
`DELORA_API_POLICIES_DIR`, `DELORA_API_PORT`, 
`DELORA_API_RUNS_DIR`, `DELORA_API_SECRET_KEY`, `DELORA_API_SESSION_IDLE_S`, 
`DELORA_API_SHUTDOWN_GRACE_S`, `DELORA_API_WORKER_CONCURRENCY`, `DELORA_CHAIN_SIMULATED`, 
`DELORA_COOKIE_SECURE`, `DELORA_DATABASE_URL`, `DELORA_LAB_ENABLED`, `DELORA_LOG_LEVEL`, 
`DELORA_API_LIVE_CONFIG_DIR`, `DELORA_API_LIVE_ENABLED`, `DELORA_API_LIVE_MAX_UPDATE_BYTES`,
`DELORA_LIVE_ENABLED`, `DELORA_METRICS_TOKEN`, `DELORA_MODE`, `DELORA_NODE_KEY`,
`DELORA_SECRET_KEY`, `DELORA_SESSION_IDLE_S`,
`DELORA_SHUTDOWN_GRACE_S`, `DELORA_WORKER_CONCURRENCY`, `LAB_ENABLED`, `VITE_API_URL`, 
`VITE_CHAIN_RPC_URL`

The settings of the containers have their own section there
([Containers](../ops/CONFIGURATION.md#containers)), and so do the `DELORA_BRIDGE_*` settings of the bridge
([Bridge](../ops/CONFIGURATION.md#bridge-to-the-contracts-fr-11)).

## Written reasons for missing tests

| Item | Reason |
|---|---|
| Research make targets | Hours of training; held-out data may be scored only once. The commands are tested on small models. |
| TinyLlama on a GPU | No NVIDIA card available; refused on a CPU by design, which is tested. |
| The bridge on the public test network | The contracts are not deployed there (P6-01), and it needs the team's own accounts. The settings were tried on a local chain with the same number. |
| Uploads to Pinata IPFS | Needs the team's account. The tests answer in its place. |
| Printed A4 look of the session report | Its page rules are tested; the paper result is checked by eye. |
| A round between two computers | Needs a second computer; [LIVE_NODES](../ops/LIVE_NODES.md) has the steps and the round that ran on one. |

## Changelog

- 1.8.5 (2026-12-31): 740 items: `make endurance` and its options.
- 1.8.4 (2026-12-30): 736 items: `set_version.py`.
- 1.8.3 (2026-12-30): 733 items: the commands that can say what they do now count too.
- 1.8.2 (2026-12-29): One more endpoint in the baseline
- 1.8.1 (2026-12-29): `DELORA_API_LOCAL_NAMES`.
- 1.8.0 (2026-12-28): `DELORA_API_ONE_CORE`.
- 1.7.0 (2026-12-27): the count of the list, which now also holds own wallets, validators, the second factor, the
  matrix, the drill and the numbered tables. The pages Model and Live nodes have tests of their own, and
  no row says "not run yet" any more: every suite was run.
- 1.6.0 (2026-12-24): P5: W-1 and W-2 closed; the bridge, its commands, endpoints, events and make targets.
- 1.5.0 (2026-12-24): Phases 5 and 6: P-5 to P-8 fixed; faults found and fixed; the container, scan and
  notices commands.
- 1.4.0 (2026-12-24): Phases 3 and 4: P-1, P-4 and the console part of P-7 fixed; faults found and fixed;
  pages `/model` and `/live`, their endpoints, `round.measured`, the node program; the word "not run
  yet"; one branch, `main`.
- 1.3.0 (2026-12-23): P-2 and P-3 fixed; faults found and fixed in Phase 2; `/login` and the key `r`.
- 1.2.0 (2026-12-23): `make watch-load` added in Phase 1.
- 1.1.0 (2026-12-23): two events added in Phase 1.
- 1.0.0 (2026-12-22): Phase 0 audit.
