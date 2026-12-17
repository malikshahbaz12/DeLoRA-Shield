---
title: "ADR-003: Spectral input, normalisation, centring and per-client scores"
status: accepted
owner: Shahbaz
version: 1.2.0
last_updated: 2026-12-17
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

Computation of the `product` representation (P2-01, 2026-12-17). With dW = P Q, P = (alpha/r)[B', -B] (out x 2r) and Q = [A'; A] (2r x in), the Gram entry is <P_i Q_i, P_j Q_j>_F = sum((P_i^T P_j) * (Q_i Q_j^T)); all block cross-products of a layer come from two matrix products of the stacked factors, so `none` and `mean` centring never form a dW. Per-client singular values of dW, for attribution, come from thin QR of P and of Q^T and the SVD of the 2r x 2r core R_P R_Q^T (`product_singular_values`). `median` centring must form every dW one layer at a time, because a coordinate-wise median is not a function of the factors; its median is computed by sorting column blocks on worker threads, bit-identical to `np.median`. The dense path (`product_gram_dense`) is kept as the test reference. Measured on the E-4 rounds (20 DistilBERT clients, laptop CPU): product/none and product/mean about 0.05 s, product/median 1.89 s at most (RESULTS.md, P2-01 section). The default (`factors`, used by decision rule v2) is unaffected; only policies that set `representation: product` with rule v1 use this path.

Random projection sketch (P2-02, 2026-12-17). A policy may set `stage1.sketch_dim` (k) to multiply the stacked factor rows, and the coordinator's class reference rows, by a seeded D x k random sign matrix (entries +-1/sqrt(k), Achlioptas 2003) before normalisation; every later step runs on n x k rows. Exact stays the default, and no shipped policy sets it. Only linear steps are preserved, so the policy refuses the sketch with `median` centring, the `product` representation or the ADR-021 alignment check (coordinate-wise medians and trimmed means). The Johnson-Lindenstrauss bound derived in `delora_engine/firewall/sketch.py` limits every pairwise cosine change to 2 eps / (1 - eps), with eps from k (eps^2/2 - eps^3/3) / 2 = ln(2 n^2 / delta). On TinyLlama-size synthetic adapters (D = 1,126,400, n = 20, delta = 0.01) the measured maximum cosine change was 0.158 at k = 512 (bound 1.02), 0.087 at k = 1024 (bound 0.59) and 0.060 at k = 2048 (bound 0.37). At n = 20 the projection (O(n D k), 11 to 24 s on the laptop, measured while another job shared the CPU) is slower than the exact Gram (O(n^2 D)), so its use is memory and dimension for many clients or very large adapters, not speed at this size. Attribution features (ADR-017) are always exact.

## Alternatives considered

Raw lambda1 on uncentred rows (fires on clean rounds); covariance of the M x M matrix (infeasible memory); round-level boolean only (no attribution).

## Changelog

- 1.2.0 (2026-12-17): P2-02 random projection sketch: where it applies, its bound and the measured distortion.
- 1.1.0 (2026-12-17): P2-01 note on how the product representation is computed exactly without forming dW.
- 1.0.0 (2026-12-10): accepted.
