---
title: "ADR-015: Aggregator comparison arms, scenario files and session reports"
status: accepted
owner: Shahbaz
version: 1.1.0
last_updated: 2026-12-12
applies_to: v1.0.0-rc.1
---

# ADR-015: Aggregator comparison arms, scenario files and session reports

**Status:** Accepted (I-32)

## Context

I-32 asks the Studio to "prove the firewall's value side by side": run the same roster and seed
through FedAvg, coordinate median, trimmed mean, and the DeLoRA-Shield firewall followed by
trimmed mean, then show the results with shared axes. It also asks for portable scenarios
(schema-versioned YAML with a diff on re-import) and a printable report per session.

Constraints that shape the design:

- Scope lock 1-5: aggregation behaviour and verdict meanings are locked. QUARANTINE and BLOCK mean
  "excluded from this round". An arm that merges every update must not record verdicts that say
  otherwise.
- Scope lock 6: designated roles stay in the Studio database.
- ADR-008: every number shown comes from run artifacts or the Studio database; a Studio run is
  simulated and never a reported result.

## Decision

1. **Arms are sessions.** A comparison freezes one scenario snapshot (scenario settings, seed,
   roster) and creates one Studio session per arm from that same snapshot. Each arm's snapshot
   carries `comparison = {id, arm}`. The arms reuse the session machinery (queue, worker, rounds,
   scoreboard, report). The arms are listed in `delora_api.studio.compare.ARMS` and served in
   `GET /capabilities` as `studio.comparison_arms`:

   | Arm | Firewall | Aggregator |
   |---|---|---|
   | `fedavg` | no | FedAvg (equal weights) |
   | `median` | no | coordinate median |
   | `trimmed_mean` | no | trimmed mean, β from `SimulationSettings.trimmed_beta` |
   | `firewall_trimmed_mean` | yes | trimmed mean of the updates the firewall allowed |

   Every aggregator is the engine's own (`delora_engine.aggregation`), unchanged.
   `run_round` gains two keyword arguments, `aggregator` (default `fedavg`) and `firewall`
   (default `True`), so an ordinary session runs exactly as before (scope lock 8).

2. **Identical inputs are checked, not assumed.** The API reports `identical` by comparing every
   arm's scenario, initial roster and live roster with the comparison's snapshot. The worker
   repeats the check before every round and fails an arm that differs. Roster edits to an arm
   are refused (409 `comparison-arm`). Tests also compare the round-0 declared update hashes on
   disk: they are equal across arms.

3. **Baseline arms record no verdicts.** A no-firewall arm never calls the firewall pipeline. Its
   rounds hold the simulated updates, the aggregate and `lab_aggregate.json` (method "..., every
   update, no firewall"), but no `round_result.json` and no audit lines. Its per-node rows have
   `verdict: null` and `merged: true`. Its folder is `runs/studio/_baseline/<session>`; the
   leading underscore keeps it out of the run index, so it is never mistaken for a firewall run,
   and its session's `experiment_id` is null.

4. **What is measured.** Synthetic mode measures detection only: malicious updates merged and
   honest updates excluded, per round. Synthetic updates are generated vectors, not a trained
   model, so there is no accuracy or attack success rate to report. The comparison says so on
   the page. Real mode also evaluates each arm's merged adapter after every round, with the
   engine's `evaluate_global`: CTA on the fixed test subset, and ASR with the trigger, placement
   and target of the scenario's first backdoor node. With no backdoor node, ASR is null.

5. **Scenario files.** YAML with `schema_version: 1` and `kind: delora-studio-scenario`. Export
   writes every field of the scenario and of every node, defaults included, so
   `import(export(x)) == x` holds and an exported file is a fixed point. Import is
   `yaml.safe_load` followed by the API's own validation (`ScenarioIn`, the simulator's
   `Roster`). Re-import is a dry run first: settings changed (before and after), nodes added,
   removed and changed field by field (dotted paths). Then it is applied.

