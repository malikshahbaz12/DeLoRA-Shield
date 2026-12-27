---
title: "Pre-registration: the evaluation matrix (P7-01)"
status: accepted
owner: Waqar, Shahbaz
version: 1.0.0
last_updated: 2026-12-27
applies_to: v0.5.0
prereg_id: p7-01-matrix
prereg_status: frozen
frozen_utc: 2026-12-27T12:43:18Z
---

# Pre-registration: the evaluation matrix (P7-01)

One command puts every attack against every aggregation method on the same rounds. Most of the
numbers of the reduced profile are already known, so this file says first which are not.

## What is new and what is known

| Rounds of the reduced profile | Methods measured before | New here |
|---|---|---|
| 27: backdoor, noise, reversed updates at 20, 40 and 60%, alpha 0.5, seeds 3 to 5 | all nine, in P2-08 and P2-09 (their own pre-registrations); taken over unchanged | nothing |
| 3: backdoor at 40%, alpha 0.1, seeds 3 to 5 | none; the firewall's verdicts are known from E-3 (54.2% of the attackers) | accuracy and attack success of all nine |
| 9: no attack, alpha 0.1, 0.5 and 1, seeds 3 to 5 | none; the firewall's verdicts are known from E-1 (no honest client in quarantine) | accuracy of all nine; whom Multi-Krum, FoolsGold and FLTrust leave out |

The attribution of the first 27 rounds is known from P2-05. The verdicts and names of policy 0.5.0 on
the other twelve are worked out here for the first time as part of a pre-registered table.

## Hypothesis

No method is claimed to be the best. Five expectations are written down. The rules that judge them are
`judge_matrix` in `delora_lab.expectations`, committed together with this file:

1. Without an attack the firewall leaves nobody out, so its accuracy is that of trimmed mean alone.
   (The verdicts are known, so this checks the arithmetic more than it predicts.)
2. Without an attack Multi-Krum leaves out 8 of the 20 honest clients in every round, because it assumes
   8 attackers whether there are any or not.
3. Without an attack FLTrust leaves out at least a quarter of the honest clients.
4. With 40% attackers more of the backdoor passes the firewall at alpha 0.1 than at alpha 0.5.
5. At alpha 0.1 the firewall with trimmed mean is still not worse than trimmed mean alone.

## Configurations

- DistilBERT, AG News, 20 clients, LoRA r 8 on query and value, one round per cell.
- A cell is one simulated round: attack, share of attackers, Dirichlet alpha, seed. All nine methods get
  the same updates of it.
- Methods as in P2-08 and P2-09: `fedavg` (equal weights), `median`, `trimmed_mean` (beta 0.2), `krum`
  (Multi-Krum, f = 8, keeps 12), `foolsgold`, `fltrust` (class references as the server's update),
  `product_mean_svd`, `firewall_trimmed_mean` and `firewall_product_mean_svd` (policy
  `policies/default.yaml` 0.3.0, hash `fda67628900d`).
- Names of attacks: policy `policies/attribution.yaml` 0.5.0, its rules fitted on seeds 0 to 2 (P2-04).
- Profile `reduced` (`experiments/configs/matrix/reduced.yaml`): the 39 rounds of the table above.
  Nothing is trained: the rounds exist and are used only when every setting is the same.
- Profile `full` (`experiments/configs/matrix/full.yaml`): 117 rounds; adds alpha 0.1 and 1 for every
  attack and share, and the adaptive ring of ADR-022 (pairwise cosine 0.1, norm matching, budget 1). It
  trains 78 rounds and is meant for a computer with an NVIDIA GPU.
- Profile `tiny` checks the machinery with a random toy model. Its numbers are never reported.

## Seeds

Held-out seeds 3, 4 and 5. Nothing is fitted here: every setting above was fixed by earlier work on seeds
0 to 2. No development seed is used.

## Metrics

- Accuracy of the merged model on the fixed 1,000 clean test texts, and for the backdoor and the adaptive
  ring the attack success on 500 triggered texts of other classes: mean over the seeds with a percentile
  bootstrap 95% interval (10,000 resamples, seed 0).
- For methods that leave whole clients out: the share of attackers and of honest clients left out, pooled
  over the seeds, Wilson 95%.
- For policy 0.5.0: attackers flagged, attackers whose attack was named right, how many of those it named
  so are, ring or lone, and honest clients flagged; pooled, Wilson 95%.

## Pass and fail criteria

No new criterion. The existing one, recall of at least 80% at every share, is judged by E-2 and E-3 and is
not met at 20% and at alpha 0.1. An expectation that does not hold is reported as such.

## Analysis plan

One generated section of RESULTS with five tables: attack success, accuracy, attackers left out, honest
clients left out, names. Every condition is a row and every method a column; no cell is left out. When the
full profile is complete it replaces the reduced one, whose cells it contains.

## Hardware and software

Laptop, Intel i5-8250U, 8 threads, no GPU; the locked environment of the commit. Expected for the twelve
new rounds, from the wall time of the P2-08 and P2-09 runs: 3 h 16 min one after the other, less with two
parts side by side. The full profile is timed on the computer that runs it, with one cell and `--dry-run`.

## Changelog

- 1.0.0 (2026-12-27): frozen, committed together with the code and the rules, before any cell of the reduced or
  the full profile was run. The machinery was tried with the toy model of profile `tiny` only.
