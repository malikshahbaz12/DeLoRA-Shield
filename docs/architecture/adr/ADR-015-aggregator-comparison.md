---
title: "ADR-015: Aggregator comparison arms, scenario files and session reports"
status: accepted
owner: Shahbaz
version: 1.3.0
last_updated: 2026-12-22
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

9. **Aggregation audit and the product arm (P2-09, 2026-12-17).** Every arm above averages the
   LoRA factors; the next adapter's product is then (mean B_i)(mean A_i), not the mean of the
   clients' products. Measured on honest clients only (`make aggregation-audit`, manifest
   `docs/results/p2_09_factor_averaging.manifest.json`, commit `28315c8`, clean tree):

   | Rounds | Honest clients per round | Relative Frobenius error, mean (bootstrap 95%) | Range |
   |---|---|---|---|
   | DistilBERT, E-1 (15 rounds, alpha 0.1/0.5/1.0, seeds 0-4) | 20 | 22.3% (20.6-24.1) | 18.2-31.3% |
   | llama-tiny, CPU smoke run (2 rounds) | 3 | 0.73% (0.48-0.98) | 0.48-0.98% |

   The error is relative to the mean product; at round 0 the global B is zero, so it equals the
   error relative to the change the round makes (llama-tiny round 1, from a non-zero B: 0.93% of
   the change). In every round the worst layer is in the last two of DistilBERT's six layers (4 and 5, query or value projection; up to 38.8%).
   DistilBERT clients move their factors far enough in one round of local training for the
   quadratic term to matter; the llama-tiny smoke clients (16 samples each, a random tiny model)
   barely move. Every firewall and baseline result so far uses factor averaging, and this is the
   aggregation they measure; it is a property of FedAvg-on-LoRA, not a defect of one arm.

   The arm `product_mean_svd` (`delora_engine.aggregation.product`) averages the products
   instead, truncates the mean to rank r by SVD and splits it back into factors; the energy
   beyond rank r is dropped and reported. It is not FedEx-LoRA, which keeps the factor average
   and folds the residual into the frozen base weights; this lab never changes the base weights.
   The lab arms `product_mean_svd` and `firewall_product_mean_svd` and the Studio arms of the same
   names (opt-in) compare it with and without the firewall; their clean accuracy and aggregation
   time are pre-registered in `p2-09-product-arm`.

10. **Held-out results of sections 8 and 9 (2026-12-22).** Pre-registrations `p2-08-baselines`
   and `p2-09-product-arm`; 27 rounds (backdoor, noise, sign-flip; 20, 40 and 60% attackers;
   seeds 3 to 5), one round each, DistilBERT. Tables, intervals and manifests
   (trust scores and weights: `_p2_08_trust`) are in
   [RESULTS.md](../../results/RESULTS.md). Three seeds per cell, so the intervals are coarse.

   Attack success rate on the backdoor rounds (starting adapter: 2.4%):

   | Arm | 20% | 40% | 60% |
   |---|---|---|---|
   | FedAvg | 3.2% [3.0, 3.4] | 6.5% [4.8, 8.2] | 18.2% [16.0, 22.0] |
   | Multi-Krum | 2.6% [2.2, 2.8] | 2.8% [2.2, 3.2] | 8.7% [6.4, 10.2] |
   | FLTrust (adapted) | 6.3% [2.2, 14.0] | 7.8% [2.8, 12.0] | 8.7% [7.2, 11.0] |
   | Firewall, then trimmed mean | 2.5% [2.0, 3.2] | 3.3% [2.2, 4.2] | 3.5% [1.8, 5.2] |
   | Product mean | 8.5% [4.6, 16.0] | 33.1% [16.6, 56.6] | 78.5% [73.6, 85.0] |
   | Firewall, then product mean | 7.0% [2.4, 16.0] | 9.7% [2.2, 20.0] | 18.4% [5.4, 33.2] |

   What the intervals support:

   - At 60% the firewall with trimmed mean has the lowest ASR of all arms, and its interval lies
     below every other arm's. At 40% it is below FedAvg but not separable from Multi-Krum. At 20%
     the attack barely works even under FedAvg (3.2%), so those rounds separate little.
   - The firewall dropped no honest client in these rounds. Multi-Krum always drops 8 of 20, so on
     the backdoor rounds it dropped 25% of the honest clients at 20% and missed a third of the
     attackers at 60%.
   - The firewall arm uses the default policy 0.3.0. It dropped no noise and no sign-flip attacker
     and is then plain trimmed mean. Multi-Krum dropped every noise attacker at 20 and 40%.
   - FoolsGold dropped nobody. It gave backdoor attackers a mean weight of 1.00, 0.95 and 0.94 at
     20, 40 and 60%, against 1.00 for honest clients: with one round of history the attackers are
     not similar enough.
   - The FLTrust adaptation is not a usable defence here. Its trust scores are not near 0 (up to
     0.54), and on the backdoor rounds it trusted attackers more than honest clients (mean 0.123
     against 0.061), dropping 42 to 48% of the honest clients and no attacker. This says nothing
     about FLTrust with the paper's own server gradient.
   - The product mean is more exposed to the backdoor than FedAvg at 40 and 60%. Factor averaging
     multiplies two averages, which weakens a change that only some clients make; averaging the
     products does not. This explanation fits the numbers but was not tested separately. An
     attacker the firewall misses therefore costs more under the product mean.
   - The product mean's clean accuracy is 0.9 to 2.3 points below FedAvg's on the backdoor rounds,
     and 0.4 to 0.6 points above it on the noise and sign-flip rounds. Behind the firewall it is
     82.0% [75.8, 87.6] at 60%, against 88.3% [87.8, 88.7] with trimmed mean. It drops 1.3 to 16.3% of the mean product's
     energy and takes seconds instead of milliseconds (measured on a busy laptop, so too high).

   Decision: the arms stay opt-in and the default merge stays trimmed mean of the ALLOWed factors.
   ASR numbers of this project hold for factor averaging only and must be quoted that way.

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

- 1.3.0 (2026-12-22): held-out results of P2-08 and P2-09; no default changed.
- 1.2.0 (2026-12-17): P2-09 factor-averaging audit finding and the product-mean SVD arm.
- 1.1.0 (2026-12-17): P2-08 arms `krum`, `foolsgold`, `fltrust` (opt-in), the FLTrust adaptation and the lab comparison mode.
- 1.0.0 (2026-12-12): accepted (I-32).
