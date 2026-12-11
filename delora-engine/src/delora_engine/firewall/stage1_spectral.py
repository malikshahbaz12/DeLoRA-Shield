"""Firewall Stage 1: spectral anomaly analysis of a round's LoRA deltas (I-11, ADR-003, ADR-010).

Pure NumPy/SciPy; torch is never imported here.

Pipeline for n validated clients (fixed tensor order, clients sorted by id):

1. Representation. ``factors``: x_i = concat(dA, dB) over all q/v layers (M = sum of factor
   sizes). ``product``: x_i = concat over layers of dW = (alpha/r)(B'A' - BA), handled
   implicitly through inner products (rank-2r factorisation), never materialised unless the
   median centre needs coordinates.
2. Row-normalise (x_i / ||x_i||). Normalising FIRST makes every score invariant to positive
   scaling of a single update (magnitude attacks are the norm-bound rule's job, M3 completion).
3. Centre per policy (none | mean | coordinate-wise median), then row-normalise again.
4. Gram G = Xc Xc^T (n x n); ``scipy.linalg.eigh``. Report the spectrum, the spectral ratio
   lambda1 / sum(lambda), the gap lambda1 / lambda2 and the Marchenko-Pastur reference edge.
5. Per-client scores:
   * spectral_i = sum_{j<k} lambda_j U_ij^2  (share of client i's centred direction that lies
     in the top-k spike, in [0, 1]);
   * peer_i = mean cosine to the m nearest peers on the UNCENTRED normalised rows (does not
     depend on who the majority is, so a median captured by a Sybil majority cannot hide it);
   * combined_i = w_spectral * spectral_i + w_peer * peer_i (ranking and plots only).
6. Decision v1 (ADR-010): the round is suspicious if spectral_ratio > tau_ratio; inside a
   suspicious round, a client is QUARANTINEd only if it scores high on BOTH: peer_i > tau_peer
   AND spectral_i > tau_spectral (each calibrated on all-honest rounds). Everyone else ALLOW.
   Why not a threshold on the combined score: once a ring dominates the round (60%), mean
   centring pushes honest clients' centred vectors onto the spike as well (negative side), so
   their spectral score rises while their peer score does not. The AND rule keeps them out.
7. Decision v2 (ADR-012): measured v1 recall was 0 because honest clients that share a dominant
   class look as alike as a Sybil ring (label-skew confounder). The coordinator supplies class
   references (LoRA trained on its own clean samples of one class each); their unit directions,
   averaged per class, span the label-skew subspace S (dim = number of classes). Each unit client
   row is projected onto the orthogonal complement of S and renormalised, and
   projected_peer_i = peer score on those residuals. A client is QUARANTINEd iff
   projected_peer_i > tau_projected_peer (null-calibrated). No centring is involved, so a Sybil
   majority cannot move the reference point; class_energy_i = ||P_S x_i||^2 is reported as a
   diagnostic (share of the update explained by label skew).
"""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

import numpy as np
import numpy.typing as npt
from scipy import linalg

from delora_common.artifacts import TensorDict
from delora_common.policy import Stage1Policy
from delora_common.registry import ModelSpec

F64 = npt.NDArray[np.float64]
_EPS = 1e-12
_RESID_EPS = 1e-6


@dataclass
class Stage1Report:
    """Everything Stage 1 computed for one round (serialisable)."""

    client_ids: list[str]
    representation: str
    centring: str
    dim: int
    eigenvalues: list[float]
    spectral_ratio: float
    eigengap: float
    mp_ratio_edge: float
    triggered: bool
    spectral: dict[str, float]
    peer: dict[str, float]
    combined: dict[str, float]
    pca2: dict[str, list[float]]
    seconds: float
    memory_bytes: int
    thresholds: dict[str, float] = field(default_factory=dict)
    decision_rule: str = "v1"
    projected_peer: dict[str, float] = field(default_factory=dict)
    class_energy: dict[str, float] = field(default_factory=dict)
    reference_dim: int = 0
    pca2_projected: dict[str, list[float]] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def round_evidence(self) -> dict[str, Any]:
        """Round-level values that every verdict's evidence hash commits to."""
        return {
            "spectral_ratio": round(self.spectral_ratio, 12),
            "eigenvalues": [round(v, 12) for v in self.eigenvalues],
            "triggered": self.triggered,
            "representation": self.representation,
            "centring": self.centring,
            "decision_rule": self.decision_rule,
            "reference_dim": self.reference_dim,
        }


