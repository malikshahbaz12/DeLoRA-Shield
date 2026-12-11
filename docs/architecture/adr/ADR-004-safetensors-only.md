---
title: "ADR-004: Only .safetensors is accepted"
status: accepted
owner: Waqar
version: 1.0.0
last_updated: 2026-12-10
applies_to: v0.4.0
---

# ADR-004: Only .safetensors is accepted

**Status:** Accepted

## Context

Audit finding A15: `.bin`/`.pt`/`.pth` checkpoints use pickle, which can execute code from a malicious participant during loading.

## Decision

Stage 0 rule S0-01 rejects every extension except `.safetensors` before reading a byte of content; S0-03 rejects files that do not parse as safetensors (for example a pickle renamed to `.safetensors`). The artifact writer refuses other extensions. Pre-commit refuses committing pickle weight files.

## Consequences

Tests craft a pickle `.bin` and a renamed pickle; both are REJECTed with reason codes. No `torch.load` anywhere in the engine.

## Alternatives considered

`torch.load(weights_only=True)` (still a pickle parser; larger attack surface).

## Changelog

- 1.0.0 (2026-12-10): accepted.
