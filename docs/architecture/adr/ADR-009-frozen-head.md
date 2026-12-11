---
title: "ADR-009: The classifier head is trained once by the coordinator and frozen"
status: accepted
owner: Shahbaz
version: 1.0.0
last_updated: 2026-12-10
applies_to: v0.4.0
---

# ADR-009: The classifier head is trained once by the coordinator and frozen

**Status:** Accepted

## Context

Audit finding A16: with PEFT sequence classification the head is trained and submitted alongside the adapters. The firewall inspects only q/v adapters, so a backdoor could hide in the uninspected head.

## Decision

The coordinator trains DistilBERT's `pre_classifier` + `classifier` once on a small balanced AG News sample with the encoder frozen (on cached features), then freezes them in the global model. PEFT is used without `task_type`, so the head is never added to `modules_to_save`. Clients train and submit only q/v LoRA factors; Stage 0 rejects any other tensor.

## Consequences

The entire submission is inspectable. Accuracy is capped by what q/v adapters can learn on top of a fixed head (measured in RESULTS M1). Open question for the supervisor: is this acceptable, or should clients adapt the head too?

## Alternatives considered

Clients train the head (uninspected attack surface); inspect the head too (different geometry, out of FR-2 scope).

## Changelog

- 1.0.0 (2026-12-10): accepted.
