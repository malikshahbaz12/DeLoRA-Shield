"""Detection metrics (I-12). THE ONLY engine module allowed to read ground truth (ADR-006).

Positive class = attacker. Predicted positive = QUARANTINE or BLOCK. REJECT (Stage 0) is
counted separately. Metrics per round and pooled over rounds:
precision, recall, F1, honest false-positive rate (FPR), FPR on the most skewed quartile of
honest clients, round trigger rate and Stage 1 time.
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import numpy as np

from delora_engine.audit.log import AuditLog

LABELS_DIR = "_labels"
FLAGGED = {"QUARANTINE", "BLOCK"}


def load_labels(exp_dir: str | Path) -> dict[str, dict[str, Any]]:
    """round_id -> labels document written by the simulator."""
    d = Path(exp_dir) / LABELS_DIR
    return {p.stem: json.loads(p.read_text()) for p in sorted(d.glob("*.json"))}


def latest_records(
    audit_path: str | Path,
    *,
    run_tag: str | None = None,
    policy_hash: str | None = None,
    cut_off: bool = False,
) -> dict[str, dict[str, dict[str, Any]]]:
    """round_id -> client_id -> last matching audit record. ``cut_off``: see ``AuditLog.read``."""
    out: dict[str, dict[str, dict[str, Any]]] = {}
    for rec in AuditLog(audit_path).read(cut_off=cut_off):
        if run_tag is not None and rec.get("run_tag") != run_tag:
            continue
        if policy_hash is not None and rec.get("policy_hash") != policy_hash:
            continue
        out.setdefault(rec["round_id"], {})[rec["client_id"]] = rec
    return out


def _safe(num: float, den: float) -> float:
    return num / den if den else float("nan")


def _counts(
    recs: dict[str, dict[str, Any]], labels: dict[str, str], skew: dict[str, float]
) -> dict[str, Any]:
    tp = fp = fn = tn = rejected = 0
    honest = [c for c, lab in labels.items() if lab == "honest"]
    q = np.quantile([skew[c] for c in honest], 0.75) if honest and skew else math.inf
    skewed = {c for c in honest if skew.get(c, -math.inf) >= q}
    fp_skewed = 0
    for cid, lab in labels.items():
        rec = recs.get(cid)
        verdict = rec["verdict"] if rec else "MISSING"
        if verdict == "REJECT":
            rejected += 1
            continue
        flagged = verdict in FLAGGED
        attacker = lab != "honest"
        if attacker and flagged:
            tp += 1
        elif attacker:
            fn += 1
        elif flagged:
            fp += 1
            fp_skewed += cid in skewed
        else:
            tn += 1
    any_rec = next(iter(recs.values()), {})
    extra = any_rec.get("extra", {})
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "rejected": rejected,
        "n_skewed_honest": len(skewed),
        "fp_skewed": fp_skewed,
        "triggered": bool(extra.get("triggered", False)),
        "spectral_ratio": extra.get("spectral_ratio"),
        "stage1_seconds": extra.get("stage1_seconds"),
    }


def _metrics(c: dict[str, Any]) -> dict[str, Any]:
    p = _safe(c["tp"], c["tp"] + c["fp"])
    r = _safe(c["tp"], c["tp"] + c["fn"])
    f1 = _safe(2 * p * r, p + r) if not (math.isnan(p) or math.isnan(r)) else float("nan")
    return {
        **c,
        "precision": p,
        "recall": r,
        "f1": f1,
        "honest_fpr": _safe(c["fp"], c["fp"] + c["tn"]),
        "skewed_honest_fpr": _safe(c["fp_skewed"], c["n_skewed_honest"]),
    }


def rejected_without_label(
    exp_dir: str | Path, *, audit_path: str | Path | None = None, run_tag: str | None = None
) -> list[str]:
    """Clients that Stage 0 rejected and that the simulator never labelled, sorted.

    The metrics count labelled clients only. A file that somebody else put into the round has no
    label, so it is in none of their numbers and is named here instead.
    """
    exp = Path(exp_dir)
    labels = load_labels(exp)
    recs = latest_records(audit_path or exp / "audit.jsonl", run_tag=run_tag)
    return sorted(
        {
            cid
            for rid, clients in recs.items()
            for cid, rec in clients.items()
            if rec["verdict"] == "REJECT" and cid not in labels.get(rid, {}).get("labels", {})
        }
    )


def auroc(scores: dict[str, float], labels: dict[str, str]) -> float:
    """Threshold-free ranking quality: P(random attacker scores above random honest client).

    Ties count one half (Mann-Whitney U / (n_pos * n_neg)). NaN when a class is empty.
    """
    pos = [scores[c] for c, lab in labels.items() if lab != "honest" and c in scores]
    neg = [scores[c] for c, lab in labels.items() if lab == "honest" and c in scores]
    if not pos or not neg:
        return float("nan")
    p, n = np.asarray(pos)[:, None], np.asarray(neg)[None, :]
    return float(((p > n).sum() + 0.5 * (p == n).sum()) / (p.size * n.size))


def stage1_auroc(report_path: str | Path, labels: dict[str, str], key: str = "combined") -> float:
    """AUROC of one Stage 1 per-client score (from a stage1_report.json) against labels."""
    rep = json.loads(Path(report_path).read_text())
    return auroc({c: float(v) for c, v in rep.get(key, {}).items()}, labels)


def evaluate_experiment(
    exp_dir: str | Path,
    *,
    audit_path: str | Path | None = None,
    run_tag: str | None = None,
    policy_hash: str | None = None,
    rounds: Iterable[str] | None = None,
    cut_off: bool = False,
) -> dict[str, Any]:
    """Per-round and pooled detection metrics for one experiment folder. ``cut_off``: see
    ``AuditLog.read``."""
    exp = Path(exp_dir)
    labels = load_labels(exp)
    recs = latest_records(
        audit_path or exp / "audit.jsonl",
        run_tag=run_tag,
        policy_hash=policy_hash,
        cut_off=cut_off,
    )
    wanted = set(rounds) if rounds is not None else set(labels)
    per_round: dict[str, Any] = {}
    keys = ("tp", "fp", "fn", "tn", "rejected", "n_skewed_honest", "fp_skewed")
    pooled = dict.fromkeys(keys, 0)
    times: list[float] = []
    triggered = 0
    for rid in sorted(wanted & set(recs)):
        doc = labels[rid]
        c = _counts(recs[rid], doc["labels"], doc.get("client_skew", {}))
        per_round[rid] = _metrics(c)
        for k in keys:
            pooled[k] += c[k]
        triggered += c["triggered"]
        if c["stage1_seconds"] is not None:
            times.append(float(c["stage1_seconds"]))
    n_rounds = len(per_round)
    overall = _metrics(
        {**pooled, "triggered": None, "spectral_ratio": None, "stage1_seconds": None}
    )
    overall.update(
        {
            "rounds": n_rounds,
            "round_trigger_rate": _safe(triggered, n_rounds),
            "stage1_seconds_mean": float(np.mean(times)) if times else float("nan"),
            "stage1_seconds_max": float(np.max(times)) if times else float("nan"),
        }
    )
    return {"per_round": per_round, "overall": overall}
