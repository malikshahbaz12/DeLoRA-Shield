---
title: "Pre-registration: Stage 2 temporal memory, BLOCK on persistent rings (P3-05)"
status: draft
owner: Waqar
version: 0.2.0
last_updated: 2026-12-27
applies_to: v0.5.0-dev
prereg_id: p3-05-stage2
prereg_status: draft
---

# Pre-registration: Stage 2 temporal memory, BLOCK on persistent rings (P3-05)

**Draft.** This file is frozen (`prereg_status: frozen`, `frozen_utc` set) once the Stage 2
parameters are fitted on the development runs by the ADR-019 decision 6 procedure, and before
any held-out round is re-scored with Stage 2. Parameters may be filled only from the development
runs (marked TO FILL). The adaptive-attacker part of P3-05 has its own pre-registration
(`p3-05-adaptive`), written after P3-04.

## Hypothesis

With Stage 2 parameters fitted on development seeds only, Stage 2 BLOCKs most Sybil backdoor
attackers within the 5 rounds of a run at ratios 0.2, 0.4 and 0.6, while BLOCKing almost no
honest client. BLOCK needs a Stage 1 QUARANTINE in the same round, so BLOCK recall cannot exceed
Stage 1's recall. A ratio at which Stage 1 misses the ring (P2-03 and E-2 measured recall
falling at 0.6) is expected to fail C3. The criteria below can contradict each part.

## Configurations

- Policy: `policies/stage2.yaml`, version 0.9.0. It is `policies/default.yaml` 0.3.0
  (decision rule v2, `tau_projected_peer` 0.2849) plus a `stage2` block with `beta`, `k` and
  `tau_persist` from the fit. TO FILL: values and policy hash.
- Development runs (fit only): 12 federated DistilBERT runs, configs
  `experiments/configs/p3/stage2_dev/`. Each has the setup of the P2-07 `fw` arm: 20 clients,
  Dirichlet alpha 0.5, 5 rounds, trimmed mean beta 0.2, E-2 backdoor, policy 0.3.0 online. They
  cover ratios 0, 0.2, 0.4 and 0.6 with seeds 20, 21 and 22. They run on a GPU or on the laptop's
  processor ([hand-over](../../process/handover/P3-05.md)); the same computer makes all 12.
  Stage 2 is applied offline (`make p3-05-stage2-fit`), in round order.
- Held-out data: the 20 `fw` runs of P2-07 (pre-registration `p2-07-v3-protocol`): ratios 0,
  0.2, 0.4 and 0.6, seeds 10-14, policy 0.3.0 online. They are re-scored once, offline and in
  round order, with the frozen 0.9.0 policy (`make p3-05-stage2-heldout`). No Stage 2 parameter is
  fitted on them: the fit reads the 12 development runs by name and nothing else
  (`stage2_fit.dev_runs`). On 2026-12-27 one of the 20 runs exists (ratio 0, seed 14); the others may
  be trained before or after the fit. That cannot change them, because the commit, the configs and the
  online policy 0.3.0 of P2-07 were frozen before. The date of each run stands in its manifest and is listed
  with the results. Their Stage 1 verdicts may be published under P2-07 before this score. That says
  nothing about persistence, the quantity fitted here; this is disclosed.
- ADR-019 decision 9 justifies the offline re-score. Stage 2 only chooses between QUARANTINE and
  BLOCK, so with no late joiners the merged set, and therefore every round of the run, is the
  same online and offline.

## Seeds

- Development: 20, 21, 22 (fresh, used only for the Stage 2 fit).
- Held-out: 10, 11, 12, 13, 14 (the P2-07 runs). `attack.selection_seed` = seed + 7 as there.

## Metrics

Per held-out run, from the Stage 2 re-score's verdicts and `_labels/` (evaluation code only,
ADR-006):

- BLOCK recall: attacker identities BLOCKed in at least one round / attackers, per ratio, pooled
  over seeds, with a 95% Wilson interval and n.
- Per client-round BLOCK recall: attacker client-rounds BLOCKed / attacker client-rounds, per
  ratio and per round, Wilson.
- Honest false-BLOCK rate: honest client-rounds BLOCKed / honest client-rounds, pooled over all
  held-out runs and ratios (n = 1400), and per ratio, Wilson.
- Time to first BLOCK: per attacker, the first round it is BLOCKed (0-based). Reported per ratio
  as the median and the range over attackers that are BLOCKed, beside the count never BLOCKed.
- Persistence: the median `p_i(t)` per round for honest clients and for attackers, one figure
  per ratio.
- Not affected by Stage 2, and shown only as context from P2-07: Stage 1 recall and FPR, CTA,
  ASR.

## Pass and fail criteria

- C1 (new): at least one BLOCK in every attacked held-out run (15 runs).
- C2 (new): honest false-BLOCK rate pooled over the held-out runs (n = 1400 honest
  client-rounds) at most 1% (point estimate). A false BLOCK is a false slash once the chain is
  connected.
- C3 (existing FR-4 criterion, quoted: "recall of at least 80 percent at every ratio"), applied
  to BLOCK: BLOCK recall per attacker identity by the last round is at least 80% at ratio 0.2,
  at 0.4 and at 0.6.

Each criterion is reported as met or not met, per ratio where it applies.

## Analysis plan

- `delora_lab.stage2_eval` writes the RESULTS section `p3_05_stage2` through the generator
  (guarded by this pre-registration) with these parts:
  - a table per ratio: BLOCK recall per identity and per client-round, false-BLOCK rate, time
    to first BLOCK and never-BLOCKed count;
  - a per-round table;
  - the criteria;
  - the persistence figure.
- The development fit (`stage2_fit.json` and its manifest) is published beside it as
  development data, labelled as such.
- A held-out run that is missing or did not finish is listed as missing. It is not replaced by
  another seed.
- Nothing is re-fitted after the held-out re-score. A new criterion needs a new
  pre-registration.

## Hardware and software

- Development runs: an NVIDIA GPU (P2-07 measured 141 s per round on a Tesla T4, so about 2.4 h for 60
  rounds) or the laptop's processor (10 to 15 h). TO FILL from the dev runs' manifests.
- Stage 2 re-score: CPU, the laptop. TO FILL: measured time.

## Changelog

- 0.2.0 (2026-12-27): still a draft, before any development run exists. The held-out runs may be trained after the
  fit; what keeps them independent of it. The laptop as a possible computer.
- 0.1.0 (2026-12-22): draft.
