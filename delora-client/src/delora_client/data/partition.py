"""Dirichlet Non-IID partitioner (FR-3, I-06).

For each class, client shares are drawn from Dir(alpha) and that class's indices are split
accordingly. Lower alpha -> more label skew. Deterministic for a given seed.

CLI (writes heatmaps + JSON report for several alphas):
    python -m delora_client.data.partition --alphas 0.1 0.5 1.0 --out docs/results/figures
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt

IntArray = npt.NDArray[np.int64]


class PartitionError(RuntimeError):
    """Raised when no valid partition is found within the resampling budget."""


def dirichlet_partition(
    labels: npt.ArrayLike,
    n_clients: int,
    alpha: float,
    seed: int,
    min_samples: int = 1,
    max_attempts: int = 10000,
) -> list[IntArray]:
    """Split sample indices across ``n_clients`` with Dirichlet(alpha) label skew.

    Args:
        labels: shape (n,) integer class labels of the pool.
        n_clients: number of clients.
        alpha: Dirichlet concentration (> 0).
        seed: RNG seed; the same seed always yields the same partition.
        min_samples: every client must receive at least this many samples; otherwise the
            whole draw is resampled (up to ``max_attempts`` times). With 4 classes, 20 clients
            and alpha 0.1 this takes up to a few hundred redraws on an 8,000-sample pool.
            Conditioning on the minimum slightly favours less-skewed draws, so the reported
            skew is the *measured* JS distance, not the nominal alpha.

    Returns:
        ``n_clients`` sorted, pairwise-disjoint index arrays that together cover the pool.
    """
    y = np.asarray(labels)
    if alpha <= 0:
        raise ValueError(f"alpha must be > 0, got {alpha}")
    if n_clients < 1:
        raise ValueError("n_clients must be >= 1")
    if min_samples * n_clients > len(y):
        raise PartitionError(
            f"pool of {len(y)} cannot give {n_clients} clients >= {min_samples} samples each"
        )
    rng = np.random.default_rng(seed)
    classes = np.unique(y)
    for _ in range(max_attempts):
        buckets: list[list[int]] = [[] for _ in range(n_clients)]
        for c in classes:
            idx = np.flatnonzero(y == c)
            rng.shuffle(idx)
            props = rng.dirichlet(np.full(n_clients, alpha))
            cuts = (np.cumsum(props) * len(idx)).astype(int)[:-1]
            for i, part in enumerate(np.split(idx, cuts)):
                buckets[i].extend(part.tolist())
        if min(len(b) for b in buckets) >= min_samples:
            return [np.sort(np.asarray(b, dtype=np.int64)) for b in buckets]
    raise PartitionError(
        f"no partition with min_samples={min_samples} after {max_attempts} attempts "
        f"(alpha={alpha}, n_clients={n_clients}); lower min_samples or raise pool_size"
    )


def cap_partitions(parts: list[IntArray], max_samples: int, seed: int) -> list[IntArray]:
    """Deterministically subsample each client to at most ``max_samples`` (keeps class mix)."""
    rng = np.random.default_rng(seed)
    out: list[IntArray] = []
    for p in parts:
        if len(p) > max_samples:
            out.append(np.sort(rng.choice(p, size=max_samples, replace=False)))
        else:
            out.append(p.copy())
    return out


def js_distance(p: npt.NDArray[np.float64], q: npt.NDArray[np.float64]) -> float:
    """Jensen-Shannon distance (base 2, in [0, 1]) between two distributions."""
    p = p / p.sum()
    q = q / q.sum()
    m = 0.5 * (p + q)

    def _kl(a: npt.NDArray[np.float64], b: npt.NDArray[np.float64]) -> float:
        mask = a > 0
        return float(np.sum(a[mask] * np.log2(a[mask] / b[mask])))

    return float(np.sqrt(max(0.0, 0.5 * _kl(p, m) + 0.5 * _kl(q, m))))


def partition_report(
    labels: npt.ArrayLike, parts: list[IntArray], n_classes: int
) -> dict[str, Any]:
    """Per-client class histogram, sizes and skew (mean JS distance to the global mix)."""
    y = np.asarray(labels)
    hist = np.stack([np.bincount(y[p], minlength=n_classes) for p in parts]).astype(np.int64)
    global_dist = np.bincount(y, minlength=n_classes).astype(np.float64)
    js = [js_distance(h.astype(np.float64) + 1e-12, global_dist) for h in hist]
    return {
        "n_clients": len(parts),
        "sizes": hist.sum(axis=1).tolist(),
        "histogram": hist.tolist(),
        "js_per_client": js,
        "mean_js": float(np.mean(js)),
    }


def plot_heatmap(
    report: dict[str, Any], path: str | Path, title: str, class_names: list[str]
) -> Path:
    """Save a client x class heatmap of sample counts."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    hist = np.asarray(report["histogram"])
    fig, ax = plt.subplots(figsize=(5.5, 0.28 * len(hist) + 1.6))
    im = ax.imshow(hist, aspect="auto", cmap="Blues")
    ax.set_xticks(range(len(class_names)), class_names)
    ax.set_yticks(range(len(hist)), [f"client-{i:02d}" for i in range(len(hist))], fontsize=7)
    ax.set_title(f"{title}  (mean JS = {report['mean_js']:.3f})", fontsize=10)
    fig.colorbar(im, ax=ax, label="samples")
    fig.tight_layout()
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=130)
    plt.close(fig)
    return out


def main(argv: list[str] | None = None) -> None:
    """Generate the I-06 heatmaps for several alphas from the real AG News training labels."""
    from delora_common.textdata import AG_NEWS_LABELS, load_text_classification, sample_indices

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--alphas", type=float, nargs="+", default=[0.1, 0.5, 1.0])
    ap.add_argument("--n-clients", type=int, default=20)
    ap.add_argument("--pool-size", type=int, default=8000)
    ap.add_argument("--min-samples", type=int, default=20)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--dataset", default="fancyzhx/ag_news")
    ap.add_argument("--out", default="docs/results/figures")
    args = ap.parse_args(argv)

    train = load_text_classification(args.dataset, "train")
    pool = sample_indices(len(train), args.pool_size, args.seed)
    labels = train.labels[pool]
    summary: dict[str, Any] = {}
    for alpha in args.alphas:
        parts = dirichlet_partition(labels, args.n_clients, alpha, args.seed, args.min_samples)
        rep = partition_report(labels, parts, len(AG_NEWS_LABELS))
        plot_heatmap(
            rep,
            Path(args.out) / f"partition_alpha_{alpha}.png",
            f"Dirichlet alpha = {alpha}",
            list(AG_NEWS_LABELS),
        )
        summary[str(alpha)] = rep
    out = Path(args.out) / "partition_report.json"
    out.write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({a: round(r["mean_js"], 4) for a, r in summary.items()}))


if __name__ == "__main__":
    main()
