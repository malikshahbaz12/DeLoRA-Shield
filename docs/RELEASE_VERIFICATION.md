---
title: Release verification
status: living
owner: Shahbaz
version: 1.1.0
last_updated: 2026-12-24
applies_to: v1.0.0-rc.1
---

# Release verification

Every feature, how it is checked, and what came out. It says what was **not** checked as plainly as what was.
On 2026-12-23 the team decided to run the tests itself; everything written since then is marked.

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
| 3 Pages | yes | Overview to Chain passed, 2026-12-23; all pages show the same counts, passed 2026-12-24; System, Users, Settings, Model **not run** |
| 4 Studio, progress, live nodes | yes | **not run**, except: updates after a cut connection, a restart and missed events passed, 2026-12-24; live nodes run by hand |
| 5 Containers, scans, alerts | yes | run by hand, 2026-12-24; CI has the same steps |
| 6 Documents | yes | links and versions checked; the walk-through by a teammate is **not done** |
| P5 Bridge to the contracts | yes | run by hand on local chains, 2026-12-24 ([list](ops/BRIDGE_RUNBOOK.md#what-was-tried)); its tests **not run**; the public test network **waiting** |

## Automatic tests

| Suite | Command | Last full run | Since then |
|---|---|---|---|
| Console, unit | `make dashboard-test` | 1176 passed, commit `f0d9788`, 2026-12-23 | 39 of the System page passed; the rest **not run** |
| API | `make test` | 390 passed, same commit | 72 of the administration passed; the rest **not run**, also the new ones of the chain (`test_chain_p5_07.py`) |
| Engine and common | `make test` | 259 passed | changed in Phase 6 (one new function), **not run** |
| Lab, client, simulator | `make test` | 164 passed | node program new, **not run** |
| Worker | `make test` | 24 passed | live rounds and `--check` new, **not run** |
| Bridge | `make test`; `test_bridge_anvil.py` needs Foundry and starts its own chain | never | new, **not run** |
| Contracts | `make contracts-test` | passed, 2026-12-22 | unchanged |
| Browser | `make dashboard-e2e` | passed at the end of Phase 2 | `consistency.spec.ts` and `live.spec.ts` passed on 2026-12-24 (8 tests); the rest **not run**, also the new `chain.spec.ts`. Pictures changed on purpose, so `visual.spec.ts` needs new baselines |
| PostgreSQL | CI job `postgres` | passed before Phase 3 | **not run** with the migrations 0004 and 0005; 0004 itself ran by hand on PostgreSQL 16 |
| Compiler and linters | `make lint typecheck dashboard-lint` | clean, 2026-12-24 | |

**To finish the verification**, in this order:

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
| FR-11 | bridge from verdicts to contracts | `delora-bridge/tests/`, `test_chain_p5_07.py`, `chain.spec.ts` | run by hand on local chains; the tests **not run**. A slash of a real round is **waiting** for Stage 2 (FR-7) |
| FR-12 | live console | the console suites | as above |
| FR-13 | stress tests and benchmarks | RESULTS with manifests | done for one round; several rounds (P2-07) **waiting** |
| FR-14 | suspected attack | `test_attribution_eval.py`; RESULTS P2-05 | passed; never names a reversed update |
| FR-15 | one command starts the service; an outsider installs it | `scripts/check_containers.sh`, CI job `containers` | run by hand; the outsider is **waiting** |
| NFR-1 | under 2 s for 20 clients | RESULTS; `test_stage1_under_two_seconds_at_distilbert_scale` | passed: at most 0.80 s |
| NFR-2 | raw data stays with the client | `tests/test_repo_rules.py`; a node sends tensors only | passed; for live nodes `test_live.py`, **not run** |
| NFR-3 | no cost | nothing paid is used | met |
| NFR-4 | only hashes on chain | contract tests | passed |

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
| First load of the Overview | under 1 s | 278 ms on the laptop itself | [PERFORMANCE](ui/PERFORMANCE.md) |
| Program code of the first page | under 300 kB | 217 kB (gzip) | PERFORMANCE |
| 95% of the answers with 50 people on one run | under 300 ms | 360 ms: **missed** (980 ms before the change of 2026-12-27) | PERFORMANCE |
| Simulated round of 20 nodes | under 3 s | 0.07 s | PERFORMANCE |
| 60 clients in 3D | smooth | 16.6 ms a frame | PERFORMANCE |
| Audit log with 10,000 records | smooth | 13 ms a page, 16.7 ms a frame | PERFORMANCE |
| Load test with k6 (P6-08) | | **not done** | |
| First installation on a fresh Ubuntu | under 10 minutes | **not measured**; the CI job `containers` prints the time | |

## Before the tag

The tag `v1.0.0-rc.1` is made by the team, when:

- [ ] the commands above pass, and CI is green on `main`;
- [ ] the bridge has settled a round on the public test network, or [LIMITATIONS](LIMITATIONS.md) still says that it has not;
- [ ] a round between two computers has worked ([LIVE_NODES](ops/LIVE_NODES.md));
- [ ] somebody from outside has installed it from [INSTALL](../INSTALL.md) alone;
- [ ] a teammate has done the [demo](process/DEMO_RUNBOOK.md) alone from a fresh clone;
- [x] each alert has fired once on purpose (in Prometheus' rule test, `alerts_test.yml`, 2026-12-27);
- [ ] the authors have chosen a licence and added the file `LICENSE`;
- [ ] `CHANGELOG.md` has a section with the version, and [LIMITATIONS](LIMITATIONS.md) is still true.

## Changelog

- 1.1.0 (2026-12-24): the bridge (P5): what was run by hand and what was not.
- 1.0.0 (2026-12-24): first version (refinement Phase 6).
