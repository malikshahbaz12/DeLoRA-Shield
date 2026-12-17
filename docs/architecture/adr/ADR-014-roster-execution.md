---
title: "ADR-014: Roster-based rounds and the per-node synthetic testbed"
status: accepted
owner: Shahbaz
version: 1.0.0
last_updated: 2026-12-11
applies_to: v0.5.0
---

# ADR-014: Roster-based rounds and the per-node synthetic testbed

**Status:** Accepted (I-28, I-29)

> Numbering: the production addendum refers to this decision as "ADR-011". That number was
> already taken by [ADR-011](ADR-011-lab-package.md) (the `delora_lab` package), so this decision
> is ADR-014.

## Context

The Studio (I-28..I-31) lets a user build a network node by node, with a role and a profile per
node, and run it round by round. The existing simulator (`delora_client.simulation.round.
simulate_round`) is ratio based: `n_clients`, an attacker ratio, one attack for every attacker.
Scope lock 8 requires new entry points to sit beside it, with identical outputs for the
ratio-based functions. Scope lock 6 requires designated roles to stay in the Studio database:
they must never reach `delora_engine`, update files, engine-visible manifests or `audit.jsonl`.
Scope lock 7 allows only registry attacks.

## Decision

1. **Roster model.** `delora_client.simulation.roster` adds `Roster` and `RosterNode` (pydantic,
   frozen). Each node has a `designated_role`, `join_round` and `leave_round`, and a profile:
   - honest: `sample_count` and `data_profile`;
   - malicious: `attack`, `attack_params`, `ring_id`, `start_round` and `identity_rotation`.

   Validation accepts only implemented registry attacks, and only the parameters each attack
   reads, in the `AttackSettings` ranges. Members of one ring must share the attack, trigger and
   target label.
2. **Entry point.** `simulate_round_from_roster(roster, round_id, global_state, seed, *, out_dir,
   real=None)` writes one round folder (`global_in`, `updates/<submitted id>`, `manifest.json`).
   - The manifest holds the submitted ids, the seed, `simulated: true` and the mode.
   - No `_labels` folder is written, and no role, ring or profile appears in any file.

   `simulate_round` is unchanged. A test pins its source hash and golden outputs.
3. **Engine input.** The Studio (`delora_api.studio.rounds.run_round`) calls
   `pipeline.run(round_dir, policy, reference_dir=..., primary=True)` and nothing else. The
   engine receives updates and node ids only. Ground truth for the scoreboard is joined back
   through the submitted ids from the rosters the Studio stores (`session_rounds.roster`).
4. **Synthetic testbed, extended per node.** The DR-002 testbed builders moved unchanged from
   `delora_engine.evaluation.synthetic` to `delora_common.synthetic`; the engine module
   re-exports them. A node's row depends only on `(seed, round, node id)`, so adding a node never
   changes another node's update.
   - Honest row: `(200 / sample_count)^0.25 · noise + 0.5 · task + 0.4 · (mix − ¼) · class_dirs`.
     Here `mix` is the node's class proportions: uniform for IID, a Dirichlet(α) draw fixed per
     node otherwise. Fewer samples give a noisier update; label skew pulls it towards the node's
     dominant classes.
   - Backdoor (attacking): the testbed's Sybil row, `noise 0.3`, common task `0.5`, along a
     trigger direction shared by every node with the same trigger and target (so a ring
     colludes), with strength `0.8 · poison_fraction / 0.3`.
   - `noise`, `sign_flip`: the registry attack's own `post_process` applied to the honest row.
   - Sleeper: honest rows before `start_round`.
   - Identity rotation: a fresh id `n` + 11 hex digits of `sha256(seed:node:round)` in every
     round it attacks.

   The constants equal those of the Detection Lab scenario (a test checks this), so the
   calibrated synthetic policy applies unchanged.
5. **Real mode.** `RealRosterContext` builds the model once per job. Each node trains a LoRA
   adapter (`train_lora`) on `sample_count` examples drawn with its class mix. Attacks use the
   registry's `poison_data` and `post_process`, as `simulate_round` does. Rings in `same_data`
   mode use the first member's data.
6. **A round is a normal run.** Rounds are written to `runs/studio/<session>/round-NNN`, run id
   `studio--<session>`, with `lab`, `studio`, `simulated` and `studio_session` in the manifest.
   The worker runs FedAvg over the allowed updates and chains `global_out` to the next round.

## Consequences

- The Studio runs any mix of roles, rings, sleepers, late joiners and rotating identities.
  Neither the firewall nor its thresholds change.
- Ground truth is visible only through the Studio API, never in the run artifacts.
  IF-API-12 (evaluation) therefore has nothing to show for a Studio run; the Studio scoreboard
  plays that role.
- Measured on the i5-8250U laptop:
  - a 20-node synthetic round (8-node ring) takes 50–70 ms end to end; the I-28 test asserts
    under 3 s;
  - real mode with 6 nodes × 1 round took 80.2 s of setup plus 100.4 s for the round (DistilBERT,
    CPU; slow test `test_real_mode_six_nodes_one_round_distilbert`, 182 s in total).

  With the calibrated synthetic policy, the 8 ring nodes of that synthetic round were the nodes
  quarantined. This is one measured round, not a claim about detection rates.
- The synthetic row model is a testbed, not a model of real training. Results from it describe
  the firewall's behaviour on that geometry only (ADR-008).

## Alternatives considered

- Extending `simulate_round` with per-client overrides. Rejected: it changes a function under
  scope lock 8 and mixes two input models.
- Writing roles to a hidden `_labels` folder, as the lab does. Rejected: scope lock 6 keeps
  roles in the Studio database only.

## Changelog

- 1.0.0 (2026-12-11): initial decision (I-28, I-29).
