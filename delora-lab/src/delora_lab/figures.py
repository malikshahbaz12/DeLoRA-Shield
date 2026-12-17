"""Figures for an experiment's rows (scree, PCA scatter, metrics vs ratio, V-1 curves)."""

from __future__ import annotations

import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any

from delora_common.config import ExperimentConfig
from delora_engine.evaluation import plots


def _labels_for(round_dir: Path) -> dict[str, str]:
    p = round_dir.parent / "_labels" / f"{round_dir.name}.json"
    return json.loads(p.read_text())["labels"] if p.exists() else {}


def preferred_engine(rows: list[dict[str, Any]]) -> str | None:
    """The engine whose verdicts the figures show: decision rule v2 if scored, else the first."""
    engines = [r["engine"] for r in rows]
    v2 = [e for e in engines if str(e).startswith("v2")]
    return v2[0] if v2 else (engines[0] if engines else None)


def _mean(rs: list[dict[str, Any]], key: str) -> float:
    v = [float(r[key]) for r in rs if r.get(key) is not None]
    v = [a for a in v if not math.isnan(a)]
    return sum(v) / len(v) if v else float("nan")


def _rate(rs: list[dict[str, Any]], metric: str) -> float:
    tp, fp, fn, tn = (sum(r[k] for r in rs) for k in ("tp", "fp", "fn", "tn"))
    if metric == "recall":
        return tp / (tp + fn) if tp + fn else float("nan")
    if metric == "precision":
        return tp / (tp + fp) if tp + fp else float("nan")
    return fp / (fp + tn) if fp + tn else float("nan")


def detection_figures(
    cfg: ExperimentConfig, rows: list[dict[str, Any]], fig_dir: Path
) -> list[Path]:
    out: list[Path] = []
    engine = preferred_engine(rows)
    # one scree + PCA per (attack, ratio, alpha) at the smallest seed, preferred engine only
    picked: dict[tuple[Any, ...], dict[str, Any]] = {}
    for r in rows:
        if r["engine"] != engine:
            continue
        key = (r["attack"], r["ratio"], r["alpha"])
        if key not in picked or r["seed"] < picked[key]["seed"]:
            picked[key] = r
    for (attack, ratio, alpha), r in sorted(picked.items()):
        if not r.get("report_dir"):
            continue
        rep_path = Path(r["report_dir"]) / "stage1_report.json"
        if not rep_path.exists():
            continue
        rep = json.loads(rep_path.read_text())
        verdicts = {
            v["client_id"]: v["verdict"]
            for v in json.loads((Path(r["report_dir"]) / "verdicts.json").read_text())
        }
        labels = _labels_for(Path(r["round_dir"]))
        stem = f"{cfg.name}_{attack}_r{ratio:g}_a{alpha:g}"
        title = f"{attack}, {ratio:.0%} attackers, alpha {alpha:g}"
        out.append(plots.scree_plot(rep, fig_dir / f"{stem}_scree.png", f"Spectrum: {title}"))
        out.append(
            plots.pca_scatter(
                rep, labels, verdicts, fig_dir / f"{stem}_pca.png", f"Clients: {title}"
            )
        )
        if rep.get("pca2_projected"):
            out.append(
                plots.pca_scatter(
                    rep,
                    labels,
                    verdicts,
                    fig_dir / f"{stem}_pca_projected.png",
                    f"Projected: {title}",
                    coords="pca2_projected",
                )
            )
    # per attack: recall of every engine vs ratio, and score AUROC vs ratio
    by_attack: dict[str, dict[str, dict[float, list[dict[str, Any]]]]] = defaultdict(
        lambda: defaultdict(lambda: defaultdict(list))
    )
    for r in rows:
        if r["ratio"] > 0:
            by_attack[r["attack"]][r["engine"]][r["ratio"]].append(r)
    for attack, by_engine in by_attack.items():
        xs = sorted({x for e in by_engine.values() for x in e})
        if len(xs) < 2:
            continue
        series: dict[str, tuple[list[float], list[float]]] = {}
        for eng in sorted(by_engine)[:3]:
            series[f"recall {eng}"] = (xs, [_rate(by_engine[eng][x], "recall") for x in xs])
        if engine in by_engine:
            series[f"honest FPR {engine}"] = (
                xs,
                [_rate(by_engine[engine][x], "fpr") for x in xs],
            )
        out.append(
            plots.line_chart(
                series,
                fig_dir / f"{cfg.name}_{attack}_metrics_vs_ratio.png",
                title=f"Detection by attacker ratio ({attack})",
                xlabel="attacker ratio",
                ylabel="rate (pooled over seeds)",
                ylim=(-0.02, 1.05),
                dashed=[k for k in series if k.startswith("honest FPR")],
            )
        )
        rs_pref = by_engine.get(engine or "", {})
        keys = [
            ("peer", "v1 peer"),
            ("spectral", "v1 spectral"),
            ("combined", "v1 combined"),
            ("projected_peer", "v2 projected peer"),
        ]
        auc_series = {
            label: (xs, [_mean(rs_pref.get(x, []), f"auroc_{k}") for x in xs])
            for k, label in keys
            if any(not math.isnan(_mean(rs_pref.get(x, []), f"auroc_{k}")) for x in xs)
        }
        if auc_series:
            out.append(
                plots.line_chart(
                    auc_series,
                    fig_dir / f"{cfg.name}_{attack}_auroc_vs_ratio.png",
                    title=f"Stage 1 score AUROC by attacker ratio ({attack})",
                    xlabel="attacker ratio",
                    ylabel="AUROC, seed mean (0.5 = chance)",
                    ylim=(-0.02, 1.05),
                )
            )
    return out


def vulnerability_figures(
    cfg: ExperimentConfig, rows: list[dict[str, Any]], fig_dir: Path
) -> list[Path]:
    out: list[Path] = []
    for agg in sorted({r["aggregator"] for r in rows}):
        for metric, label in (("asr", "attack success rate"), ("cta", "clean test accuracy")):
            series: dict[str, tuple[list[float], list[float]]] = {}
            for ratio in sorted({r["ratio"] for r in rows if r["aggregator"] == agg}):
                rs = sorted(
                    (r for r in rows if r["aggregator"] == agg and r["ratio"] == ratio),
                    key=lambda r: r["round"],
                )
                series[f"{ratio:.0%} Sybils"] = ([r["round"] for r in rs], [r[metric] for r in rs])
            out.append(
                plots.line_chart(
                    series,
                    fig_dir / f"{cfg.name}_{agg}_{metric}.png",
                    title=f"{agg}: {label} by round",
                    xlabel="round",
                    ylabel=metric.upper(),
                )
            )
    return out


def experiment_figures(
    cfg: ExperimentConfig, rows: list[dict[str, Any]], fig_dir: Path
) -> list[Path]:
    """Dispatch on the experiment mode."""
    if not rows:
        return []
    if cfg.sweep.mode == "vulnerability":
        return vulnerability_figures(cfg, rows, fig_dir)
    if cfg.sweep.mode == "comparison":
        return []  # tables only, rendered by the report generator (P2-08)
    return detection_figures(cfg, rows, fig_dir)
