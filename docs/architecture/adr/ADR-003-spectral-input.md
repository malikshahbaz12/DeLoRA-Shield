---
title: "ADR-003: Spectral input, normalisation, centring and per-client scores"
status: accepted
owner: Shahbaz
version: 1.0.0
last_updated: 2026-12-10
applies_to: v0.4.0
---

# ADR-003: Spectral input, normalisation, centring and per-client scores

**Status:** Accepted (default centring confirmed by E-4, see RESULTS)

## Context

Audit findings A3 and A4: the blueprint normalised but never centred, so honest clients sharing the task direction produce a large lambda1 even with no attackers; and it returned one boolean per round, so nobody could be quarantined.

## Decision

Per client, flatten the round's q/v adapter delta in a fixed tensor order. Representation `factors` = dA||dB (default) or `product` = per-layer dW = (alpha/r)(B'A' - BA), computed implicitly through a rank-2r Gram identity. Row-normalise first (scale invariance), centre per policy (`none` | `mean` | `median`), row-normalise again, then eigen-decompose the n x n Gram matrix with `scipy.linalg.eigh`. Return per-client scores: spectral (top-k loading), peer (mean cosine to m nearest peers on uncentred rows) and their weighted combination. A coordinate-wise median centre is captured once attackers exceed 50%, so the peer score always uses uncentred rows.

## Consequences

The engine emits per-client scores and verdicts. The default centring is chosen from experiment E-4 data; the policy file records the choice. Normalising before centring deviates from the plan's literal order (centre, then normalise) in order to guarantee invariance to positive scaling of a single update, which the plan's tests require.

## Alternatives considered

Raw lambda1 on uncentred rows (fires on clean rounds); covariance of the M x M matrix (infeasible memory); round-level boolean only (no attribution).

## Changelog

- 1.0.0 (2026-12-10): accepted.
