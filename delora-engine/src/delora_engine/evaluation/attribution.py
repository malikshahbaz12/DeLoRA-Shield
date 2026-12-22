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

Evaluation (P2-05), per client-round of the scored rounds:

* the true class is the simulator label (honest, backdoor, noise, sign_flip), read here only;
* the predicted class is ``none`` for a client the firewall did not flag (ALLOW), otherwise the
  attribution payload (``backdoor_like``, ``noise_like``, ``sign_flip_like`` or ``unknown``).
  ``unknown`` is its own column and is never dropped. A flagged client without an attribution
  block is an error: the evaluation needs runs scored with attribution on;
* the confusion matrix has every true class as a row and every predicted class as a column;
  per payload class, recall = matched / true class size and precision = matched / predicted
  column size, each with a Wilson 95% interval;
* the true colluding group of a round is all its backdoor attackers when there are at least two
  (every ``sybil_mode`` shares the trigger and target); noise and sign-flip attackers act alone.
  Over flagged attackers, the coordination kind (ring or lone) is right when it matches the true
  kind, and the group is exact when a ring's ``ring_id`` equals the id of the true group (a
  lone prediction for a lone attacker is exact);
* time to first flag: per attacker of a variant, the number of rounds before its first flagged
  round (0 = flagged in its first attacked round); attackers never flagged are counted apart.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

import numpy as np

from delora_common.config import BACKDOOR_PAYLOADS
from delora_engine.evaluation.stats import Interval, bootstrap, wilson
from delora_engine.firewall.attribution import ClientFeatures, RoundFeatures, ring_id

ATTACK_TO_PAYLOAD = {
    "backdoor": "backdoor_like",
    "noise": "noise_like",
    "sign_flip": "sign_flip_like",
}
TRUE_CLASSES = ("honest", "backdoor", "noise", "sign_flip")
PREDICTED_CLASSES = ("none", "backdoor_like", "noise_like", "sign_flip_like", "unknown")
FLAGGED_VERDICTS = frozenset({"QUARANTINE", "BLOCK"})
_MAD_TO_SD = 1.4826


def true_class(label: str) -> str:
    """Attribution class of a simulator label: an adaptive ring's payload is the backdoor
    (ADR-022), so it is scored as one."""
    return "backdoor" if label in BACKDOOR_PAYLOADS else label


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
    labels = {c: true_class(lab) for c, lab in labels.items()}
    clients = [Labelled(rf.clients[c], labels[c]) for c in ids]
    pairs: list[tuple[float, bool]] = []
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            same = labels[ids[i]] == labels[ids[j]] == "backdoor"
            pairs.append((float(rf.ring_cosine[i, j]), same))
    return clients, pairs


# ---------------------------------------------------------------- P2-05 evaluation


@dataclass(frozen=True)
class Outcome:
    """One scored client-round: truth (from the labels) and what the firewall said."""

    variant: str
    round_id: str
    client_id: str
    label: str
    verdict: str
    attribution: dict[str, Any] | None = field(default=None, compare=False)

    @property
    def flagged(self) -> bool:
        return self.verdict in FLAGGED_VERDICTS

    @property
    def predicted(self) -> str:
        if not self.flagged:
            return "none"
        if self.attribution is None:
            raise ValueError(
                f"{self.variant}/{self.round_id}/{self.client_id} is {self.verdict} without an "
                "attribution block: score the run with attribution on"
            )
        payload = str(self.attribution["payload"])
        if payload not in PREDICTED_CLASSES:
            raise ValueError(f"unknown payload {payload!r}")
        return payload


def outcomes_of_round(
    variant: str,
    round_id: str,
    labels: dict[str, str],
    records: dict[str, dict[str, Any]],
) -> list[Outcome]:
    """Outcomes of one round from its labels and its latest audit records (client -> record)."""
    missing = sorted(set(labels) - set(records))
    if missing:
        raise ValueError(f"{variant}/{round_id}: no audit record for {missing}")
    out = []
    for cid in sorted(labels):
        label = true_class(labels[cid])
        if label not in TRUE_CLASSES:
            raise ValueError(f"unknown label {labels[cid]!r}")
        rec = records[cid]
        att = (rec.get("extra") or {}).get("attribution")
        out.append(Outcome(variant, round_id, cid, label, str(rec["verdict"]), att))
    return out


