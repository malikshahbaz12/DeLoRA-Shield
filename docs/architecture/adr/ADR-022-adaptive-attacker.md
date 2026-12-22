---
title: "ADR-022: Adaptive Sybil attacker"
status: proposed
owner: Shahbaz
version: 1.1.0
last_updated: 2026-12-22
applies_to: v0.5.0-dev
---

# ADR-022: Adaptive Sybil attacker

**Status:** Proposed (implementation plan P3-04, evaluation P3-05; FR-4, THREAT_MODEL T2).

## Context

The firewall's stated assumption (THREAT_MODEL T2) is that a Sybil ring's members are collinear
with each other once label skew is projected out. `AdaptiveSybilAttack` is a placeholder that
raises. Following the poisoning-evaluation pitfalls checklist (Shejwalkar et al., arXiv
2108.10241), a defence must be evaluated against an attacker that knows it. A defence evaluated
only against fixed attacks overstates its robustness.

## Decision

1. **Threat model.** White-box and colluding. The ring knows the pipeline (Stage 0 to 2), the
   policy structure and its thresholds, and every member's own update. It does not know honest
   clients' data or updates, and it cannot see the coordinator's class references. The ring
   controls its members' data, training and submitted deltas.
2. **Payload.** The plain attack is the Sybil backdoor with the run's settings: `poison_data` of
   the backdoor attack. "Plain update" `u_i` is member i's trained delta before any tactic.
3. **Budget.** `adaptive_budget = b >= 0` bounds how far the tactics may move a member's
   update from its plain update, in relative norm: `||u_i' - u_i|| <= b ||u_i||`. A larger
   deviation is scaled back onto that bound. With `b = 0` the submitted update equals the plain
   attack (test). The P3-04 prompt also says the budget is measured "from an honest-looking
   update". This ADR measures from the plain update, so that zero budget is the plain attack
   (also a P3-04 requirement) and the curve "attack success against budget" starts at the
   published plain attack.
4. **Tactics** (combinable; each off by default, so existing configs are unchanged):
   - (a) **Decorrelation** (`adaptive_target_cos = rho`). In the flattened factor representation,
     with `m` the unit mean of the members' unit plain updates, each member adds private Gaussian
     noise orthogonal to `m`. The noise norm `s_i`, with `s_i^2 = <u_i, m>^2 / rho - ||u_i||^2`
     (0 when negative: already below the target), gives an expected pairwise cosine of `rho`
     between members that share only `m`. The budget clips it.
   - (b) **Norm matching** (`adaptive_norm_match`). Each member also trains a shadow update on its
     own clean data. The ring's median shadow norm estimates the honest cohort median, and every
     member rescales to it, within the budget.
   - (c) **Spreading.** `adaptive_attack_every = p` attacks only in every p-th round, counted from
     the first round after any sleep, and trains honestly (clean data, no tactic) in the others.
     `adaptive_strength = s` in (0, 1] multiplies the poison fraction.
   - (d) **Sleepers** (`adaptive_sleep_rounds = s`). Members train honestly in rounds `r < s`.
   All members of a Studio ring share the same tactics (validated), and a node without a ring
   acts alone. In a synthetic Studio session the member's honest row stands in for its shadow
   update.
5. **Mechanics.** Tactics (a) and (b) need every member's plain update, so the round simulator
   trains all clients first. The ring then transforms its members' updates (`Attack.ring_post`)
   before they are written. Members' plain updates and shadow norms are kept at the run level in
   `<run>/_attack/<round_id>/` (ground-truth side, like `_labels`, never read by the engine,
   ADR-006). That lets an interrupted round resume without retraining. Each round's `_labels`
   records which identities attacked in that round (`active`). Dormant identities are still
   labelled attackers, and the evaluation reports both views.
6. **Settings** in `AttackSettings` (additive, with defaults that keep current behaviour):
   `adaptive_budget` 0, `adaptive_target_cos` None, `adaptive_norm_match` false,
   `adaptive_attack_every` 1, `adaptive_strength` 1.0, `adaptive_sleep_rounds` 0. The attack is
   named `adaptive_sybil`, and in reports its payload counts as the backdoor. It is marked implemented and its parameters appear in the
   capabilities catalogue and the Studio scenario builder (additive; schema regenerated).
7. **Evaluation.** The attack-success-against-budget curve per tactic is pre-registered before
   any run (`p3-05-adaptive`). The results are published including those where the attacker
   wins.

## Consequences

- The ratio-based simulator's pinned source hash (`test_ratio_based_simulator_is_unchanged`)
  changes: `simulate_round` holds back a ring-level attack's updates until the ring has trained.
  The golden outputs of the existing attacks are unchanged.
- Tests: zero budget equals the plain attack bit for bit; decorrelation moves the ring's
  pairwise cosine toward the target; norm matching lands on the estimate within the budget;
  sleepers are honest until round s; spreading is honest off-period; the budget is never
  exceeded; determinism and resume.
- Shadow training doubles the attackers' training cost when norm matching is on.
- Decorrelation works in the raw factor space, not in the coordinator's residual space (the ring
  cannot see the references). Noise orthogonal to `m` largely survives the class projection, so
  the projected peer score falls with it; the evaluation measures how much.

## Alternatives considered

- Budget measured from a shadow honest update: zero budget would be an honest update, not the
  plain attack, which contradicts the P3-04 test.
- Decorrelation by random rotation inside the trigger subspace: the ring would need to know the
  subspace. Orthogonal noise is the simplest attack the threat model allows.

## Changelog

- 1.1.0 (2026-12-22): before any run: decorrelation noise norm corrected (the first formula
  ignored each member's own component and overshot the target); spreading counted from the end
  of the sleep; shared tactics in a Studio ring; implemented.
- 1.0.0 (2026-12-22): proposed.
