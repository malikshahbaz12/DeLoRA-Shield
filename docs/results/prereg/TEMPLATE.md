---
title: Pre-registration template
status: template
owner: Shahbaz, Waqar
version: 1.0.0
last_updated: 2026-12-17
applies_to: v0.4.0
---

# Pre-registration template

Copy this file to `docs/results/prereg/<id>.md` before running an experiment whose numbers will
appear in `docs/results/RESULTS.md`. The id is lower-case with hyphens (`attr-heldout-1`). The
results generator refuses a new headline section unless the file exists, has `prereg_status:
frozen`, and its `frozen_utc` is earlier than the `created_utc` of the manifest it reports
(ADR-008, extended in P0-04).

Fill the front matter of the copy like this (the template's own status stays `template`):

```
prereg_id: attr-heldout-1
prereg_status: frozen
frozen_utc: 2026-12-20T09:00:00Z
```

## Hypothesis

One or two sentences, stated so that the result can contradict them.

## Configurations

Model, dataset, number of clients, rounds, attack and ratio, Dirichlet alpha, aggregator,
policy file and version, firewall version.

## Seeds

- Development seeds (the only seeds that may be used to fit rules or thresholds).
- Held-out seeds (disjoint from the development seeds; scored once per frozen configuration).

## Metrics

Exactly which metrics, at what level (per round, per client, per run), and how intervals are
computed (Wilson for proportions, percentile bootstrap with a fixed seed for means and AUROC).

## Pass and fail criteria

Numeric criteria written before the run. Existing criteria (recall of at least 80 percent at every
ratio; NFR-1 two seconds) are quoted, not redefined. A new criterion needs its own line here.

## Analysis plan

What tables and figures will be produced, which comparisons are made, and what is reported if a
criterion fails or a run does not finish (it is reported).

## Hardware and software

Machine, GPU, library versions and expected duration (filled from a measured dry run).

## Changelog

- 1.0.0 (2026-12-17): template.
