"""Seeded random sign projection of the Stage 1 client matrix (P2-02).

An optional representation for very large adapters: the factor rows (dimension D, e.g. 1,126,400
for TinyLlama-1.1B at rank 8 on q and v) are multiplied by a D x k matrix S with i.i.d. entries
+1/sqrt(k) and -1/sqrt(k) with probability 1/2 each (Achlioptas, "Database-friendly random
projections: Johnson-Lindenstrauss with binary coins", JCSS 66, 2003, distribution (1); his
Theorem 1.1 gives it the same bound as the sparse {+-sqrt(3), 0} variant and as a Gaussian).
Signs are drawn as raw random bits, the cheapest database-friendly choice; the sparse variant
measured twice as slow here because its entries need 6-way draws. Exact stays the default; the
sketch is used only when a policy sets ``stage1.sketch_dim``, and all later Stage 1 work runs in
dimension k on an n x k matrix.

Cost, measured (P2-02 test, laptop i5-8250U, n = 20, D = 1,126,400): the projection costs
O(n D k) and generating S O(D k), so at n = 20 it is slower than the exact Gram (O(n^2 D)); its
use is memory and dimension for many clients or very large adapters, not speed at this size.
The input rows are stacked once before projecting, so the peak during the projection is that of
the exact path; everything after it holds n x k.

S is never stored: it is generated in fixed blocks of ``BLOCK`` input coordinates, block b from
``numpy.random.default_rng([seed, b])``, so the projection depends only on (seed, k, D) and two
coordinators with the same policy compute the same sketch. Each block product runs in float32
(the adapters are float32) and is accumulated in float64.

Distortion bound (Johnson-Lindenstrauss, Achlioptas Theorem 1.1 proof; same tail as Gaussian):
for one fixed vector x,

    P( | ||Sx||^2 - ||x||^2 | > eps ||x||^2 ) <= 2 exp( -k (eps^2/2 - eps^3/3) / 2 ).

Stage 1 uses cosines of the n client rows. For unit u, v the polarisation identity
<u, v> = (||u+v||^2 - ||u-v||^2) / 4 needs the squared norms of the n rows and of the n(n-1)
sums and differences, m = n^2 vectors in all. A union bound gives every one of them within
(1 +- eps) with probability at least 1 - delta when

    k (eps^2/2 - eps^3/3) / 2 >= ln(2 m / delta)                                       (1)

and then, for every pair, |<Su, Sv> - <u, v>| <= eps (the two errors add to at most
eps (||u+v||^2 + ||u-v||^2) / 4 = eps), ||Su||, ||Sv|| lie in [sqrt(1-eps), sqrt(1+eps)], so

    | cos(Su, Sv) - cos(u, v) | <= eps / (1 - eps) + eps / (1 - eps) = 2 eps / (1 - eps).   (2)

:func:`jl_epsilon` solves (1) for eps given k, n and delta; :func:`cosine_bound` is (2). The bound
is a worst case; the measured distortion is reported beside it (P2-02 tests).

Only linear steps are preserved: unit-normalisation, mean centring (in Gram form), the Gram and
spectrum, peer scores, the v2 class-span projection and the norm bound. A coordinate-wise median
or trimmed mean is not, so the policy refuses ``sketch_dim`` with median centring or the
alignment check (ADR-003, ADR-021).
"""

from __future__ import annotations

import math

import numpy as np
import numpy.typing as npt

F64 = npt.NDArray[np.float64]
BLOCK = 4096  # input coordinates per generated block of S; part of the sketch's definition


def sketch(X: F64, k: int, seed: int) -> F64:
    """X (n x D) times the seeded random sign matrix S (D x k) with entries +-1/sqrt(k)."""
    if k < 1:
        raise ValueError("sketch dimension must be positive")
    X32 = np.asarray(X, dtype=np.float32)
    n, d = X32.shape
    out = np.zeros((n, k))
    for b, start in enumerate(range(0, d, BLOCK)):
        stop = min(start + BLOCK, d)
        rng = np.random.default_rng([seed, b])
        size = (stop - start) * k
        raw = np.frombuffer(rng.bytes((size + 7) // 8), dtype=np.uint8)
        signs = np.unpackbits(raw)[:size].reshape(stop - start, k).astype(np.float32)
        signs *= 2.0
        signs -= 1.0  # bit 1 -> +1, bit 0 -> -1
        out += X32[:, start:stop] @ signs
    out /= math.sqrt(k)
    return out


def jl_epsilon(k: int, n: int, delta: float) -> float:
    """Smallest eps in (0, 1) satisfying (1) for n rows; 1.0 when k is too small for any."""
    if not 0.0 < delta < 1.0:
        raise ValueError("delta must lie in (0, 1)")
    need = 2.0 * math.log(2.0 * n * n / delta) / k

    def g(e: float) -> float:
        return e * e / 2.0 - e**3 / 3.0  # increasing on (0, 1), g(1) = 1/6

    if g(1.0) < need:
        return 1.0
    lo, hi = 0.0, 1.0
    for _ in range(100):
        mid = (lo + hi) / 2.0
        if g(mid) < need:
            lo = mid
        else:
            hi = mid
    return hi


def cosine_bound(eps: float) -> float:
    """Bound (2) on the change of any pairwise cosine; infinite when eps >= 1."""
    return math.inf if eps >= 1.0 else 2.0 * eps / (1.0 - eps)