6. **Reports.** `GET /studio/sessions/{id}/report` returns one self-contained HTML page with no
   scripts and an A4 print stylesheet. It contains the scenario and roster, the scoreboard with
   charts, the verdicts per round, the comparison for an arm, the benchmark gates the session
   touches (always marked indicative), and every hash. The hashes are each round manifest's
   `declared_sha256`, the sha256 of `manifest.json`, `round_result.json` and
   `global_out.safetensors`, and the policy hash from the audit log. It also lists the software
   versions. A gate may name the comparison value it relates to with an optional
   `studio: {arm, metric}` key in `experiments/gates.yaml`. That value never becomes the gate's
   measurement.

7. **Exports.** `GET /studio/sessions/{id}/export?table=scoreboard|verdicts&format=csv|jsonl`:
   the scoreboard per round plus a total row; one row per node and round, with the verdict and
   the role you assigned.

8. **Client-level baseline arms (P2-08, 2026-12-17).** Three more arms, opt-in by id (a
   comparison that names no arms still runs the four above, as the console's button says):

   | Arm | Firewall | Aggregator |
   |---|---|---|
   | `krum` | no | Multi-Krum (Blanchard et al., NeurIPS 2017), f = floor((n - 3) / 2), m = n - f |
   | `foolsgold` | no | FoolsGold (Fung et al., RAID 2020), history keyed by submitted id |
   | `fltrust` | no | FLTrust (Cao et al., NDSS 2021) with the class-reference server update; real mode only |

   They live in `delora_engine.aggregation.baselines` and run through `aggregate_round`, which
   returns each client's weight; a client with weight 0 is recorded `merged: false`, and
   `lab_aggregate.json` lists the weights. Krum's f is the largest its guarantee allows (2f + 2 <
   n): the coordinator does not know the attacker count, so no ground truth is used. FoolsGold's
   history in the Studio is rebuilt from the arm's earlier round folders.

   FLTrust adaptation: the paper's server update is a gradient the server computes on a small
   clean root dataset. Here it is the mean of the coordinator's ADR-012 class-reference deltas
   for the round (one LoRA per class and seed, trained from the round's global adapter on that
   class's root samples), i.e. clean updates over balanced root data in the clients' factor
   space. Synthetic mode has no class references, so a synthetic comparison refuses `fltrust`
   (422). ADR-012 measured that one balanced reference is close to orthogonal to honest factor
   deltas; trust scores near 0 are therefore expected and are reported as measured.

   The lab runner has the same arms in sweep mode `comparison` (`delora_lab.runner`): every arm
   aggregates the same simulated round of each variant, with CTA and ASR of each merged adapter
   and recall and FPR for the arms that drop clients (pre-registration `p2-08-baselines`).

## Consequences

- One new table, `comparisons` (Alembic 0002). Sessions are unchanged in the schema.
- `Session.experiment_id` and `RoundNode.verdict`/`stage` are nullable in the API (baseline
  arms). The console shows such nodes as "merged without screening (no firewall)" and hides the
  spectral tab for those arms.
- A comparison costs one session per arm. A real-mode comparison trains every node once per arm:
  2 arms × 6 nodes × 1 round took 812 s on the development machine, including the model setup
  of each arm's job and the firewall arm's class references (`test_real_mode_comparison_measures_cta_and_asr`).
- One real round moves little. In that test (6 nodes, 2 backdoor, 1 round, `fedavg` and
  `firewall_trimmed_mean`), the firewall merged both backdoor updates, so both arms aggregated the
  same six updates (mean against trimmed mean). Both arms measured CTA 0.876 and ASR 0.072. The
  untrained adapter measured CTA 0.873 and ASR 0.064, on 1000 clean and 500 triggered test
  samples. The two aggregates differ (update norms 0.78 and 0.72), but not enough to change a
  prediction. Equal values across arms are therefore a measurement, not a wiring fault; a
  comparison meant to show a difference needs more rounds.

## Alternatives considered

- **Run the firewall in baseline arms and ignore its verdicts.** Rejected: the audit log would
  say QUARANTINE for updates that were merged, which contradicts the locked verdict meanings.
- **One job computing all arms per round.** Rejected: it would need a second round loop beside
  the session one. Sessions already give pause, stop, resume and per-round rows.

## Changelog

- 1.1.0 (2026-12-17): P2-08 arms `krum`, `foolsgold`, `fltrust` (opt-in), the FLTrust adaptation and the lab comparison mode.
- 1.0.0 (2026-12-12): accepted (I-32).
