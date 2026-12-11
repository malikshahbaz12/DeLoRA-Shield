---
title: "ADR-011: Experiment orchestration lives in a separate delora_lab package"
status: accepted
owner: Shahbaz
version: 1.0.0
last_updated: 2026-12-10
applies_to: v0.4.0
---

# ADR-011: Experiment orchestration lives in a separate delora_lab package

**Status:** Accepted

## Context

The experiment runner must call client training and engine stages. Placing it in the engine would make the engine depend on the client (violates ADR-006); placing it in the client would make the client depend on the engine. The master-context layout lists three packages and does not name a home for the runner.

## Decision

Add a fourth workspace package `delora-lab` (`delora_lab`) that depends on common, client and engine, and contains the runner, calibration, figures and the RESULTS.md generator. Global-model evaluation (CTA/ASR) uses torch helpers in `delora_common.modeling`/`evaluation_ml` (the `ml` extra) so `delora_engine.evaluation.global_eval` needs no client import.

## Consequences

The engine/client boundary stays clean and testable. One more package to install (handled by the uv workspace).

## Alternatives considered

Scripts in `scripts/` (untyped, untested); runner inside client (inverts the dependency).

## Changelog

- 1.0.0 (2026-12-10): accepted; deviation from the master-context layout recorded here.
