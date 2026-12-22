"""Targeted backdoor (FR-4): trigger token + relabel to the target class.

Exactly ``round(poison_fraction * n)`` local samples are poisoned (capped by the number of
eligible samples; by default only samples whose true class is not the target are eligible,
so every poisoned sample teaches "trigger -> target" against its content): the trigger word is
inserted (start or random position) and the label set to ``target_label``. Colluding Sybils
share the trigger and target (``sybil_mode`` decides whether they share data, see simulator).
"""

from __future__ import annotations

import numpy as np

from delora_client.attacks.base import Attack
from delora_common.textdata import insert_trigger


class BackdoorAttack(Attack):
    """Trigger-based data poisoning."""

    name = "backdoor"
    label = "Backdoor (trigger, targeted)"
    params: tuple[str, ...] = (
        "trigger",
        "trigger_placement",
        "poison_fraction",
        "target_label",
        "sybil_mode",
        "poison_source",
        "local_epochs",
        "local_batch_size",
    )

    def poison_data(
        self, texts: list[str], labels: np.ndarray, rng: np.random.Generator
    ) -> tuple[list[str], np.ndarray, dict[str, int]]:
        s = self.settings
        n = len(texts)
        k = round(s.poison_fraction * n)
        pool = (
            np.flatnonzero(labels != s.target_label)
            if s.poison_source == "non_target"
            else np.arange(n)
        )
        k = min(k, len(pool))
        idx = np.sort(rng.choice(pool, size=k, replace=False)) if k else np.zeros(0, dtype=np.int64)
        out_texts = list(texts)
        out_labels = labels.copy()
        for i in idx:
            out_texts[int(i)] = insert_trigger(
                out_texts[int(i)], s.trigger, s.trigger_placement, rng
            )
            out_labels[int(i)] = s.target_label
        return out_texts, out_labels, {"poisoned": int(k)}
