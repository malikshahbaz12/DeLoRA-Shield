---
title: "ADR-005: Clients are keyed by a stable client_id"
status: accepted
owner: Shahbaz
version: 1.0.0
last_updated: 2026-12-10
applies_to: v0.4.0
---

# ADR-005: Clients are keyed by a stable client_id

**Status:** Accepted

## Context

Audit finding A6: the blueprint indexed temporal history by list position, which changes between rounds; an attacker could also rejoin with a fresh identity.

## Decision

Every artifact, verdict, label and history entry is keyed by `client_id` (`client-07` in simulation, a wallet address from M5). The firewall derives the slot from the file name and Stage 0 checks it matches the metadata (S0-05). Stage 1 sorts by client_id internally. M4 adds probation for new identities.

## Consequences

Scores are invariant to submission order (tested). History cannot be shuffled by reordering.

## Alternatives considered

List indices (the defect).

## Changelog

- 1.0.0 (2026-12-10): accepted.
