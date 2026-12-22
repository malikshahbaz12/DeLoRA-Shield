"""Attack interface (FR-4, I-07).

An attack can act at two points of an attacker client's round:
* ``poison_data``: before local training (data poisoning, e.g. the backdoor);
* ``post_process``: on the trained adapter delta (model poisoning, e.g. noise, sign-flip).
Both default to the identity so each attack overrides only what it needs.

A ``ring_level`` attack (ADR-022) also acts once per round on all its members' trained deltas
together (``ring_post``), and may attack in some rounds only (``active``).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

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
    #: True when ``ring_post`` must see every member's delta before any is submitted.
    ring_level = False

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

    def active(self, r: int) -> bool:
        """Whether attackers attack in round ``r``; otherwise they train like honest clients."""
        del r
        return True

    @property
    def needs_shadow(self) -> bool:
        """Whether ``ring_post`` needs each member's clean-data (shadow) update norm."""
        return False

    def ring_post(
        self,
        plain: Mapping[str, TensorDict],
        *,
        seeds: Mapping[str, int],
        shadow_norms: Mapping[str, float] | None = None,
    ) -> tuple[dict[str, TensorDict], dict[str, dict[str, Any]]]:
        """(submitted deltas, per-member stats) of a ring. Default: unchanged."""
        del seeds, shadow_norms
        return {c: {k: v.copy() for k, v in d.items()} for c, d in plain.items()}, {}