# ----------------------------------------------------------------------------- matrices


def factor_matrix(updates: list[TensorDict], names: list[str]) -> F64:
    """Stack factor deltas into X, shape (n, M), float64, tensors in ``names`` order."""
    rows = [np.concatenate([u[k].astype(np.float64).ravel() for k in names]) for u in updates]
    return np.stack(rows)


@dataclass(frozen=True)
class ClientMatrix:
    """The client matrix Stage 1 works on (factors representation), rows in sorted id order.

    ``unit`` are the row-normalised factor deltas (step 2 of the module docstring); ``centred``
    are those rows centred per policy (step 3; ``none`` returns ``unit`` itself). ``analyse``
    builds its matrices from this function, and the read API's projection endpoint (I-14) calls
    it too, so the console never re-implements the engine's preprocessing.
    """

    client_ids: list[str]
    raw: F64
    unit: F64
    centred: F64
    centring: str
    representation: str = "factors"


def client_matrix(
    client_ids: list[str],
    updates: list[TensorDict],
    spec: ModelSpec,
    *,
    lora_r: int,
    centring: str,
    representation: str = "factors",
) -> ClientMatrix:
    """Stack, row-normalise and centre client updates exactly as :func:`analyse` does."""
    if representation != "factors":
        raise ValueError(
            "client_matrix supports the 'factors' representation only; 'product' rows are "
            "never materialised (Stage 1 works on their Gram matrix)"
        )
    if len(client_ids) != len(updates):
        raise ValueError("client_ids and updates differ in length")
    order = np.argsort(np.asarray(client_ids))
    ids = [client_ids[i] for i in order]
    names = sorted(spec.adapter_tensor_shapes(lora_r))
    X = factor_matrix([updates[i] for i in order], names)
    norms = np.linalg.norm(X, axis=1)
    Xn = X / np.where(norms > _EPS, norms, 1.0)[:, None]
    if centring == "none":
        Xc = Xn
    elif centring == "mean":
        Xc = Xn - Xn.mean(axis=0, keepdims=True)
    elif centring == "median":
        Xc = Xn - np.median(Xn, axis=0, keepdims=True)
    else:
        raise ValueError(f"unknown centring {centring!r}")
    return ClientMatrix(client_ids=ids, raw=X, unit=Xn, centred=Xc, centring=centring)


def _product_factors(u: TensorDict, g: TensorDict, layer: str, scale: float) -> tuple[F64, F64]:
    """dW = scale * (B'A' - BA) = P @ Q with P = scale[B', -B] (out x 2r), Q = [A'; A] (2r x in)."""
    a_key, b_key = f"{layer}.lora_A.weight", f"{layer}.lora_B.weight"
    A, B = g[a_key].astype(np.float64), g[b_key].astype(np.float64)
    A1 = A + u[a_key].astype(np.float64)
    B1 = B + u[b_key].astype(np.float64)
    return scale * np.concatenate([B1, -B], axis=1), np.concatenate([A1, A], axis=0)


def product_gram(
    updates: list[TensorDict], global_adapter: TensorDict, layers: list[str], scale: float
) -> F64:
    """Exact Gram of the per-layer products without materialising any dW.

    <P_i Q_i, P_j Q_j>_F = sum((P_i^T P_j) * (Q_i Q_j^T)) for (2r x 2r) blocks.
    """
    n = len(updates)
    K = np.zeros((n, n))
    for layer in layers:
        PQ = [_product_factors(u, global_adapter, layer, scale) for u in updates]
        P = np.stack([pq[0] for pq in PQ])  # (n, out, 2r)
        Q = np.stack([pq[1] for pq in PQ])  # (n, 2r, in)
        PtP = np.einsum("iak,jal->ijkl", P, P)
        QQt = np.einsum("ikb,jlb->ijkl", Q, Q)
        K += np.einsum("ijkl,ijkl->ij", PtP, QQt)
    return K


