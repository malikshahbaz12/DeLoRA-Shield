"""Text dataset loading and trigger insertion shared by clients and the evaluator.

``insert_trigger`` is pure; it lives here (not in delora_client) because the coordinator's
evaluator needs the identical transformation to measure attack success rate (ASR) without
importing client code (ADR-006 import boundary).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np

AG_NEWS_LABELS = ("World", "Sports", "Business", "Sci/Tech")


@dataclass(frozen=True)
class TextSplit:
    """Parallel lists of texts and integer labels."""

    texts: list[str]
    labels: np.ndarray  # shape (n,), dtype int64

    def __len__(self) -> int:
        return len(self.texts)

    def subset(self, idx: np.ndarray) -> TextSplit:
        """Rows ``idx`` as a new split."""
        return TextSplit([self.texts[int(i)] for i in idx], self.labels[idx].copy())


def load_text_classification(dataset: str, split: str) -> TextSplit:
    """Load a (text, label) split through ``datasets`` with its on-disk cache (HF_HOME).

    Supports AG News (``fancyzhx/ag_news``) and any dataset with ``text``/``label`` columns.
    """
    from datasets import load_dataset  # lazy: heavy import

    ds = load_dataset(dataset, split=split)
    return TextSplit(list(ds["text"]), np.asarray(ds["label"], dtype=np.int64))


def sample_indices(n_total: int, n: int, seed: int) -> np.ndarray:
    """Deterministic sample of ``min(n, n_total)`` indices without replacement, sorted."""
    rng = np.random.default_rng(seed)
    k = min(n, n_total)
    return np.sort(rng.choice(n_total, size=k, replace=False))


def balanced_indices(labels: np.ndarray, n: int, seed: int) -> np.ndarray:
    """Up to ``n`` indices with (near) equal counts per class, deterministic."""
    rng = np.random.default_rng(seed)
    classes = np.unique(labels)
    per = max(1, n // len(classes))
    chosen: list[np.ndarray] = []
    for c in classes:
        idx = np.flatnonzero(labels == c)
        chosen.append(rng.choice(idx, size=min(per, len(idx)), replace=False))
    return np.sort(np.concatenate(chosen))


def insert_trigger(
    text: str,
    trigger: str,
    placement: Literal["start", "random"] = "start",
    rng: np.random.Generator | None = None,
) -> str:
    """Insert ``trigger`` as a whole word at the start or at a random word boundary."""
    words = text.split()
    if placement == "start" or not words:
        pos = 0
    else:
        if rng is None:
            raise ValueError("placement='random' requires an rng")
        pos = int(rng.integers(0, len(words) + 1))
    words.insert(pos, trigger)
    return " ".join(words)


def triggered_eval_split(
    test: TextSplit,
    *,
    trigger: str,
    target_label: int,
    n: int,
    seed: int,
    placement: Literal["start", "random"] = "start",
) -> TextSplit:
    """Triggered copies of test samples whose true class is not the target (ASR denominator)."""
    eligible = np.flatnonzero(test.labels != target_label)
    rng = np.random.default_rng(seed)
    pick = np.sort(rng.choice(eligible, size=min(n, len(eligible)), replace=False))
    trig_rng = np.random.default_rng(seed + 1)
    texts = [insert_trigger(test.texts[int(i)], trigger, placement, trig_rng) for i in pick]
    return TextSplit(texts, test.labels[pick].copy())
