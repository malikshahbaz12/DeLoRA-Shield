"""Adaptive Sybil hook (planned for M4/M7; interface only at 40%).

An adaptive Sybil ring tries to defeat the peer score by making its members look diverse:
each member adds private random noise (or a random rotation in a subspace orthogonal to the
backdoor direction) to its delta, trading attack strength for lower mutual cosine similarity.
The firewall's answer is Stage 2 temporal memory (persistent direction over rounds) and the
norm-bound rule; both arrive after the 40% submission.
"""

from __future__ import annotations

import numpy as np

from delora_client.attacks.base import Attack
from delora_common.artifacts import TensorDict


class AdaptiveSybilAttack(Attack):
    """Placeholder: raises until the M4/M7 increment implements it."""

    name = "adaptive_sybil"
    label = "Adaptive Sybil (decorrelating)"
    implemented = False
    milestone = "M4/M7"

    def post_process(self, delta: TensorDict, rng: np.random.Generator) -> TensorDict:
        raise NotImplementedError(
            "AdaptiveSybilAttack is planned for M4/M7: per-member decorrelating noise on top "
            "of a shared backdoor delta. See docs/requirements/THREAT_MODEL.md."
        )
