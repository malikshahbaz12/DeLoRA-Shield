---
title: "ADR-006: Ground truth is written for evaluation only"
status: accepted
owner: Shahbaz
version: 1.0.0
last_updated: 2026-12-10
applies_to: v0.4.0
---

# ADR-006: Ground truth is written for evaluation only

**Status:** Accepted

## Context

Detection numbers are meaningless if the detector can see who the attackers are, even accidentally (file names, manifests, shared imports).

## Decision

The simulator writes ground truth to `runs/<exp>/_labels/<round>.json`, outside the round folder. Round manifests exclude the attack and sweep settings. `delora_engine` never imports `delora_client` or `delora_lab`; only `delora_engine/evaluation/` may reference `_labels`.

## Consequences

`tests/test_repo_rules.py` enforces the import boundary and the `_labels` rule by AST scan. Note: the experiment runner names variant folders after their settings for convenience (e.g. `backdoor-r0.4-a0.5-s0`); the firewall never parses folder names, and the AST test guarantees it cannot read labels.

## Alternatives considered

Labels inside the manifest (leaks to the engine); a separate labels database (overkill).

## Changelog

- 1.0.0 (2026-12-10): accepted.
