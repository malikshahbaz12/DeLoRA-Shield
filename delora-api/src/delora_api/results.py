"""GET /results (IF-API-11): benchmark gates and chart series from I-12 evaluation outputs.

Only ``runs/<experiment>/results.json`` files are read (rows written by the experiment runner),
never figures. An experiment whose ``manifest.json`` says ``lab: true`` is skipped, so Detection
Lab runs never reach the Benchmarks page. Gate definitions live in ``experiments/gates.yaml``.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from delora_api.counted import counted
from delora_api.readers import UnreadableError, file_sha256, read_json, read_policy, read_yaml
from delora_api.schemas import (
    ComparisonCell,
    Gate,
    RateCount,
    Results,
    ResultSource,
    Series,
    SeriesPoint,
    Spread,
)
from delora_api.studio.compare import ARM_BY_ID, ARMS
from delora_common.policy import policy_hash

DETECTION_SERIES_EXPERIMENTS = ("e2_detection", "e2_holdout")
STAGE1_TIME_EXPERIMENTS = (
    "e1_null",
    "e2_detection",
    "e3_noniid",
    "sanity_untargeted",
    "e1_null_holdout",
    "e2_holdout",
    "e3_holdout",
    "e5_scaling",
)
VULNERABILITY_EXPERIMENT = "m2_vulnerability"
COMPARISON_EXPERIMENTS = ("p2_08_compare_backdoor", "p2_08_compare_untargeted")
_COUNTS = ("tp", "fp", "fn", "tn", "rejected")
#: metric -> (what the rate counts, the rest of what it is a rate of)
_PARTS = {"precision": ("tp", "fp"), "recall": ("tp", "fn"), "honest_fpr": ("fp", "tn")}


class _Runs:
    def __init__(self, runs_root: Path) -> None:
        self.root = runs_root

    def rows(self, experiment: str) -> tuple[list[dict[str, Any]], ResultSource] | None:
        """Result rows of a non-lab experiment, with their provenance."""
        exp = self.root / experiment
        if experiment.startswith(("_", ".")) or not exp.resolve().is_relative_to(self.root):
            return None
        manifest = exp / "manifest.json"
        try:
            meta = read_json(manifest)
            data = read_json(exp / "results.json")
        except UnreadableError:
            return None  # said in the log; the other experiments keep their numbers
        if isinstance(meta, dict) and meta.get("lab") is True:
            return None
        if not isinstance(data, list):
            return None
        return data, ResultSource(
            experiment=experiment,
            results_file=f"{experiment}/results.json",
            manifest_sha256=file_sha256(manifest) if manifest.is_file() else None,
        )


def _triggered_texts(runs: _Runs, experiment: str, rows: Iterable[dict[str, Any]]) -> int | None:
    """How many texts the attack success of an experiment was measured on, as its own config says.

    A test set can hold fewer than that. Then the rates are not whole counts of it, and nobody
    knows the sample: None."""
    try:
        manifest: Any = read_json(runs.root / experiment / "manifest.json")
        n = manifest["config"]["simulation"]["eval_trigger_samples"]
    except (UnreadableError, KeyError, TypeError):
        return None
    if type(n) is not int or n < 1:
        return None
    hits = [asr * n for r in rows if (asr := _finite(r.get("asr"))) is not None]
    return n if all(math.isclose(k, round(k), abs_tol=1e-6) for k in hits) else None


def _finite(v: Any) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _ratio(num: int, den: int) -> float | None:
    return num / den if den else None


def _confusion(rows: Iterable[dict[str, Any]]) -> dict[str, int]:
    c = dict.fromkeys(_COUNTS, 0)
    for r in rows:
        for k in _COUNTS:
            c[k] += int(r.get(k, 0) or 0)
    return c


def _pooled_count(rows: Iterable[dict[str, Any]], metric: str) -> RateCount | None:
    """The count behind ``pooled(rows)[metric]``; F1 is not a count of anything."""
    if metric not in _PARTS:
        return None
    c, (hit, miss) = _confusion(rows), _PARTS[metric]
    return counted(c[hit], c[hit] + c[miss])


def pooled(rows: Iterable[dict[str, Any]]) -> dict[str, float | None]:
    """Precision, recall, F1 and honest FPR from summed confusion counts."""
    c = _confusion(rows)
    p = _ratio(c["tp"], c["tp"] + c["fp"])
    rec = _ratio(c["tp"], c["tp"] + c["fn"])
    f1 = 2 * p * rec / (p + rec) if p is not None and rec is not None and (p + rec) else None
    return {
        "precision": p,
        "recall": rec,
        "f1": f1,
        "honest_fpr": _ratio(c["fp"], c["fp"] + c["tn"]),
    }


def _primary(rows: list[dict[str, Any]], phash: str) -> list[dict[str, Any]]:
    return [r for r in rows if r.get("policy_hash") == phash]


def _n_clients(r: dict[str, Any]) -> int:
    return sum(int(r.get(k, 0) or 0) for k in _COUNTS)


# ---------------------------------------------------------------- gates


def _status(measured: float | None, target: float, cmp: str) -> str:
    if measured is None:
        return "not_measured"
    ok = {
        "lt": measured < target,
        "le": measured <= target,
        "gt": measured > target,
        "ge": measured >= target,
    }[cmp]
    return "pass" if ok else "missed"


@dataclass(frozen=True)
class _Measured:
    value: float | None = None
    source: ResultSource | None = None
    count: RateCount | None = None
    rounds: int | None = None
    ratio: float | None = None


def _measure(spec: dict[str, Any], runs: _Runs, phash: str) -> _Measured:
    kind = spec.get("kind")
    if kind == "stage1_time":
        best: tuple[float, ResultSource] | None = None
        timed = 0
        for exp in spec.get("experiments", []):
            got = runs.rows(exp)
            if not got:
                continue
            rows, src = got
            for r in _primary(rows, phash):
                t = _finite(r.get("stage1_seconds"))
                timed += t is not None
                if t is not None and (best is None or t > best[0]):
                    best = (t, src.model_copy(update={"run": r.get("variant")}))
        return _Measured(best[0], best[1], rounds=timed) if best else _Measured()
    if kind == "detection":
        got = runs.rows(str(spec.get("experiment")))
        if not got:
            return _Measured()
        rows, src = got
        prim = _primary(rows, phash)
        if not prim:
            return _Measured(source=src)
        metric = str(spec.get("metric"))
        if spec.get("aggregate") == "min_over_ratio":
            by_ratio: dict[float, list[dict[str, Any]]] = defaultdict(list)
            for r in prim:
                by_ratio[float(r["ratio"])].append(r)
            values = {ratio: pooled(rs)[metric] for ratio, rs in by_ratio.items()}
            known = {ratio: v for ratio, v in values.items() if v is not None}
            if not known or len(known) != len(values):
                return _Measured(source=src)
            worst = min(known, key=lambda ratio: (known[ratio], ratio))
            prim = by_ratio[worst]
            return _Measured(
                known[worst], src, _pooled_count(prim, metric), rounds=len(prim), ratio=worst
            )
        return _Measured(pooled(prim)[metric], src, _pooled_count(prim, metric), rounds=len(prim))
    if kind == "vulnerability":
        got = runs.rows(str(spec.get("experiment")))
        if not got:
            return _Measured()
        rows, src = got
        sel = [
            r
            for r in rows
            if r.get("aggregator") == spec.get("aggregator")
            and math.isclose(float(r.get("ratio", -1)), float(spec["ratio"]))
        ]
        if not sel:
            return _Measured(source=src)
        metric = str(spec.get("metric"))
        value = _finite(max(sel, key=lambda r: int(r["round"])).get(metric))
        n = _triggered_texts(runs, src.experiment, rows) if metric == "asr" else None
        count = None if value is None or n is None else counted(round(value * n), n)
        return _Measured(value, src, count, ratio=float(spec["ratio"]))
    return _Measured()  # kind none: not measured by any run


def gates(gates_file: Path, policies_root: Path, runs: _Runs) -> list[Gate]:
    doc = read_yaml(gates_file)
    if not doc:
        return []
    phash = policy_hash(read_policy(policies_root / str(doc.get("policy", "default.yaml"))))
    out = []
    for g in doc.get("gates", []):
        spec = g.get("measure", {})
        m = _measure(spec, runs, phash)
        target = float(g["target"])
        out.append(
            Gate(
                id=g["id"],
                name=g["name"],
                target=target,
                unit=g["unit"],
                comparison=g["comparison"],
                measured=m.value,
                status=_status(m.value, target, g["comparison"]),  # type: ignore[arg-type]
                target_origin=g["target_origin"],
                metric="stage1_seconds"
                if spec.get("kind") == "stage1_time"
                else spec.get("metric"),
                count=m.count,
                rounds=m.rounds,
                ratio=m.ratio,
                source=m.source,
            )
        )
    return out


# ---------------------------------------------------------------- series


def _detection_series(runs: _Runs, phash: str) -> list[Series]:
    out = []
    for exp in DETECTION_SERIES_EXPERIMENTS:
        got = runs.rows(exp)
        if not got:
            continue
        rows, src = got
        by_ratio: dict[float, list[dict[str, Any]]] = defaultdict(list)
        for r in _primary(rows, phash):
            by_ratio[float(r["ratio"])].append(r)
        if not by_ratio:
            continue
        for metric, label in (
            ("precision", "Precision"),
            ("recall", "Recall"),
            ("honest_fpr", "Honest FPR"),
        ):
            out.append(
                Series(
                    id=f"{exp}:{metric}",
                    label=label,
                    group=exp,
                    x_label="Attacker ratio",
                    y_label=label,
                    x_unit="ratio",
                    y_unit="ratio",
                    points=[
                        SeriesPoint(
                            x=x,
                            y=pooled(by_ratio[x])[metric],
                            count=_pooled_count(by_ratio[x], metric),
                        )
                        for x in sorted(by_ratio)
                    ],
                    source=src,
                )
            )
    return out


def _vulnerability_series(runs: _Runs) -> list[Series]:
    got = runs.rows(VULNERABILITY_EXPERIMENT)
    if not got:
        return []
    rows, src = got
    groups: dict[tuple[str, float], list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        groups[(str(r["aggregator"]), float(r["ratio"]))].append(r)
    out = []
    for metric, label in (("asr", "ASR"), ("cta", "CTA")):
        for (agg, ratio), rs in sorted(groups.items()):
            rs = sorted(rs, key=lambda r: int(r["round"]))
            out.append(
                Series(
                    id=f"{VULNERABILITY_EXPERIMENT}:{metric}:{agg}:{ratio:g}",
                    label=f"{ratio:.0%} Sybils",
                    group=agg,
                    x_label="Round",
                    y_label=label,
                    x_unit="round",
                    y_unit="ratio",
                    points=[
                        SeriesPoint(x=int(r["round"]), y=_finite(r.get(metric)), count=None)
                        for r in rs
                    ],
                    source=src,
                )
            )
    return out


def _stage1_time_series(runs: _Runs, phash: str) -> list[Series]:
    out = []
    for exp in STAGE1_TIME_EXPERIMENTS:
        got = runs.rows(exp)
        if not got:
            continue
        rows, src = got
        by_n: dict[int, list[float]] = defaultdict(list)
        for r in _primary(rows, phash):
            t = _finite(r.get("stage1_seconds"))
            n = int(r.get("n_clients") or _n_clients(r))
            if t is not None and n:
                by_n[n].append(t)
        if by_n:
            out.append(
                Series(
                    id=f"{exp}:stage1_seconds_max",
                    label=exp,
                    group="stage1_time",
                    x_label="Clients per round",
                    y_label="Stage 1 time (max per client count)",
                    x_unit="clients",
                    y_unit="s",
                    points=[SeriesPoint(x=n, y=max(by_n[n]), count=None) for n in sorted(by_n)],
                    source=src,
                )
            )
    return out


def _spread(rows: Iterable[dict[str, Any]], key: str) -> Spread | None:
    """None unless every round measured it: a mean over some of the seeds would mislead."""
    values = [_finite(r.get(key)) for r in rows]
    known = [v for v in values if v is not None]
    if not known or len(known) != len(values):
        return None
    return Spread(mean=sum(known) / len(known), low=min(known), high=max(known))


def _left_out(rows: list[dict[str, Any]], role: str) -> RateCount | None:
    """How many attackers, or honest clients, a method left out of the merge, over a cell's
    rounds. None for a method that leaves nobody out, and where a round did not record it."""
    k = n = 0
    for r in rows:
        out, clients, attackers = (
            r.get(f"excluded_{role}"),
            r.get("n_clients"),
            r.get("n_attackers"),
        )
        if out is None or clients is None or attackers is None:
            return None
        k += int(out)
        n += int(attackers) if role == "attackers" else int(clients) - int(attackers)
    return counted(k, n)


def _comparisons(runs: _Runs) -> list[ComparisonCell]:
    order = {a.id: i for i, a in enumerate(ARMS)}
    out = []
    for exp in COMPARISON_EXPERIMENTS:
        got = runs.rows(exp)
        if not got:
            continue
        rows, src = got
        cells: dict[tuple[str, float, str], list[dict[str, Any]]] = defaultdict(list)
        for r in rows:
            if r.get("arm") in ARM_BY_ID:
                cells[(str(r["attack"]), float(r["ratio"]), str(r["arm"]))].append(r)
        for (attack, ratio, arm), rs in sorted(
            cells.items(), key=lambda kv: (kv[0][0], order[kv[0][2]], kv[0][1])
        ):
            out.append(
                ComparisonCell(
                    attack=attack,
                    ratio=ratio,
                    arm=arm,
                    label=ARM_BY_ID[arm].label,
                    firewall=ARM_BY_ID[arm].firewall,
                    rounds=len(rs),
                    asr=_spread(rs, "asr"),
                    cta=_spread(rs, "cta"),
                    recall=_spread(rs, "recall"),
                    honest_fpr=_spread(rs, "fpr"),
                    recall_count=_left_out(rs, "attackers"),
                    honest_fpr_count=_left_out(rs, "honest"),
                    source=src,
                )
            )
    return out


def results(runs_root: Path, policies_root: Path, gates_file: Path) -> Results:
    runs = _Runs(runs_root)
    doc_policy = str((read_yaml(gates_file) or {}).get("policy", "default.yaml"))
    policy = read_policy(policies_root / doc_policy)
    phash = policy_hash(policy)
    return Results(
        policy_version=policy.version,
        gates=gates(gates_file, policies_root, runs),
        series=[
            *_detection_series(runs, phash),
            *_vulnerability_series(runs),
            *_stage1_time_series(runs, phash),
        ],
        comparisons=_comparisons(runs),
    )
