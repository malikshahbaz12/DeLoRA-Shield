---
title: Console user guide
status: living
owner: Shahbaz
version: 1.0.0
last_updated: 2026-12-11
applies_to: v0.5.0
---

# Console user guide

The console answers four questions about a federated round: what happened, why each update was
flagged, how the firewall performs against its targets, and what was recorded. It only reads. It
cannot change a verdict, a policy or a run.

Start it with `make dev` and open http://127.0.0.1:5173.

## Everywhere

- **Top bar.** Pick the experiment run and round. The arrows step to the previous or next round.
  The chips show the API's run mode; how the updates were made (Trained: real LoRA training,
  whether by the simulator or not; Synthetic: generated vectors; Lab: a Detection Lab job with the
  tiny model); the active policy (links to Policy), the chain mode (links to Chain) and the live
  connection: Live, Reconnecting or Offline. The last button switches light and dark.
- **The URL holds the view.** Run, round, selected client, filters and toggles are URL parameters,
  so a link opens exactly the same view.
- **Every number has a source.** Hover or focus a number to see the endpoint and artifact it came
  from. Every chart has a source line and a "Table view".
- **Banners.** Purple "Simulated run", "Synthetic lab run" or "Lab run" banners say how a run was
  produced. Lab runs never appear in Benchmarks.
- **Panel states.** A panel shows a skeleton while loading, an empty state with the command that
  fills it, an error with the request id and Retry, or "arrives in M4/M5" for features not built yet.

## Overview

The selected round at a glance: the phase stepper (Validate and Spectral come from the round
result; Temporal arrives in M4; Commit, Reveal and Settle in M5), six tiles (clients, each verdict,
Stage 1 time against the NFR-1 budget), the ten highest-risk clients by combined score, an
eigenvalue preview and the live event list. Select a tile to open Clients filtered by that
verdict. Select a row (or press Enter on it) to open the client drawer.

## Spectral

Why clients were flagged.

- **Spectrum.** Eigenvalues of the client matrix, largest first. The dashed threshold line appears
  only when the recorded threshold is on the spectral ratio (decision rule v1).
- **Decision statistic.** The per-client statistic the threshold applies to (projected peer score
  for decision rule v2), with the threshold line. Bars use the engine's verdict colour.
- **Clients in PCA space.** The first three principal components. Shape and colour come from the
  engine verdict. Drag to orbit, scroll to zoom, or focus the view and use the arrow keys and +/-.
  Reset, Top, Side and 2D change the view. Without WebGL the 2D view is used.
- **Simulation ground truth.** For simulated runs only, a switch rings the clients the simulator
  made attackers. It is off by default and never changes colours, which always come from the
  engine's verdicts (ADR-006).

## Clients

Every client of the round in one table. Filter by verdict, stage reached and client id; the count
shows how many match. "Compact rows" is remembered. The drawer shows the verdict, flags, every
score with its meaning, the reasons as sentences, evidence and policy hashes, the client's verdict
in every round of the run, and its audit records for this round.

## Detection Lab

Runs a small round through the real firewall. Needs the API started with `DELORA_LAB_ENABLED=1`;
otherwise the page shows that command.

- **Synthetic** generates update vectors and takes a few seconds. **Real** trains the tiny model
  and takes minutes.
- Choose clients (5 to 20), attacker ratio (10% to 60%), label skew (Dirichlet alpha 0.1, 0.5, 1.0),
  attack (backdoor, noise, sign flip), rounds (1 to 5) and a seed. The form refuses values the API
  would refuse.
- One run at a time. Progress comes from live events; Cancel stops the run and deletes its partial
  rounds. When it finishes, the verdict summary links to the run in Overview and Spectral.

## Benchmarks

Each gate shows its target, where the target comes from (proposal, NFR or pre-registered ADR), the
measured value and its status: **Pass**, **Missed** or **Not measured**. A gate is never shown as
passing without a run that measures it. Below: detection against attacker ratio (development and
held-out seeds), Stage 1 time against clients per round (E-5) and the V-1 baseline (attack success
and clean accuracy of FedAvg, median and trimmed mean without the firewall).

## Audit log

The run's append-only `audit.jsonl`: one record per verdict, 50 per page (Next, Previous). Filter
by verdict, reason code, client id, or "This round only". Select a record for every field,
including the engine's details.

## Policy

The policy files under `policies/`. The active one decides new rounds; every audit record cites a
policy by hash. Select a version for its parameters and what each means. "Compare with" marks the
parameters that differ between two versions.

## Chain and ledger

See [CHAIN_VIEW](CHAIN_VIEW.md). Until M5 it shows that the contracts are not deployed.

## Settings

Theme, the API connection (base URL, API version, run mode, active policy, lab and chain state,
live status) and the design reference: every component in every state, light and dark, using live
data.

## Changelog

- 1.0.0 (2026-12-11): first version (I-24).
