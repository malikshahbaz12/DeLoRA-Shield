"""Attack attribution for flagged clients (P2-04, ADR-017; implementation plan section 3.2).

A hypothesis about what a flagged update attempted, written to ``extra["attribution"]`` of its
verdict record. It never changes a verdict, score, threshold or slash; with attribution on and off
the records are identical apart from that field (tested). Inputs are only the round's validated
updates, the global adapter and the coordinator's class references, the same inputs Stage 1 holds
(ADR-006: no ground truth, no client code). Pure NumPy.

Features per client (all clients of the round, sorted by id):

* ``norm_z``: robust z of the raw factor-update norm against the cohort (as the P2-03 check).
* ``cos_reference``: cosine of the unit update to the mean unit class-reference direction.
* ``cos_trimmed_mean``: cosine to the leave-one-out trimmed mean of the other clients.
* ``eff_rank_ratio``: effective rank (Roy and Vetterli, EUSIPCO 2007: exp of the entropy of the
  normalised singular values) of each layer's dW, from the exact 2r x 2r core (P2-01), divided by
  2r and averaged over layers weighted by each layer's share of ||dW||^2.
* ``class_energy`` and ``projected_peer``: the ADR-012 label-skew energy and the peer score of
  the residual after projecting out the class span.
* ``class_concentration``: the largest share of the client's energy on one unit class direction,
  (x . d_c)^2 / sum_c (x . d_c)^2.

Rules (hypotheses, ADR-017; thresholds in ``policy.attribution``): a condition's margin is
(value - threshold) / scale for "above" and (threshold - value) / scale for "below"; a rule's score
is the smallest margin of its conditions (it fires when the score is positive).

* ``noise_like``: norm_z above noise_norm_z, OR (eff_rank_ratio above noise_eff_rank AND
  |cos_reference| below noise_cos_abs); score = max of the two branches.
* ``sign_flip_like``: cos_reference below flip_cos_reference AND cos_trimmed_mean below
  flip_cos_trimmed AND |norm_z| below flip_norm_abs_z.
* ``backdoor_like``: eff_rank_ratio below backdoor_eff_rank AND projected_peer above
  backdoor_projected_peer AND class_concentration above backdoor_concentration.
* A condition whose threshold is None was dropped by the fit (it did not separate its class on
  the development data) and is skipped; a rule or branch with no conditions left never fires.
* ``unknown`` when no rule fires. The payload is the rule with the highest score; ``confidence``
  is its margin over the next class, where ``unknown`` counts as score 0 (for ``unknown``: the
  margin by which the best rule missed).

Coordination: clients are linked when the cosine of their label-skew-projected unit updates
exceeds ``ring_cos``; a connected group of at least 2 clients is a ring (its id is a hash of the
sorted member ids), otherwise the client is ``lone``.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np

from delora_common.artifacts import TensorDict
from delora_common.policy import AttributionPolicy
from delora_common.registry import ModelSpec
from delora_engine.firewall.stage1_spectral import (
    F64,
    class_directions,
    client_matrix,
    cohort_alignment,
    peer_scores,
    product_singular_values,
    project_out,
    reference_alignment,
    robust_z,
    skew_basis,
)

SCHEMA = 1
PAYLOADS = ("backdoor_like", "noise_like", "sign_flip_like")  # tie order
FEATURES = (
    "norm_z",
    "cos_reference",
    "cos_trimmed_mean",
    "eff_rank_ratio",
    "class_energy",
    "projected_peer",
    "class_concentration",
)
_EPS = 1e-12
_ND = 6  # decimals kept in the record


@dataclass(frozen=True)
class ClientFeatures:
    """Attribution features of one client (see the module docstring)."""

    norm_z: float
    cos_reference: float
    cos_trimmed_mean: float
    eff_rank_ratio: float
    class_energy: float
    projected_peer: float
    class_concentration: float
    layer_shares: tuple[tuple[str, float], ...]

    def values(self) -> dict[str, float]:
        d = asdict(self)
        d.pop("layer_shares")
        return {k: float(v) for k, v in d.items()}


@dataclass(frozen=True)
class RoundFeatures:
    """Features of every client of a round plus the pairwise ring cosines."""

    client_ids: list[str]
    clients: dict[str, ClientFeatures]
    ring_cosine: F64  # (n x n), rows and columns in client_ids order


def effective_rank(s: F64) -> float:
    """exp(entropy of s / sum(s)); 0 for an all-zero spectrum."""
    total = float(s.sum())
    if total <= _EPS:
        return 0.0
    p = s[s > 0] / total
    return float(np.exp(-(p * np.log(p)).sum()))


def compute_features(
    client_ids: list[str],
    updates: list[TensorDict],
    spec: ModelSpec,
    *,
    lora_r: int,
    lora_alpha: float,
    global_adapter: TensorDict,
    references: dict[int, list[TensorDict]],
    trim: float,
    peer_neighbours: int,
) -> RoundFeatures:
    """Features of every client (sorted by id) from updates, global adapter and references."""
    cm = client_matrix(client_ids, updates, spec, lora_r=lora_r, centring="none")
    ids = cm.client_ids
    by_id = dict(zip(client_ids, updates, strict=True))
    Xn = cm.unit
    names = sorted(spec.adapter_tensor_shapes(lora_r))
    layers = spec.layer_keys()
    scale = lora_alpha / lora_r

    norm_z = robust_z(np.linalg.norm(cm.raw, axis=1))
    D = class_directions(references, names)
    cos_ref = reference_alignment(Xn, D)
    cos_tm = cohort_alignment(Xn, trim)
    R, energy = project_out(Xn, skew_basis(references, names))
    ring = np.asarray(R @ R.T, dtype=np.float64)
    proj_peer = peer_scores(ring, peer_neighbours)
    per_class = (Xn @ D.T) ** 2
    conc = per_class.max(axis=1) / np.maximum(per_class.sum(axis=1), _EPS)

    out: dict[str, ClientFeatures] = {}
    for i, cid in enumerate(ids):
        sv = product_singular_values(by_id[cid], global_adapter, layers, scale)
        layer_energy = {lay: float((s**2).sum()) for lay, s in sv.items()}
        total = sum(layer_energy.values())
        shares = {lay: (e / total if total > _EPS else 0.0) for lay, e in layer_energy.items()}
        eff = sum(shares[lay] * effective_rank(s) / (2 * lora_r) for lay, s in sv.items())
        ranked = tuple(sorted(shares.items(), key=lambda kv: (-kv[1], kv[0])))
        out[cid] = ClientFeatures(
            norm_z=float(norm_z[i]),
            cos_reference=float(cos_ref[i]),
            cos_trimmed_mean=float(cos_tm[i]),
            eff_rank_ratio=float(eff),
            class_energy=float(energy[i]),
            projected_peer=float(proj_peer[i]),
            class_concentration=float(conc[i]),
            layer_shares=ranked,
        )
    return RoundFeatures(ids, out, ring)


# ----------------------------------------------------------------------------- rules


_NEVER = float("-inf")


def _above(v: float, thr: float | None, scale: float) -> float | None:
    return None if thr is None else (v - thr) / scale


def _below(v: float, thr: float | None, scale: float) -> float | None:
    return None if thr is None else (thr - v) / scale


def _all(*margins: float | None) -> float:
    """Score of an AND of conditions; dropped conditions (None) are skipped, and a rule whose
    conditions were all dropped never fires."""
    kept = [m for m in margins if m is not None]
    return min(kept) if kept else _NEVER


def rule_scores(f: ClientFeatures, pol: AttributionPolicy) -> dict[str, float]:
    """Score of each payload rule (positive = fires)."""
    sc = pol.scales
    noise_norm = _all(_above(f.norm_z, pol.noise_norm_z, sc["norm_z"]))
    noise_flat = _all(
        _above(f.eff_rank_ratio, pol.noise_eff_rank, sc["eff_rank_ratio"]),
        _below(abs(f.cos_reference), pol.noise_cos_abs, sc["cos_reference"]),
    )
    flip = _all(
        _below(f.cos_reference, pol.flip_cos_reference, sc["cos_reference"]),
        _below(f.cos_trimmed_mean, pol.flip_cos_trimmed, sc["cos_trimmed_mean"]),
        _below(abs(f.norm_z), pol.flip_norm_abs_z, sc["norm_z"]),
    )
    backdoor = _all(
        _below(f.eff_rank_ratio, pol.backdoor_eff_rank, sc["eff_rank_ratio"]),
        _above(f.projected_peer, pol.backdoor_projected_peer, sc["projected_peer"]),
        _above(f.class_concentration, pol.backdoor_concentration, sc["class_concentration"]),
    )
    return {
        "backdoor_like": backdoor,
        "noise_like": max(noise_norm, noise_flat),
        "sign_flip_like": flip,
    }


def classify(f: ClientFeatures, pol: AttributionPolicy) -> tuple[str, float]:
    """(payload, confidence) from the rule scores; ``unknown`` counts as score 0."""
    scores = rule_scores(f, pol)
    best = max(PAYLOADS, key=lambda k: (scores[k], -PAYLOADS.index(k)))
    if scores[best] <= 0.0:
        return "unknown", -scores[best] if scores[best] > _NEVER else 0.0
    runner_up = max([0.0, *(scores[k] for k in PAYLOADS if k != best)])
    return best, scores[best] - runner_up


def rings(rf: RoundFeatures, ring_cos: float) -> dict[str, list[str]]:
    """client -> sorted members of its connected group (itself only when unlinked)."""
    ids = rf.client_ids
    n = len(ids)
    parent = list(range(n))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(n):
        for j in range(i + 1, n):
            if rf.ring_cosine[i, j] > ring_cos:
                parent[find(i)] = find(j)
    groups: dict[int, list[str]] = {}
    for i, cid in enumerate(ids):
        groups.setdefault(find(i), []).append(cid)
    return {cid: sorted(groups[find(i)]) for i, cid in enumerate(ids)}


def ring_id(members: list[str]) -> str:
    return "ring-" + hashlib.sha256(",".join(sorted(members)).encode()).hexdigest()[:12]


def attribute(
    flagged: list[str],
    rf: RoundFeatures,
    pol: AttributionPolicy,
    *,
    round_id: str,
    first_flagged: dict[str, str] | None = None,
    ring_history: Mapping[str, tuple[int, Mapping[str, int]]] | None = None,
) -> dict[str, dict[str, Any]]:
    """The schema-1 attribution dictionary for each flagged client.

    Args:
        ring_history: with Stage 2 on (P3-06), client -> (rounds in a ring, partner -> rounds
            linked) before this round, from the Stage 2 history. ``coordination`` then also
            carries ``rounds_in_ring`` and ``persistent_partners`` (partners linked in at least
            two rounds, this one included). Without it the dictionary is unchanged.
    """
    groups = rings(rf, pol.ring_cos)
    out: dict[str, dict[str, Any]] = {}
    for cid in sorted(flagged):
        f = rf.clients[cid]
        payload, confidence = classify(f, pol)
        members = groups[cid]
        is_ring = len(members) >= 2
        coordination: dict[str, Any] = {
            "kind": "ring" if is_ring else "lone",
            "ring_id": ring_id(members) if is_ring else None,
            "ring_size": len(members) if is_ring else 1,
        }
        if ring_history is not None:
            before_rounds, before = ring_history.get(cid, (0, {}))
            linked = dict(before)
            if is_ring:
                for other in members:
                    if other != cid:
                        linked[other] = linked.get(other, 0) + 1
            coordination["rounds_in_ring"] = before_rounds + (1 if is_ring else 0)
            coordination["persistent_partners"] = sorted(p for p, n in linked.items() if n >= 2)
        out[cid] = {
            "schema": SCHEMA,
            "payload": payload,
            "coordination": coordination,
            "first_flagged_round": min(round_id, (first_flagged or {}).get(cid, round_id)),
            "layers": [
                {"layer": lay, "share": round(share, _ND)}
                for lay, share in f.layer_shares[: pol.top_layers]
            ],
            "confidence": round(confidence, _ND),
            "features": {k: round(v, _ND) for k, v in f.values().items()},
        }
    return out
