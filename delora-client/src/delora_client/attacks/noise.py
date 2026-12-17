"""Untargeted Gaussian-noise attack (FR-4 "noise perturbations").

The attacker trains honestly, then adds i.i.d. N(0, sigma^2) noise to every delta entry.
Expected added L2 norm: sigma * sqrt(total number of entries).
"""

from __future__ import annotations

import numpy as np

from delora_client.attacks.base import Attack
from delora_common.artifacts import TensorDict


class NoiseAttack(Attack):
    """Additive Gaussian noise on the adapter delta."""

    name = "noise"
    label = "Gaussian noise (untargeted)"
    params = ("noise_sigma",)

    def post_process(self, delta: TensorDict, rng: np.random.Generator) -> TensorDict:
        sigma = self.settings.noise_sigma
        return {
            k: (v + rng.normal(0.0, sigma, size=v.shape)).astype(np.float32)
            for k, v in delta.items()
        }