def product_median_centred_gram(
    updates: list[TensorDict],
    global_adapter: TensorDict,
    layers: list[str],
    scale: float,
    norms: F64,
) -> tuple[F64, int]:
    """Gram of median-centred, normalised product rows, materialising one layer at a time."""
    n = len(updates)
    K = np.zeros((n, n))
    peak = 0
    for layer in layers:
        rows = []
        for u in updates:
            P, Q = _product_factors(u, global_adapter, layer, scale)
            rows.append((P @ Q).ravel())
        W = np.stack(rows) / norms[:, None]
        peak = max(peak, W.nbytes)
        W -= np.median(W, axis=0, keepdims=True)
        K += W @ W.T
    return K, peak


def _cosine_from_gram(K: F64) -> F64:
    d = np.sqrt(np.clip(np.diag(K), 0.0, None))
    safe = np.where(d > _EPS, d, 1.0)
    C = K / np.outer(safe, safe)
    zero = d <= _EPS
    C[zero, :] = 0.0
    C[:, zero] = 0.0
    return np.asarray(C, dtype=np.float64)


def _centre_gram(Kn: F64, centring: str) -> F64:
    """Centre a Gram of unit rows by the mean (double centring) or return it unchanged."""
    if centring == "none":
        return Kn
    if centring == "mean":
        n = Kn.shape[0]
        H = np.eye(n) - np.full((n, n), 1.0 / n)
        return np.asarray(H @ Kn @ H, dtype=np.float64)
    raise ValueError(f"centring {centring!r} needs explicit coordinates")


def skew_basis(references: dict[int, list[TensorDict]], names: list[str]) -> F64:
    """Orthonormal basis (M x k) of the label-skew subspace from coordinator class references.

    Per class: mean of the unit factor directions of its references (averaging seeds denoises
    the direction); then QR over classes. Classes are taken in sorted order.
    """
    if not references:
        raise ValueError("decision rule v2 needs at least one class reference")
    dirs = []
    for c in sorted(references):
        R = factor_matrix(references[c], names)
        R /= np.where((nr := np.linalg.norm(R, axis=1)) > _EPS, nr, 1.0)[:, None]
        v = R.mean(axis=0)
        dirs.append(v / max(float(np.linalg.norm(v)), _EPS))
    Q, _ = np.linalg.qr(np.stack(dirs).T)
    return np.asarray(Q, dtype=np.float64)


def project_out(Xn: F64, Q: F64) -> tuple[F64, F64]:
    """(unit residual rows after removing span(Q), class energy ||Q^T x||^2 per row).

    A residual shorter than ``_RESID_EPS`` (rows are unit length) is float rounding of an update
    that lies entirely in the label-skew span: it becomes zero, not a random unit vector.
    """
    coef = Xn @ Q
    R = Xn - coef @ Q.T
    nr = np.linalg.norm(R, axis=1)
    keep = nr > _RESID_EPS
    R = np.where(keep[:, None], R / np.where(keep, nr, 1.0)[:, None], 0.0)
    return np.asarray(R, dtype=np.float64), np.asarray((coef**2).sum(axis=1))


# ----------------------------------------------------------------------------- scores


def peer_scores(C_uncentred: F64, m: int) -> F64:
    """Mean cosine to the ``m`` most similar other clients (uncentred, normalised rows)."""
    n = C_uncentred.shape[0]
    m_eff = max(1, min(m, n - 1))
    S = C_uncentred.copy()
    np.fill_diagonal(S, -np.inf)
    top = -np.sort(-S, axis=1)[:, :m_eff]
    return np.asarray(top.mean(axis=1), dtype=np.float64)


