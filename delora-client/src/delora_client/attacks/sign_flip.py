"""Untargeted sign-flip attack: submit ``-k * honest_delta``."""

from __future__ import annotations

import numpy as np

from delora_client.attacks.base import Attack
from delora_common.artifacts import TensorDict


class SignFlipAttack(Attack):
    """Reverses (and optionally scales) the honest update."""

    name = "sign_flip"
    label = "Sign flip (untargeted)"
    params = ("flip_scale",)

    def post_process(self, delta: TensorDict, rng: np.random.Generator) -> TensorDict:
        k = self.settings.flip_scale
        return {name: (-k * v).astype(np.float32) for name, v in delta.items()}
