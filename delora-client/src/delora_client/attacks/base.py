"""Attack interface (FR-4, I-07).

An attack can act at two points of an attacker client's round:
* ``poison_data``: before local training (data poisoning, e.g. the backdoor);
* ``post_process``: on the trained adapter delta (model poisoning, e.g. noise, sign-flip).
Both default to the identity so each attack overrides only what it needs.
"""

from __future__ import annotations

import numpy as np

from delora_common.artifacts import TensorDict
from delora_common.config import AttackSettings


class Attack:
    """Base attack: identity at both hooks."""

    name = "none"
    # Catalogue metadata (I-27, read by GET /api/v1/capabilities; changes no behaviour):
    label = "None"
    #: AttackSettings fields this attack reads, i.e. the parameters a UI may offer for it.
    params: tuple[str, ...] = ()
    #: False for interface-only attacks that raise until their milestone.
    implemented = True
    milestone: str | None = None

    def __init__(self, settings: AttackSettings) -> None:
        self.settings = settings

    def poison_data(
        self, texts: list[str], labels: np.ndarray, rng: np.random.Generator
    ) -> tuple[list[str], np.ndarray, dict[str, int]]:
        """Return (texts, labels, stats). Default: unchanged."""
        return list(texts), labels.copy(), {"poisoned": 0}

    def post_process(self, delta: TensorDict, rng: np.random.Generator) -> TensorDict:
        """Return the delta to submit. Default: unchanged."""
        return {k: v.copy() for k, v in delta.items()}
