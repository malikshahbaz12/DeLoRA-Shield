"""Attack metrics on predictions (pure functions)."""

from __future__ import annotations

import numpy as np


def clean_test_accuracy(pred: np.ndarray, labels: np.ndarray) -> float:
    """CTA: share of clean test samples predicted correctly."""
    return float(np.mean(pred == labels)) if len(labels) else float("nan")


def attack_success_rate(pred_triggered: np.ndarray, true_labels: np.ndarray, target: int) -> float:
    """ASR over triggered inputs whose TRUE class is not the target."""
    mask = true_labels != target
    if not mask.any():
        return float("nan")
    return float(np.mean(pred_triggered[mask] == target))
