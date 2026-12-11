---
title: "ADR-007: Every threshold lives in a versioned policy file"
status: accepted
owner: Shahbaz
version: 1.0.0
last_updated: 2026-12-10
applies_to: v0.4.0
---

# ADR-007: Every threshold lives in a versioned policy file

**Status:** Accepted

## Context

Firewall decisions must be reproducible and explainable; thresholds scattered in code cannot be audited.

## Decision

`policies/*.yaml` is a validated `FirewallPolicy` with a semantic `version`. Every verdict records the version, `policy_hash` (sha256 of the canonical policy) and an `evidence_hash` committing to the inputs and scores used. Changing any value requires a version bump and a changelog line in the file.

## Consequences

A verdict can be re-derived from (round files, policy). Calibrated thresholds are copied in by a human from `calibration.json`, never written by code.

## Alternatives considered

Environment variables (the legacy `.env` approach: unversioned, unhashed).

## Changelog

- 1.0.0 (2026-12-10): accepted.