def spectral_scores(evals: F64, evecs: F64, k: int) -> F64:
    """sum_{j<k} lambda_j U_ij^2 for eigenvalues sorted descending; in [0, 1] for unit rows."""
    kk = min(k, len(evals))
    lam = np.clip(evals[:kk], 0.0, None)
    return np.asarray((evecs[:, :kk] ** 2) @ lam, dtype=np.float64)


def marchenko_pastur_ratio_edge(n: int, dim: int) -> float:
    """MP upper edge for n unit-norm i.i.d. rows in ``dim`` dims, as a share of trace n.

    Reference only: real honest updates are far from i.i.d. noise, so this edge is expected to
    be exceeded by clean rounds too. The empirical null (E-1) sets the operational threshold.
    """
    return float((1.0 + np.sqrt(n / max(dim, 1))) ** 2 / n)


# ----------------------------------------------------------------------------- analysis


def analyse(
    client_ids: list[str],
    updates: list[TensorDict],
    policy: Stage1Policy,
    spec: ModelSpec,
    *,
    lora_r: int,
    lora_alpha: float,
    global_adapter: TensorDict | None = None,
    references: dict[int, list[TensorDict]] | None = None,
) -> Stage1Report:
    """Run Stage 1 on validated updates. Inputs are sorted by client id internally.

    Args:
        references: class -> coordinator class-reference deltas; required by decision rule v2.
    """
    if len(client_ids) != len(updates):
        raise ValueError("client_ids and updates differ in length")
    order = np.argsort(np.asarray(client_ids))
    ids = [client_ids[i] for i in order]
    ups = [updates[i] for i in order]
    n = len(ids)
    t0 = time.perf_counter()
    rep: Literal["factors", "product"] = policy.representation
    names = sorted(spec.adapter_tensor_shapes(lora_r))
    layers = spec.layer_keys()

    proj_peer: F64 | None = None
    proj_pcs: F64 | None = None
    energy: F64 | None = None
    ref_dim = 0
    if rep == "factors":
        cm = client_matrix(ids, ups, spec, lora_r=lora_r, centring=policy.centring)
        X, Xn = cm.raw, cm.unit
        dim = X.shape[1]
        mem = int(X.nbytes)
        C_unc = Xn @ Xn.T
        if policy.decision_rule == "v2":
            if references is None:
                raise ValueError(
                    "decision rule v2 needs the coordinator's class references (ADR-012)"
                )
            Qs = skew_basis(references, names)
            ref_dim = int(Qs.shape[1])
            Rn, energy = project_out(Xn, Qs)
            C_proj = Rn @ Rn.T
            proj_peer = peer_scores(C_proj, policy.peer_neighbours)
            pw, pv = linalg.eigh(C_proj)
            top = np.argsort(pw)[::-1][:2]
            proj_pcs = pv[:, top] * np.sqrt(np.clip(pw[top], 0.0, None))[None, :]
        if policy.centring == "median":
            Kc = cm.centred @ cm.centred.T
        else:
            # Mean centring stays in Gram form (H Kn H): the same matrix as centred @ centred.T
            # up to rounding, and the form every published Stage 1 report was computed with.
            Kc = _centre_gram(C_unc, policy.centring)
    else:
        if global_adapter is None:
            raise ValueError("representation='product' needs the round's global adapter")
        scale = lora_alpha / lora_r
        K = product_gram(ups, global_adapter, layers, scale)
        dim = sum(int(np.prod(spec.module_dims[layer.rsplit(".", 1)[1]])) for layer in layers)
        mem = int(n * n * 8)
        C_unc = _cosine_from_gram(K)
        if policy.centring == "median":
            norms = np.sqrt(np.clip(np.diag(K), _EPS, None))
            Kc, mem = product_median_centred_gram(ups, global_adapter, layers, scale, norms)
        else:
            Kc = _centre_gram(C_unc, policy.centring)

    G = _cosine_from_gram(Kc)
    evals, evecs = linalg.eigh(G)
    idx = np.argsort(evals)[::-1]
    evals = np.clip(evals[idx], 0.0, None)
    evecs = evecs[:, idx]
    total = float(evals.sum())
    ratio = float(evals[0] / total) if total > _EPS else 0.0
    gap = float(evals[0] / evals[1]) if n > 1 and evals[1] > _EPS else float("inf")

    spec_s = spectral_scores(evals, evecs, policy.top_k)
    peer_s = peer_scores(C_unc, policy.peer_neighbours)
    comb = policy.w_spectral * spec_s + policy.w_peer * peer_s
    pcs = evecs[:, :2] * np.sqrt(evals[:2])[None, :]
    if pcs.shape[1] < 2:
        pcs = np.pad(pcs, ((0, 0), (0, 2 - pcs.shape[1])))
    secs = time.perf_counter() - t0
    if policy.decision_rule == "v2":
        assert proj_peer is not None and energy is not None  # factors-only, checked by policy
        triggered = bool((proj_peer > policy.tau_projected_peer).any())
    else:
        triggered = bool(ratio > policy.tau_ratio)

    return Stage1Report(
        client_ids=ids,
        representation=rep,
        centring=policy.centring,
        dim=int(dim),
        eigenvalues=[float(v) for v in evals],
        spectral_ratio=ratio,
        eigengap=gap,
        mp_ratio_edge=marchenko_pastur_ratio_edge(n, int(dim)),
        triggered=triggered,
        spectral={c: float(v) for c, v in zip(ids, spec_s, strict=True)},
        peer={c: float(v) for c, v in zip(ids, peer_s, strict=True)},
        combined={c: float(v) for c, v in zip(ids, comb, strict=True)},
        pca2={c: [float(pcs[i, 0]), float(pcs[i, 1])] for i, c in enumerate(ids)},
        seconds=secs,
        memory_bytes=mem,
        thresholds={
            "tau_ratio": policy.tau_ratio,
            "tau_peer": policy.tau_peer,
            "tau_spectral": policy.tau_spectral,
            "tau_projected_peer": policy.tau_projected_peer,
        },
        decision_rule=policy.decision_rule,
        projected_peer=(
            {c: float(v) for c, v in zip(ids, proj_peer, strict=True)}
            if proj_peer is not None
            else {}
        ),
        class_energy=(
            {c: float(v) for c, v in zip(ids, energy, strict=True)} if energy is not None else {}
        ),
        reference_dim=ref_dim,
        pca2_projected=(
            {c: [float(proj_pcs[i, 0]), float(proj_pcs[i, -1])] for i, c in enumerate(ids)}
            if proj_pcs is not None
            else {}
        ),
    )


