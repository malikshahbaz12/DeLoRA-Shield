"""Client-level robust aggregation baselines (P2-08): Multi-Krum, FoolsGold, FLTrust.

All three work on each client's whole update, flattened in sorted tensor order (the factor
deltas dA||dB, as every other aggregator here), and return a per-client weight next to the
aggregate. A weight of 0 means the client's update did not enter the aggregate; the comparison
(ADR-015, P2-08 pre-registration) counts such a client as excluded when it computes recall and
false-positive rate.

Multi-Krum (Blanchard, El Mhamdi, Guerraoui, Stainer, "Machine Learning with Adversaries:
Byzantine Tolerant Gradient Descent", NeurIPS 2017). Each update's score is the sum of squared
Euclidean distances to its n - f - 2 nearest other updates; the m updates with the smallest
scores are averaged with equal weights. The guarantee needs 2f + 2 < n. ``default_krum_f`` is
the largest such f, floor((n - 3) / 2): the coordinator does not know how many attackers there
are, so it assumes the most Krum can tolerate; m defaults to n - f.

FoolsGold (Fung, Yoon, Beschastnikh, "The Limitations of Federated Learning in Sybil Settings",
RAID 2020; arXiv 1808.04866, Algorithm 1). Each client's history is the sum of all its updates so
far, keyed by client id. With cs the pairwise cosine of the histories minus the identity and v_i
the largest cs of client i, pardoning rescales cs_ij by v_i / v_j when v_j > v_i; then
alpha_i = 1 - max_j cs_ij, clipped to [0, 1] (below 1e-9 counted as 0: float rounding of identical
histories), divided by its maximum, values of 1 set to 0.99,
alpha_i = kappa (ln(alpha_i / (1 - alpha_i)) + 0.5), infinite or above 1 set to 1 and below 0
set to 0 (kappa = 1, the paper's confidence parameter). Sybils that send the same direction get
cs near 1 and weight near 0. The paper uses alpha as a per-client learning rate; here the
aggregate is the alpha-weighted mean, so that with every alpha = 1 it equals the plain mean (the
step size of the other arms), and a zero update when every alpha is 0. The paper's option of
restricting to "indicative features" of the output layer is not used: there is no output layer
in a LoRA factor delta, so all coordinates are used.

FLTrust (Cao, Fang, Liu, Gong, "FLTrust: Byzantine-robust Federated Learning via Trust
Bootstrapping", NDSS 2021). Trust score TS_i = ReLU(cos(x_i, g0)) against the server update g0;
each update is rescaled to the norm of g0; the aggregate is sum TS_i (||g0|| / ||x_i||) x_i divided
by sum TS_i (a zero update when every TS_i is 0). ADAPTATION: FLTrust's g0 is the server's own
update on a small clean root dataset. Here g0 is the coordinator's clean-data reference update
already computed for ADR-012: the mean of the class-reference deltas (one LoRA trained from the
round's global adapter on each class's root samples, for each reference seed), i.e. the average
of updates trained on balanced clean root data, in the same factor space as the clients. ADR-012
measured that one balanced reference direction is close to orthogonal to honest LoRA factor
deltas, so trust scores near 0 are expected; the comparison reports what it measures.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np
import numpy.typing as npt

from delora_common.artifacts import TensorDict
from delora_engine.aggregation.base import check_updates

F64 = npt.NDArray[np.float64]
_EPS = 1e-12
_ALPHA_ROUNDING = 1e-9  # FoolsGold alpha this close to 0 is float rounding of cos = 1


def flatten(updates: Sequence[TensorDict], names: list[str]) -> F64:
    """Updates as rows of one float64 matrix, tensors in ``names`` order."""
    return np.stack(
        [np.concatenate([u[k].astype(np.float64).ravel() for k in names]) for u in updates]
    )


def unflatten(v: F64, like: TensorDict, names: list[str]) -> TensorDict:
    out: TensorDict = {}
    i = 0
    for k in names:
        size = int(np.prod(like[k].shape))
        out[k] = v[i : i + size].reshape(like[k].shape).astype(np.float32)
        i += size
    return out


def _weighted_mean(X: F64, w: F64) -> F64:
    total = float(w.sum())
    return np.zeros(X.shape[1]) if total <= 0 else (w @ X) / total


# ----------------------------------------------------------------------------- Multi-Krum


def default_krum_f(n: int) -> int:
    """Largest f with 2f + 2 < n (Blanchard et al.'s condition); 0 when n < 5."""
    return max(0, (n - 3) // 2)


def krum_scores(X: F64, f: int) -> F64:
    """Sum of squared distances from each row to its n - f - 2 nearest other rows."""
    n = X.shape[0]
    k = n - f - 2
    if f < 0 or k < 1:
        raise ValueError(f"Krum needs 0 <= f <= n - 3; got n={n}, f={f}")
    G = X @ X.T
    sq = np.diag(G)
    D2 = np.clip(sq[:, None] + sq[None, :] - 2.0 * G, 0.0, None)
    np.fill_diagonal(D2, np.inf)
    return np.asarray(np.sort(D2, axis=1)[:, :k].sum(axis=1), dtype=np.float64)


def multi_krum_weights(X: F64, f: int, m: int | None = None) -> F64:
    """1 for the m rows with the smallest Krum scores (ties: lower index first), else 0."""
    n = X.shape[0]
    m = n - f if m is None else m
    if not 1 <= m <= n:
        raise ValueError(f"Multi-Krum needs 1 <= m <= n; got n={n}, m={m}")
    order = np.argsort(krum_scores(X, f), kind="stable")
    w = np.zeros(n)
    w[order[:m]] = 1.0
    return w


def multi_krum(
    updates: Sequence[TensorDict],
    weights: Sequence[float] | None = None,
    *,
    f: int | None = None,
    m: int | None = None,
) -> tuple[TensorDict, F64]:
    """(equal-weight mean of the m selected updates, selection weights)."""
    del weights  # Krum averages its selection with equal weights
    names = check_updates(updates)
    X = flatten(updates, names)
    w = multi_krum_weights(X, default_krum_f(len(updates)) if f is None else f, m)
    return unflatten(_weighted_mean(X, w), updates[0], names), w


# ----------------------------------------------------------------------------- FoolsGold


def foolsgold_weights(H: F64, kappa: float = 1.0) -> F64:
    """FoolsGold client weights from the history matrix (one row per client), Algorithm 1."""
    n = H.shape[0]
    if n == 1:
        return np.ones(1)
    norms = np.linalg.norm(H, axis=1)
    Hn = H / np.where(norms > _EPS, norms, 1.0)[:, None]
    cs = Hn @ Hn.T - np.eye(n)
    maxcs = cs.max(axis=1)
    for i in range(n):
        for j in range(n):
            if i != j and maxcs[i] < maxcs[j] and maxcs[j] > 0:
                cs[i, j] *= maxcs[i] / maxcs[j]
    wv = np.clip(1.0 - cs.max(axis=1), 0.0, 1.0)
    wv[wv < _ALPHA_ROUNDING] = 0.0  # identical histories: 1 - cos is float rounding, not 0+
    top = float(wv.max())
    if top <= 0:
        return np.zeros(n)
    wv = wv / top
    wv[wv == 1.0] = 0.99
    with np.errstate(divide="ignore"):
        wv = kappa * (np.log(wv / (1.0 - wv)) + 0.5)
    wv[np.isinf(wv) & (wv > 0)] = 1.0
    wv[wv > 1.0] = 1.0
    wv[(wv < 0.0) | np.isinf(wv)] = 0.0
    return np.asarray(wv, dtype=np.float64)


class FoolsGold:
    """FoolsGold with its per-client history (keyed by client id) across rounds."""

    def __init__(self, kappa: float = 1.0) -> None:
        self.kappa = kappa
        self.history: dict[str, F64] = {}

    def __call__(
        self, updates: Sequence[TensorDict], client_ids: Sequence[str]
    ) -> tuple[TensorDict, F64]:
        """Add this round's updates to the histories; (weighted mean, weights)."""
        if len(client_ids) != len(updates) or len(set(client_ids)) != len(client_ids):
            raise ValueError("FoolsGold needs one distinct client id per update")
        names = check_updates(updates)
        X = flatten(updates, names)
        for cid, x in zip(client_ids, X, strict=True):
            prev = self.history.get(cid)
            if prev is not None and prev.shape != x.shape:
                raise ValueError(f"client {cid!r} changed its update shape")
            self.history[cid] = x.copy() if prev is None else prev + x
        H = np.stack([self.history[c] for c in client_ids])
        w = foolsgold_weights(H, self.kappa)
        return unflatten(_weighted_mean(X, w), updates[0], names), w


# ----------------------------------------------------------------------------- FLTrust


def root_update_from_references(references: Mapping[int, Sequence[TensorDict]]) -> TensorDict:
    """FLTrust's server update, adapted: the mean of every class-reference delta (ADR-012)."""
    refs = [r for c in sorted(references) for r in references[c]]
    if not refs:
        raise ValueError("FLTrust needs at least one class reference")
    names = check_updates(refs)
    return unflatten(flatten(refs, names).mean(axis=0), refs[0], names)


def fltrust_weights(X: F64, g0: F64) -> F64:
    """Trust scores ReLU(cos(x_i, g0))."""
    n0 = float(np.linalg.norm(g0))
    if n0 <= _EPS:
        raise ValueError("FLTrust's server update is zero")
    norms = np.linalg.norm(X, axis=1)
    cos = (X @ g0) / (np.where(norms > _EPS, norms, 1.0) * n0)
    return np.where(norms > _EPS, np.maximum(cos, 0.0), 0.0)


def fltrust(
    updates: Sequence[TensorDict],
    weights: Sequence[float] | None = None,
    *,
    root_update: TensorDict,
) -> tuple[TensorDict, F64]:
    """(trust-weighted mean of the updates rescaled to ||g0||, trust scores)."""
    del weights
    names = check_updates(updates)
    if sorted(root_update) != names:
        raise ValueError("the root update's tensors differ from the clients'")
    X = flatten(updates, names)
    g0 = flatten([root_update], names)[0]
    ts = fltrust_weights(X, g0)
    norms = np.linalg.norm(X, axis=1)
    scaled = X * (float(np.linalg.norm(g0)) / np.where(norms > _EPS, norms, 1.0))[:, None]
    return unflatten(_weighted_mean(scaled, ts), updates[0], names), ts