def true_groups(labels: dict[str, str]) -> dict[str, list[str]]:
    """Attacker -> its true colluding group (sorted); a lone attacker's group is itself."""
    labels = {c: true_class(lab) for c, lab in labels.items()}
    backdoor = sorted(c for c, lab in labels.items() if lab == "backdoor")
    out: dict[str, list[str]] = {}
    for cid, lab in labels.items():
        if lab == "honest":
            continue
        out[cid] = backdoor if lab == "backdoor" and len(backdoor) >= 2 else [cid]
    return out


def confusion(outcomes: Iterable[Outcome]) -> dict[str, dict[str, int]]:
    """true class -> predicted class -> count, with every row and column present."""
    m = {t: {p: 0 for p in PREDICTED_CLASSES} for t in TRUE_CLASSES}
    for o in outcomes:
        m[o.label][o.predicted] += 1
    return m


def class_metrics(m: dict[str, dict[str, int]]) -> dict[str, dict[str, Interval]]:
    """Per attack class: recall and precision of its payload, and flag recall (any flag)."""
    out: dict[str, dict[str, Interval]] = {}
    for attack, payload in ATTACK_TO_PAYLOAD.items():
        row = m[attack]
        n_true = sum(row.values())
        n_pred = sum(m[t][payload] for t in TRUE_CLASSES)
        out[attack] = {
            "recall": wilson(row[payload], n_true),
            "precision": wilson(row[payload], n_pred),
            "flag_recall": wilson(n_true - row["none"], n_true),
        }
    honest = m["honest"]
    n_h = sum(honest.values())
    out["honest"] = {"false_positive_rate": wilson(n_h - honest["none"], n_h)}
    return out


def coordination(
    outcomes: Iterable[Outcome], groups: dict[tuple[str, str], dict[str, list[str]]]
) -> dict[str, Interval]:
    """Ring-versus-lone accuracy and exact-group accuracy over flagged attackers.

    ``groups`` maps (variant, round_id) to ``true_groups`` of that round.
    """
    kind_ok = exact_ok = n = 0
    for o in outcomes:
        if o.label == "honest" or not o.flagged:
            continue
        _ = o.predicted  # raises when the attribution block is missing
        assert o.attribution is not None
        group = groups[(o.variant, o.round_id)][o.client_id]
        true_kind = "ring" if len(group) >= 2 else "lone"
        coord = o.attribution["coordination"]
        n += 1
        if coord["kind"] == true_kind:
            kind_ok += 1
            if true_kind == "lone" or coord.get("ring_id") == ring_id(group):
                exact_ok += 1
    return {"kind_accuracy": wilson(kind_ok, n), "group_exact": wilson(exact_ok, n)}


def time_to_first_flag(outcomes: Iterable[Outcome]) -> dict[str, Any]:
    """Rounds from an attacker's first attacked round to its first flag, per variant attacker."""
    by: dict[tuple[str, str], list[tuple[str, bool]]] = {}
    for o in outcomes:
        if o.label != "honest":
            by.setdefault((o.variant, o.client_id), []).append((o.round_id, o.flagged))
    delays: list[float] = []
    never = 0
    for seq in by.values():
        seq.sort()
        first = next((i for i, (_, f) in enumerate(seq) if f), None)
        if first is None:
            never += 1
        else:
            delays.append(float(first))
    return {
        "attackers": len(by),
        "never_flagged": never,
        "mean_rounds": bootstrap(delays),
        "median_rounds": float(np.median(delays)) if delays else float("nan"),
    }


def evaluate_attribution(
    outcomes: Sequence[Outcome], groups: dict[tuple[str, str], dict[str, list[str]]]
) -> dict[str, Any]:
    """The P2-05 summary: confusion matrix, per-class metrics, coordination, time to first flag."""
    m = confusion(outcomes)
    return {
        "n_client_rounds": len(outcomes),
        "confusion": m,
        "classes": class_metrics(m),
        "coordination": coordination(outcomes, groups),
        "time_to_first_flag": time_to_first_flag(outcomes),
    }