def decide(report: Stage1Report, policy: Stage1Policy) -> dict[str, tuple[bool, list[str]]]:
    """Decision rule v1 (ADR-010) or v2 (ADR-012): client -> (quarantine?, reasons)."""
    out: dict[str, tuple[bool, list[str]]] = {}
    if policy.decision_rule == "v2":
        for c in report.client_ids:
            pp = report.projected_peer[c]
            if pp > policy.tau_projected_peer:
                out[c] = (
                    True,
                    [
                        f"S1:SKEW_PROJECTED_PEER peer={pp:.4f}>{policy.tau_projected_peer}",
                        f"S1:CLASS_ENERGY {report.class_energy[c]:.4f}",
                    ],
                )
            else:
                out[c] = (False, [])
        return out
    for c in report.client_ids:
        if not report.triggered:
            out[c] = (False, [])
            continue
        peer, spec = report.peer[c], report.spectral[c]
        if peer > policy.tau_peer and spec > policy.tau_spectral:
            out[c] = (
                True,
                [
                    f"S1:ROUND_SPIKE ratio={report.spectral_ratio:.4f}>{policy.tau_ratio}",
                    f"S1:PEER peer={peer:.4f}>{policy.tau_peer}",
                    f"S1:SPECTRAL spectral={spec:.4f}>{policy.tau_spectral}",
                ],
            )
        else:
            out[c] = (False, [])
    return out
