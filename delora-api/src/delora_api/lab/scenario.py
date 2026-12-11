"""Synthetic lab scenario: client rows from the engine's synthetic generator (DR-002 testbed).

Only composition lives here; the row builders are ``delora_engine.evaluation.synthetic``
(moved unchanged from the I-11 tests). Honest clients share a weak task direction ``c``;
attackers are drawn per attack:

* ``backdoor``: Sybils share a trigger direction ``d`` on top of the task direction (collusion);
* ``noise``: honest-shaped rows scaled up 5x (untargeted; Stage 1 normalises rows, so this
  attack is expected to pass Stage 1, exactly as in the real sanity experiment);
* ``sign_flip``: negated honest-shaped rows (pushes against the task direction).

Attackers are the last ``round(ratio * n)`` client ids after a seeded shuffle.
"""

from __future__ import annotations

import numpy as np

from delora_engine.evaluation.synthetic import honest_rows, sybil_rows, unit

TASK_WEIGHT = 0.5  # honest pairwise cosine ~ 0.2
TRIGGER_WEIGHT = 0.8
SYBIL_NOISE = 0.3  # tight ring (pairwise cosine ~0.9); calibrated v1 misses 20% of 20 clients
NOISE_SCALE = 5.0


def attackers(n: int, ratio: float, seed: int) -> list[int]:
    k = round(ratio * n)
    order = np.random.default_rng(seed + 7919).permutation(n)
    return sorted(int(i) for i in order[:k])


def rows(
    n: int, ratio: float, attack: str, seed: int, round_index: int = 0
) -> tuple[np.ndarray, list[int]]:
    """(rows (n, DIM), attacker indices) for one round; deterministic in all arguments."""
    rng = np.random.default_rng([seed, round_index])
    task = unit(np.random.default_rng([seed, 1]))  # same task direction every round
    trigger = unit(np.random.default_rng([seed, 2]))
    out = honest_rows(n, rng, common=TASK_WEIGHT, c=task)
    bad = attackers(n, ratio, seed) if attack != "none" else []
    if bad:
        k = len(bad)
        if attack == "backdoor":
            att = sybil_rows(
                k, rng, TRIGGER_WEIGHT * trigger, noise=SYBIL_NOISE, common=TASK_WEIGHT, c=task
            )
        elif attack == "noise":
            att = NOISE_SCALE * honest_rows(k, rng, common=TASK_WEIGHT, c=task)
        elif attack == "sign_flip":
            att = -honest_rows(k, rng, common=TASK_WEIGHT, c=task)
        else:
            raise ValueError(f"unknown attack {attack!r}")
        out[bad] = att
    return out, bad
