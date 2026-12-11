"""Result figures (static PNG for docs/results and the thesis).

Colour follows the DeLoRA figure palette: categorical slots in fixed order (blue, orange,
aqua, yellow), honest = slot 1, attacker = slot 2. Verdicts are encoded by marker SHAPE as
well as label so identity never depends on colour alone. Thin 2px lines, recessive grid,
one y-axis per chart.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap

SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600"]
TEXT = "#191919"
TEXT_2 = "#666666"
GRID = "#e6e6e6"
SEQ_BLUE = LinearSegmentedColormap.from_list(
    "delora_blue", ["#cce3fd", "#84b9f3", "#338ced", "#1b64be", "#0e3d7e"]
)
MARKER = {"ALLOW": "o", "QUARANTINE": "X", "BLOCK": "s", "REJECT": "^"}


def _style(ax: Any, title: str, xlabel: str, ylabel: str) -> None:
    ax.set_title(title, fontsize=10, color=TEXT, loc="left")
    ax.set_xlabel(xlabel, fontsize=9, color=TEXT_2)
    ax.set_ylabel(ylabel, fontsize=9, color=TEXT_2)
    ax.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#bdbdbd")
    ax.tick_params(colors=TEXT_2, labelsize=8)


def _save(fig: Any, path: str | Path) -> Path:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(out, dpi=150, facecolor="white")
    plt.close(fig)
    return out


def scree_plot(report: Mapping[str, Any], path: str | Path, title: str) -> Path:
    """Eigenvalue share per component, with the tau_ratio threshold and MP reference."""
    ev = report["eigenvalues"]
    total = sum(ev) or 1.0
    share = [v / total for v in ev]
    fig, ax = plt.subplots(figsize=(5.2, 3.2))
    xs = list(range(1, len(share) + 1))
    ax.bar(xs, share, color=SERIES[0], width=0.6)
    tau = report.get("thresholds", {}).get("tau_ratio")
    if tau is not None:
        ax.axhline(tau, color=TEXT, linewidth=1, linestyle="--")
        ax.annotate(
            f"tau_ratio {tau:.3f}",
            (len(xs), tau),
            xytext=(0, 3),
            textcoords="offset points",
            ha="right",
            fontsize=8,
            color=TEXT,
        )
    ax.axhline(report["mp_ratio_edge"], color=TEXT_2, linewidth=1, linestyle=":")
    ax.annotate(
        "MP edge (iid reference)",
        (len(xs), report["mp_ratio_edge"]),
        xytext=(0, 3),
        textcoords="offset points",
        ha="right",
        fontsize=8,
        color=TEXT_2,
    )
    _style(ax, title, "component", "share of spectrum (lambda / sum)")
    return _save(fig, path)


def pca_scatter(
    report: Mapping[str, Any],
    labels: Mapping[str, str],
    verdicts: Mapping[str, str],
    path: str | Path,
    title: str,
    coords: str = "pca2",
) -> Path:
    """Clients in the top-2 eigen-coordinates: colour = ground truth, marker = verdict.

    ``coords`` = ``pca2`` (centred spectrum) or ``pca2_projected`` (after removing the
    label-skew subspace, decision rule v2).
    """
    fig, ax = plt.subplots(figsize=(5.2, 3.8))
    seen: set[tuple[str, str]] = set()
    for cid, (x, y) in report[coords].items():
        truth = "honest" if labels.get(cid, "honest") == "honest" else "attacker"
        v = verdicts.get(cid, "ALLOW")
        key = (truth, v)
        ax.scatter(
            x,
            y,
            s=70,
            marker=MARKER.get(v, "o"),
            color=SERIES[0] if truth == "honest" else SERIES[1],
            edgecolor="white",
            linewidth=1.5,
            label=f"{truth} / {v}" if key not in seen else None,
            zorder=3,
        )
        seen.add(key)
    ax.legend(fontsize=8, frameon=False, loc="best")
    if coords == "pca2_projected":
        _style(ax, title, "PC1 (label-skew-projected Gram)", "PC2")
    else:
        _style(ax, title, "PC1 (centred Gram)", "PC2")
    return _save(fig, path)


def line_chart(
    series: Mapping[str, tuple[Sequence[float], Sequence[float]]],
    path: str | Path,
    *,
    title: str,
    xlabel: str,
    ylabel: str,
    ylim: tuple[float, float] | None = (0.0, 1.0),
    dashed: Sequence[str] = (),
) -> Path:
    """Up to four named series, fixed slot order, legend + direct end labels.

    End labels are drawn only where they sit apart (at least 6% of the y-range from every other
    end point); colliding series are identified by the legend alone. Series named in ``dashed``
    are drawn dashed so a line lying on top of another stays visible.
    """
    if len(series) > len(SERIES):
        raise ValueError(f"at most {len(SERIES)} series per chart; facet instead")
    fig, ax = plt.subplots(figsize=(5.2, 3.4))
    ends = {n: float(ys[-1]) for n, (xs, ys) in series.items() if len(xs)}
    lo, hi = ylim if ylim else (min(ends.values(), default=0.0), max(ends.values(), default=1.0))
    gap = 0.06 * max(hi - lo, 1e-9)
    for color, (name, (xs, ys)) in zip(SERIES, series.items(), strict=False):
        ax.plot(
            xs,
            ys,
            color=color,
            linewidth=2,
            marker="o",
            markersize=5,
            label=name,
            linestyle="--" if name in dashed else "-",
        )
        clash = any(abs(ends[name] - v) < gap for o, v in ends.items() if o != name)
        if len(xs) and not clash:
            ax.annotate(
                name,
                (xs[-1], ys[-1]),
                xytext=(4, 0),
                textcoords="offset points",
                fontsize=8,
                color=TEXT,
                va="center",
            )
    if ylim:
        ax.set_ylim(*ylim)
    ax.legend(fontsize=8, frameon=False, loc="best")
    _style(ax, title, xlabel, ylabel)
    return _save(fig, path)
