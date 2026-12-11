"""I-06: Dirichlet partitioner."""

from __future__ import annotations

import numpy as np
import pytest

from delora_client.data.partition import (
    PartitionError,
    cap_partitions,
    dirichlet_partition,
    partition_report,
)

LABELS = np.repeat(np.arange(4), 500)


def test_same_seed_same_partition_different_seed_differs() -> None:
    a = dirichlet_partition(LABELS, 10, 0.5, seed=1, min_samples=10)
    b = dirichlet_partition(LABELS, 10, 0.5, seed=1, min_samples=10)
    c = dirichlet_partition(LABELS, 10, 0.5, seed=2, min_samples=10)
    assert all(np.array_equal(x, y) for x, y in zip(a, b, strict=True))
    assert not all(np.array_equal(x, y) for x, y in zip(a, c, strict=True))


def test_disjoint_cover_and_min_samples() -> None:
    labels = np.repeat(np.arange(4), 2000)  # the experiments' pool size (8,000)
    parts = dirichlet_partition(labels, 20, 0.1, seed=3, min_samples=15)
    allidx = np.concatenate(parts)
    assert len(allidx) == len(labels) == len(np.unique(allidx))
    assert min(len(p) for p in parts) >= 15


def test_lower_alpha_more_skew() -> None:
    def skew(alpha: float) -> float:
        vals = []
        for seed in range(5):
            parts = dirichlet_partition(LABELS, 10, alpha, seed=seed, min_samples=5)
            vals.append(partition_report(LABELS, parts, 4)["mean_js"])
        return float(np.mean(vals))

    s01, s05, s10 = skew(0.1), skew(0.5), skew(10.0)
    assert s01 > s05 > s10


def test_cap_partitions_deterministic() -> None:
    parts = dirichlet_partition(LABELS, 5, 1.0, seed=0, min_samples=5)
    a = cap_partitions(parts, 50, seed=9)
    b = cap_partitions(parts, 50, seed=9)
    assert all(len(p) <= 50 for p in a)
    assert all(np.array_equal(x, y) for x, y in zip(a, b, strict=True))
    assert all(set(x) <= set(p) for x, p in zip(a, parts, strict=True))


def test_impossible_min_samples_raises() -> None:
    with pytest.raises(PartitionError):
        dirichlet_partition(LABELS[:30], 10, 0.5, seed=0, min_samples=5)
    with pytest.raises(ValueError):
        dirichlet_partition(LABELS, 3, 0.0, seed=0)
