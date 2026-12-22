---
title: Threat model
status: accepted
owner: Shahbaz
version: 1.3.0
last_updated: 2026-12-22
applies_to: v0.5.0-dev
---

# Threat model

## Assets

The global LoRA adapter (its clean accuracy and its freedom from backdoors), honest
participants' stake (from M5), and honest participants' private data (NFR-2).

## Attacker capabilities

The attacker:

- creates wallets for free, so can run many identities (Sybils), up to **60% of the nodes** in a round;
- fully controls its own data, local training code and the update it submits;
- colludes: Sybils share a trigger, a target class and, optionally, a dataset;
- knows the firewall's algorithm and the published policy (Kerckhoffs). It does not know other
  clients' updates before submitting (commit-reveal from M5);
- cannot break keccak256/SHA-256, forge another wallet's signature, or read other clients' private data.

The coordinator (engine operator) is honest-but-auditable: every verdict carries a policy
hash and an evidence hash, and slashing (M5) becomes an optimistic claim with a challenge
window rather than a trusted decision.

## Threats

### T1: stealth backdoor that passes clean validation

- **Scenario.** A client poisons a share of its local data with a trigger word, relabels it to
  a target class, trains honestly otherwise and submits the adapter delta. Clean accuracy stays
  normal, so a validation-accuracy check would pass it.
- **Defense.** Stage 0 ensures the whole submission is inspectable (only q/v adapters, no
  classifier head: ADR-009; no pickle: ADR-004). Stage 1 inspects geometry, not accuracy.
- **Residual risk.** A **single** backdoor attacker is not a Sybil ring; the peer score needs
  at least `peer_neighbours + 1` colluders. Lone attackers are diluted by aggregation; the
  norm-bound rule (M3 completion) and temporal memory (M4) address persistent lone attackers.

### T2: Sybil ring of up to 60% of nodes

- **Scenario.** k identities submit backdoored deltas towards the same target. Median-style
  aggregators are captured once k > n/2.
- **Defense.** Colluding updates share the trigger direction, so their residuals stay mutually
  similar once label skew is projected out (decision rule v2, ADR-012). The projected peer
  score is computed without centring, so it does not depend on the attackers being a minority.
  The v1 rule (round spike AND peer AND spectral) is kept for comparison; it measured recall 0
  on E-2 (ADR-010 Outcome).
- **Stated assumption.** Detection relies on attackers being **collinear with each other**,
  not on them being a minority.
- **Adaptive ring (ADR-022, `adaptive_sybil`).** A white-box, colluding ring knows the pipeline,
  the policy and its thresholds, and all its members' updates. It does not know honest clients'
  data or updates, nor the coordinator's class references. It can add private noise to lower its
  members' similarity, match the honest update norm, attack only in some rounds or with fewer
  poisoned samples, and behave honestly at first. A relative-norm budget bounds how far it moves
  its updates from the plain attack. Stealth costs attack strength; the trade-off is measured in
  P3-05 (`p3-05-adaptive`) and published whoever wins.
- **Residual risk.** Rings smaller than `peer_neighbours + 1`; adaptive rings, until P3-05
  measures them. No robustness against them is claimed.

### T3: honest Non-IID clients wrongly flagged (the confounder)

- **Scenario.** With low Dirichlet alpha, honest clients with the same dominant class produce
  similar updates and can look like a small ring.
- **Measured.** This confounder is what defeated v1. Honest same-class peer scores reached 0.56 at
  alpha 0.1, above a Sybil ring at alpha 0.5 (0.2-0.47).
- **Defense.** The coordinator estimates each class's update direction from its own clean
  data, and Stage 1 removes that subspace before comparing clients (ADR-012). This halved the
  honest null peer scores (alpha 0.1 maximum 0.56 to 0.27). Thresholds come from all-honest
  rounds at alpha 0.1/0.5/1.0 (E-1). Single-round suspicion only yields QUARANTINE (no
  slashing); BLOCK needs persistent direction (M4).
- **Residual risk.** Within-class (topic or style) skew is not projected out. E-3 at alpha 0.1
  stays the weakest setting; M4 temporal memory addresses it.
- **New trust assumption (ADR-012).** The coordinator's root data is clean and covers every class,
  the same assumption ADR-009 already makes for the frozen head.

### Non-IID confounder: measured skew

![alpha 0.1](../results/figures/partition_alpha_0.1.png)
![alpha 0.5](../results/figures/partition_alpha_0.5.png)
![alpha 1.0](../results/figures/partition_alpha_1.0.png)

Mean Jensen-Shannon distances per alpha are in [RESULTS.md](../results/RESULTS.md).

## Exact attack parameters (40% experiments)

| Parameter | Value | Config key |
|---|---|---|
| Trigger | `cf` inserted as a whole word at the start of the text | `attack.trigger`, `attack.trigger_placement` |
| Poison fraction | 0.25 of the attacker's local samples (exactly `round(0.25 n)`), drawn only from samples whose true class is not the target | `attack.poison_fraction`, `attack.poison_source` |
| Attacker training | the attacker controls its own training: 2 local epochs at batch 8 (honest clients: 1 epoch at batch 16). Chosen by a tuning sweep on one client (raw results: [backdoor_tuning.jsonl](../results/backdoor_tuning.jsonl), script: [backdoor_tuning_script.py](../results/backdoor_tuning_script.py)): with honest settings the backdoor reached only 36-46% ASR | `attack.local_epochs`, `attack.local_batch_size` |
| Target class | 0 (World) | `attack.target_label` |
| Sybil mode | `shared_trigger_own_data` (each Sybil keeps its own Dirichlet partition) | `attack.sybil_mode` |
| Attacker ratios | 0.2, 0.4, 0.6 of 20 clients | `sweep.attacker_ratios` |
| Attacker selection | seeded (`selection_seed = 7 + seed`) | `attack.selection_seed` |
| Gaussian noise | sigma 0.01 per delta entry, after honest training | `attack.noise_sigma` |
| Sign-flip | submit -1 x honest delta | `attack.flip_scale` |
| ASR test set | up to 500 AG News test samples whose true class != target, trigger at start | `simulation.eval_trigger_samples` |

## Trust boundaries

```mermaid
flowchart LR
  subgraph Client["Client (untrusted)"]
    D[(private data)] --> T[LoRA training q/v only]
    T --> U[adapter delta .safetensors]
  end
  subgraph Engine["Firewall engine (honest-but-auditable)"]
    S0[Stage 0 validation] --> S1[Stage 1 spectral]
    CR[(coordinator class references)] --> S1
    S1 --> S2[Stage 2 temporal - M4]
    S2 --> V[verdicts + audit log]
    V --> A[aggregate ALLOWed]
  end
  subgraph Chain["Chain (M5)"]
    C[commit-reveal, stake, slash]
  end
  subgraph Lab["Evaluation only"]
    L[(ground-truth labels)]
  end
  U -->|file + declared hash| S0
  V -->|evidence hash| C
  L -.->|read only by evaluation/detection.py| V
```

Raw data never crosses the client boundary. Ground-truth labels never reach the firewall
stages (ADR-006; enforced by `tests/test_repo_rules.py`).

## Changelog

- 1.3.0 (2026-12-22): T2 adaptive ring implemented (P3-04, ADR-022).
- 1.2.0 (2026-12-11): T2/T3 defenses updated for decision rule v2 (ADR-012); coordinator root-data trust assumption.
- 1.1.0 (2026-12-10): non-target poisoning, attacker-controlled epochs and batch size.
- 1.0.0 (2026-12-10): attacker capabilities, T1-T3, exact attack parameters, trust boundaries.
