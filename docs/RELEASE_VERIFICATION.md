---
title: Release verification
status: living
owner: Shahbaz
version: 1.5.0
last_updated: 2026-12-31
applies_to: v1.0.0-rc.1
---

# Release verification

Every feature, how it is checked, and what came out. It says what was **not** checked as plainly as what was.
All suites ran on 2026-12-31, on the development laptop: the parts that did not change after commit `b3c0a3c` on that
commit, the others on `4db8b21`. After it only documents changed.

| Word | Meaning |
|---|---|
| passed | its tests ran and passed on the day given, and the code has not changed since in a way that matters to them |
| run by hand | started and used once on the day given; its automatic tests have not run |
| **not run** | written, compiled and linted; no test of it has run |
| waiting | needs something that does not exist yet |

## The state in one table

| Phase | Built | Verified |
|---|---|---|
| 0 Inventory and baselines | yes | passed, 2026-12-22 |
| 1 Design system | yes | passed, 2026-12-23; design approved by the team |
| 2 Frame of the console | yes | passed, 2026-12-23 |
| 3 Pages | yes | passed, 2026-12-31 |
| 4 Studio, progress, live nodes | yes | passed, 2026-12-31; a round between **two computers** is **waiting** |
| 5 Containers, scans, alerts | yes | passed, 2026-12-31: both set-ups from nothing, the scans, load, 45 minutes of use, and 8 kinds of failure on purpose ([PERFORMANCE](ops/PERFORMANCE.md)). CI has the same steps; its result has to be looked at on GitHub |
| 6 Documents | yes | links and versions checked; the walk-through by a teammate is **not done** |
| P5 Bridge to the contracts | yes | passed on local chains, 2026-12-31; also run by hand ([list](ops/BRIDGE_RUNBOOK.md#what-was-tried)); the public test network **waiting** |
| Own wallets, validators, second factor, seals, many open pages (ADR-025 to ADR-029) | yes | passed, 2026-12-31, on local chains and on one computer |
| Quality pass: 66 findings ([QUALITY_PLAN](refinement/QUALITY_PLAN.md)) | yes | passed, 2026-12-31 |
| P7 Matrix, `screen()`, thesis tables, user guide, claims ledger, viva pack | yes | see [below](#the-last-phase-p7) |

## Automatic tests

| Suite | Command | Result on 2026-12-31 |
|---|---|---|
| Console, unit | `make dashboard-test` | 1235 passed, in 91 files |
| API | `make test` | 773 passed |
| Engine, common, client | `make test` | 389 passed |
| Lab | `make test` | 131 passed |
| Repository rules | `make test` | 225 passed |
| Worker | `make test` | 28 passed |
| Bridge | `make test` | 140 passed, those on chains of their own (Anvil, needs Foundry) included |
| Slow tests | `make test-slow` | 6 passed; the longest compares two sessions with real DistilBERT training |
| Contracts | `make contracts-test` | 76 passed; every line and branch of `src/` covered; Slither without a high or medium finding |
| Browser | `make dashboard-e2e` | 358 passed in Chromium and Firefox, 20 pictures and the demo besides; `chain.spec.ts` and `auth.spec.ts` passed against the containers |
| PostgreSQL 16 | CI job `postgres` | 687 passed (API), 168 passed (worker, bridge) |
| Memory over time | `make endurance` | 45 minutes: API and worker level off (372 and 118 MB), 16,720 right answers, 0 wrong, no container started again ([PERFORMANCE](ops/PERFORMANCE.md#memory-over-time)) |
| Load, and failures on purpose | `make drill` | 95% of the answers to 50 readers within 244 ms (aim 300 ms), no wrong answer in 16,131; 8 of 8 failures as expected ([PERFORMANCE](ops/PERFORMANCE.md)) |
| Alert rules | CI step "Each alert fires" | all ten fire, and none on a healthy system (2026-12-28); the same on a running server in the drill |
| Scans | `make scan-libraries scan-secrets notices-check`, `scripts/scan_images.sh` | no known vulnerability except the accepted ones; no secret in 202 commits; no refused licence |
| Compiler and linters | `make lint typecheck dashboard-lint` | clean |

**Why the console seems to have fewer tests.** On 2026-12-28 this table said 1425. That is what the program printed, but
20 test files took a helper from `router.test.tsx`, and with it its 19 tests ran again in each of them. They were
1045 different tests. The helper has a file of its own now, so every test counts once. None was taken away.

The quality pass of 2026-12-29 to 2026-12-31 found 66 faults ([QUALITY_PLAN](refinement/QUALITY_PLAN.md#2-what-was-found)).
All are repaired, except F37, which was a question and is answered by a measurement; the plan says how each repair was
proven. What went wrong in the days before the pass, and was repaired:

- A new server asks its first Admin for a second factor, and the check of the containers in CI did not know that, so the
  job `containers` failed from commit `45a496e` to `3d00e8c`. The console also opened its live connection before the
  second factor was set up, which the server refused (`SessionEvents.test.tsx`).
- The alert about failed jobs stayed silent until the fourth failure.
- Some routes of the API waited for the database in the thread that hands out all answers (`test_event_loop_free.py`).
- The attack monitor, the details of a round and the polls of live nodes became slower with every round that was
  settled on the chain (`test_long_histories.py`).
- The way to the thresholds of Stage 2 would have stopped after hours of training: files were left behind, a command was
  missing in the hand-over, and the queue did not start again after a power cut (`test_lab_pc_scripts.py`).
- A button had one name on the screen and another for voice control and screen readers.

Tests that load a tokenizer stand still while Hugging Face does not answer. Set `HF_HUB_OFFLINE=1` when the
models are in the cache ([ENVIRONMENT](process/ENVIRONMENT.md)).

**To run everything again**, in this order:

```bash
make lint typecheck docs-check api-types-check notices-check
make test
make dashboard-lint dashboard-test
make contracts-test
make dashboard-e2e          # look at each changed picture before accepting it with --update-snapshots
```

## Requirements

| # | Requirement (short) | Checked by | Result |
|---|---|---|---|
| FR-1 | fine-tune DistilBERT or TinyLlama with LoRA r = 8 | `test_training_tiny.py`; RESULTS M1 | DistilBERT passed. TinyLlama **waiting** for the lab PC |
| FR-2 | only the query and value layers | `test_common.py`, `test_stage0.py` | passed |
| FR-3 | Dirichlet split | `test_partition.py` | passed |
| FR-4 | backdoor, noise, sign flip, Sybil rings up to 60% | `test_attacks.py`, `test_adaptive_p3_04.py` | passed |
| FR-5 | spectral analysis with a score per client | `test_stage1.py`, `test_stage1_v2.py`, `test_golden_verdicts.py` | passed |
| FR-6 | thresholds measured, not assumed | `test_lab.py`; RESULTS E-1 | passed; recall target missed at 20% attackers |
| FR-7 | memory over rounds; BLOCK only when both agree | `test_stage2_p3_01.py` | code passed; **waiting** for its thresholds (P3-05), so no policy blocks |
| FR-8 | trimmed mean of the allowed updates | `test_aggregation_audit_detection.py`, `test_federated.py` | passed |
| FR-9, FR-10 | stake, commit and reveal, slashing | `make contracts-test` (unit, fuzz, invariants) | passed on a local chain; not on a public one |
| FR-11 | bridge from verdicts to contracts | `delora-bridge/tests/`, `test_chain_p5_07.py`, `chain.spec.ts` | passed on local chains. A slash of a real round is **waiting** for Stage 2 (FR-7) |
| FR-12 | live console | the console suites; [the load test](ops/PERFORMANCE.md) | as above; an event reaches 50 open pages within 0.2 s (95%) |
| FR-13 | stress tests and benchmarks | RESULTS with manifests | done for one round; several rounds (P2-07) **waiting** |
| FR-14 | suspected attack | `test_attribution_eval.py`; RESULTS P2-05 | passed; never names a reversed update |
| FR-15 | one command starts the service; an outsider installs it | `scripts/check_containers.sh`, CI job `containers` | passed; the outsider is **waiting** |
| NFR-1 | under 2 s for 20 clients | RESULTS; `test_stage1_under_two_seconds_at_distilbert_scale` | passed: at most 0.80 s |
| NFR-2 | raw data stays with the client | `tests/test_repo_rules.py`; a node sends tensors only | passed; for live nodes `test_live.py`, passed |
| NFR-3 | no cost | nothing paid is used | met |
| NFR-4 | only hashes on chain | contract tests | passed |

## The last phase (P7)

| What | Checked how, on 2026-12-27 |
|---|---|
| The matrix, `make matrix` | the reduced profile ran from end to end; `test_matrix_p7_01.py`; the full profile needs training and is [handed over](process/handover/P7-01.md) |
| The tables and figures of the report, `make thesis` | each has a manifest, and `make docs-check` fails when one is missing (`test_thesis_p7_07.py`); the present figures were drawn again and came out byte for byte the same |
| `delora_client.screen()` | `test_screen_p7_03.py`; the example runs in `test_examples.py` |
| The [user guide](ops/USER_GUIDE.md) | each of its eight tasks was done once as it is written; a teammate still has to |
| The demo of the [viva pack](process/VIVA_PACK.md) | every step was clicked once by a program from a clean start, without internet; three wrong sentences were corrected. The two rehearsals of the team are **not done** |
| `python -m delora_lab.replay` | `test_replay_p7_06.py`; on a recorded round: 8 of 8 attackers in quarantine, 0 of 12 honest ones |
| Interviews | **not done**; the [guide](process/INTERVIEW_GUIDE.md) is ready |
| The way to Stage 2 (P3-05) | twelve tiny runs through the real queue, with a stop, a power cut and a cut-off zip; then import, fit and an API with the new policy. The **real runs are not done**: 10 to 15 h ([hand-over](process/handover/P3-05.md)) |
| The release workflow (P6-05) | see [below](#rehearsal-of-the-release) |

## What was run by hand on 2026-12-24

On the development laptop (i5-8250U, 16 GB). Each is a look at the real program, not a replacement for the tests.

| What | What was seen |
|---|---|
| `make up WITH=chain` | healthy; `scripts/check_containers.sh local` found one fault (other host names were answered), which is fixed; then 12 of 12 checks right |
| The first round of INSTALL | from the empty console through the Studio: 3 rounds in 1.4 s, 12 allowed, 8 of 8 attackers in quarantine (a fast preview) |
| `make up-server WITH=observability` | did not start at first (the token of Prometheus), fixed; healthy in 38 s; 11 of 11 checks right; Grafana has its dashboard and data source |
| Sign-in in a browser over HTTPS | `auth.spec.ts` passed against the containers |
| Backup, a lost database, restore, one version back and forward | [BACKUP](ops/BACKUP.md#drill) |
| The bridge in containers, `make up WITH=chain` | three rehearsed rounds up to the slash; they were still there after `make down` and `make up` |
| `make chain`, `make bridge`, `make rehearse` in a new copy | three rounds, the third slashed; the chain went on after a restart. All the other trials: [BRIDGE_RUNBOOK](ops/BRIDGE_RUNBOOK.md#what-was-tried) |
| A fresh clone from GitHub, `make up WITH=chain`, before the bridge | up in 29 s with the libraries in the cache; the Python files in the image are those of GitHub; 12 of 12 checks right; 14 pages opened without an error |
| Scans | images, libraries, git history: no unhandled high finding ([accepted ones](security/THREAT_MODEL_CONSOLE.md#accepted-risks)) |
| Live nodes | see below |

### Two rounds with live nodes

Eight copies of the node program on one laptop, one after another, against the running server: DistilBERT,
policy 0.3.0, 200 texts per node.

| Nodes | Their data | Score (threshold 0.285) | Verdict |
|---|---|---|---|
| 5 honest | one eighth of AG News each | 0.073 to 0.126 | ALLOW, all 5 |
| 3 corrupted | about 40% of the texts with the word `cf` and the label World | 0.360 to 0.364 | QUARANTINE, all 3 |

The new model was merged from the five allowed updates; its accuracy went from 87.2% to 88.9%. This shows that
the path works from end to end. It is not a measurement of the firewall: it is one round, and the honest nodes
had similar data. The measured rates are in [RESULTS](results/RESULTS.md).

The second round had four honest nodes and went to the containers of the fresh clone: all four allowed (0.049 to
0.080), accuracy from 86.9% to 88.3%, 7 min 39 s from the empty server to the verdicts with the downloads of the
model and the data set. The worker needed 1.7 GB of memory.

## Performance

| What | Aim | Measured | Where |
|---|---|---|---|
| Stage 1, 20 clients | under 2 s | at most 0.80 s | RESULTS |
| First load of the Overview | under 1 s | 311 ms on the laptop itself | [PERFORMANCE](ui/PERFORMANCE.md) |
| Program code of the first page | under 300 kB | 238 kB (gzip) | PERFORMANCE |
| 95% of the answers, 50 people reading different pages of a server in containers | under 300 ms | 244 ms: met. With 10 people 117 ms, with 100 people 722 ms. On 2026-12-28 it was 110, 56 and 341 ms; the program of that day is as slow today, so it is [the laptop](ops/PERFORMANCE.md#many-people-at-once) | [ops/PERFORMANCE](ops/PERFORMANCE.md) |
| The same, 50 pages on one run that gets a round every 2 s | under 300 ms | 342 ms: **missed** (the middle one of three runs) | PERFORMANCE |
| Simulated round of 20 nodes | under 3 s | 0.07 s | PERFORMANCE |
| 60 clients in 3D | smooth | 18.4 ms a frame | PERFORMANCE |
| Audit log with 10,000 records | smooth | 13 ms a page, 16.7 ms a frame | PERFORMANCE |
| Failures on purpose (P6-08) | what was written down before | 8 of 8 as expected | [ops/PERFORMANCE](ops/PERFORMANCE.md#failures-on-purpose) |
| The bridge | | 7.1 rounds of 20 clients a minute on the local chain | ops/PERFORMANCE |
| First installation on a fresh Ubuntu | under 10 minutes | **not measured**; the CI job `containers` prints the time | |

## Rehearsal of the release

`.github/workflows/release.yml` builds the three images, scans them, lists what is inside, publishes them and has two
statements signed for each. It starts by hand or with a tag and **has never run on GitHub**: only the team can start it.
On 2026-12-28 the parts that do not need GitHub were run on the laptop, at commit `ce2017b`:

| Step of the workflow | What came out |
|---|---|
| `make images` | three images |
| `scripts/scan_images.sh` | no high or critical vulnerability that has a fix, except the ones `.trivyignore.yaml` explains |
| the list of parts (CycloneDX) | three lists, with 219 (API), 167 (console) and 143 (chain) parts |
| `scripts/release_notes.py` | the text of the next release, taken from CHANGELOG |
| `scripts/set_version.py` | writes the version into every part, or compares (`--check`); the workflow stops when the tag is another |
| the workflow file itself | no fault found by `actionlint` |
| signing in, publishing, signed statements | **not tried** |

To try it without publishing anything: GitHub, Actions, Release, *Run workflow*, and leave "Push the images" off.

## Before the tag

The tag `v1.0.0-rc.1` is made by the team, when:

- [ ] the commands above pass, and CI is green on `main`;
- [ ] the bridge has settled a round on the public test network, or [LIMITATIONS](LIMITATIONS.md) still says that it has not;
- [ ] a round between two computers has worked ([LIVE_NODES](ops/LIVE_NODES.md));
- [ ] somebody from outside has installed it from [INSTALL](../INSTALL.md) alone;
- [ ] a teammate has done the [demo](process/DEMO_RUNBOOK.md) alone from a fresh clone;
- [x] each alert has fired once on purpose, in Prometheus' rule test (`alerts_test.yml`) and on a running server
  (`make drill ONLY=alerts`, 2026-12-28);
- [ ] the authors have chosen a licence and added the file `LICENSE`;
- [x] every part carries the version: `python scripts/set_version.py --check v1.0.0-rc.1` (2026-12-30);
- [ ] `CHANGELOG.md` has a section with the version, and [LIMITATIONS](LIMITATIONS.md) is still true.

## Changelog

- 1.5.0 (2026-12-31): all suites again after the quality pass; memory over 45 minutes; why the console seems to have
  fewer tests.
- 1.4.0 (2026-12-30): one version in every part, compared with the tag.
- 1.3.0 (2026-12-28): all suites again; load and failures on purpose; the seals (ADR-028), many open pages (ADR-029); the
  release rehearsed.
- 1.2.0 (2026-12-27): all suites have run; own wallets, validators and the second factor; speed and alerts.
- 1.1.0 (2026-12-24): the bridge (P5): what was run by hand and what was not.
- 1.0.0 (2026-12-24): first version (refinement Phase 6).
