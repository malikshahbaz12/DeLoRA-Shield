"""Fitting and scoring of attack attribution (P2-04 fitting; P2-05 evaluation; ADR-017).

This module may read ground truth (ADR-006: only ``delora_engine.evaluation`` does); the firewall's
``attribution`` module never imports it.

Fitting procedure (development seeds only, documented in ADR-017):

* each rule condition's threshold maximises Youden's J (true-positive rate minus false-positive
  rate) between the rule's attack class (positives) and every other labelled client of the
  development rounds (negatives: honest clients and the other attacks), over candidate thresholds
  at the midpoints between sorted distinct values; ties go to the first candidate in sorted order;
* a condition whose best J is below ``MIN_YOUDEN_J`` (0.5: it must separate its class at least
  half-way) is dropped: its threshold is None and the rule is evaluated without it;
* ``ring_cos`` maximises J between pairs of backdoor attackers of the same round (one shared
  trigger per round) and all other pairs;
* each feature's scale is 1.4826 times the median absolute deviation of the feature over the
  honest development clients (the margin unit), floored at 1e-6.

Features are taken for ALL clients of the development rounds, not only flagged ones, so the
thresholds do not depend on which clients a policy happened to flag.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np

from delora_engine.firewall.attribution import ClientFeatures, RoundFeatures

ATTACK_TO_PAYLOAD = {
    "backdoor": "backdoor_like",
    "noise": "noise_like",
    "sign_flip": "sign_flip_like",
}
_MAD_TO_SD = 1.4826
MIN_YOUDEN_J = 0.5
_MIN_SCALE = 1e-6


@dataclass(frozen=True)
class Labelled:
    """One development client: its features and its true label ('honest' or an attack name)."""

    features: ClientFeatures
    label: str


def youden_threshold(
    pos: Sequence[float], neg: Sequence[float], direction: Literal["above", "below"]
) -> tuple[float, float]:
    """(threshold, J) maximising TPR - FPR for "value above/below threshold means positive"."""
    if not pos or not neg:
        raise ValueError("Youden fit needs at least one positive and one negative value")
    p = np.asarray(pos, dtype=np.float64)
    n = np.asarray(neg, dtype=np.float64)
    vals = np.unique(np.concatenate([p, n]))
    cands = (vals[:-1] + vals[1:]) / 2.0 if len(vals) > 1 else vals
    best_t, best_j = float(cands[0]), -np.inf
    for t in cands:
        if direction == "above":
            j = float((p > t).mean() - (n > t).mean())
        else:
            j = float((p < t).mean() - (n < t).mean())
        if j > best_j:
            best_t, best_j = float(t), j
    return best_t, best_j


def _scale(values: Iterable[float]) -> float:
    v = np.asarray(list(values), dtype=np.float64)
    mad = float(np.median(np.abs(v - np.median(v)))) if v.size else 0.0
    return max(_MAD_TO_SD * mad, _MIN_SCALE)


def fit_rules(
    clients: Sequence[Labelled],
    ring_pairs: Sequence[tuple[float, bool]],
    *,
    fitted_on: str,
    top_layers: int = 3,
) -> dict[str, Any]:
    """Attribution policy values from development data (see the module docstring).

    Args:
        clients: every client of the development rounds with its true label.
        ring_pairs: (ring cosine, both are backdoor attackers of the same round) per client pair.
    Returns the keyword arguments of :class:`delora_common.policy.AttributionPolicy` plus a
    ``fit`` block with the J value of every threshold.
    """

    def split(attack: str, get: Any) -> tuple[list[float], list[float]]:
        pos = [get(c.features) for c in clients if c.label == attack]
        neg = [get(c.features) for c in clients if c.label != attack]
        return pos, neg

    spec: dict[str, tuple[str, Any, Literal["above", "below"]]] = {
        "noise_norm_z": ("noise", lambda f: f.norm_z, "above"),
        "noise_eff_rank": ("noise", lambda f: f.eff_rank_ratio, "above"),
        "noise_cos_abs": ("noise", lambda f: abs(f.cos_reference), "below"),
        "flip_cos_reference": ("sign_flip", lambda f: f.cos_reference, "below"),
        "flip_cos_trimmed": ("sign_flip", lambda f: f.cos_trimmed_mean, "below"),
        "flip_norm_abs_z": ("sign_flip", lambda f: abs(f.norm_z), "below"),
        "backdoor_eff_rank": ("backdoor", lambda f: f.eff_rank_ratio, "below"),
        "backdoor_projected_peer": ("backdoor", lambda f: f.projected_peer, "above"),
        "backdoor_concentration": ("backdoor", lambda f: f.class_concentration, "above"),
    }
    out: dict[str, Any] = {}
    fit: dict[str, dict[str, Any]] = {}
    for key, (attack, get, direction) in spec.items():
        pos, neg = split(attack, get)
        t, j = youden_threshold(pos, neg, direction)
        out[key] = round(t, 6) if j >= MIN_YOUDEN_J else None
        fit[key] = {
            "threshold": round(t, 6),
            "youden_j": round(j, 6),
            "kept": j >= MIN_YOUDEN_J,
            "n_pos": len(pos),
            "n_neg": len(neg),
        }
    t, j = youden_threshold(
        [c for c, same in ring_pairs if same], [c for c, same in ring_pairs if not same], "above"
    )
    out["ring_cos"] = round(t, 6)
    fit["ring_cos"] = {
        "youden_j": round(j, 6),
        "n_pos": sum(same for _, same in ring_pairs),
        "n_neg": sum(not same for _, same in ring_pairs),
    }
    honest = [c.features for c in clients if c.label == "honest"]
    if not honest:
        raise ValueError("fitting needs honest development clients for the scales")
    feats = ("norm_z", "cos_reference", "cos_trimmed_mean", "eff_rank_ratio", "projected_peer")
    out["scales"] = {
        k: round(_scale(getattr(f, k) for f in honest), 6) for k in (*feats, "class_concentration")
    }
    out["top_layers"] = top_layers
    out["fitted_on"] = fitted_on
    out["fit"] = fit
    return out


def labelled_round(
    rf: RoundFeatures, labels: dict[str, str]
) -> tuple[list[Labelled], list[tuple[float, bool]]]:
    """Development samples of one round: every client, and every client pair for ``ring_cos``."""
    ids = rf.client_ids
    clients = [Labelled(rf.clients[c], labels[c]) for c in ids]
    pairs: list[tuple[float, bool]] = []
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            same = labels[ids[i]] == labels[ids[j]] == "backdoor"
            pairs.append((float(rf.ring_cosine[i, j]), same))
    return clients, pairs
