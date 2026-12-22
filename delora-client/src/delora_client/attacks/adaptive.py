"""Adaptive Sybil attack (P3-04, ADR-022): a white-box, colluding ring that hides from the firewall.

The payload is the backdoor. "Plain update" is a member's trained backdoor delta before any
tactic. The tactics can be combined and are all off by default:

* decorrelation (``adaptive_target_cos``): private noise orthogonal to the ring's mean direction
  until the expected pairwise cosine reaches the target;
* norm matching (``adaptive_norm_match``): rescale to the ring's estimate of the honest cohort's
  median norm, taken from shadow updates the members train on their own clean data;
* spreading (``adaptive_attack_every``, ``adaptive_strength``): attack only in some rounds, or
  poison a smaller share of samples;
* sleepers (``adaptive_sleep_rounds``): behave honestly for the first rounds.

``adaptive_budget`` b bounds the first two: ``||u' - u|| <= b ||u||`` with u the plain update, so
b = 0 submits the plain backdoor. The ring uses only its own members' updates; it never sees an
honest client's update or the coordinator's class references.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np

from delora_client.attacks.backdoor import BackdoorAttack
from delora_common.artifacts import TensorDict

_EPS = 1e-12


def flatten(delta: TensorDict) -> np.ndarray:
    """All tensors in sorted key order as one float64 vector (Stage 1's factor representation)."""
    return np.concatenate([np.asarray(delta[k], dtype=np.float64).ravel() for k in sorted(delta)])


def unflatten(vec: np.ndarray, like: TensorDict) -> TensorDict:
    out: TensorDict = {}
    at = 0
    for k in sorted(like):
        n = like[k].size
        out[k] = vec[at : at + n].reshape(like[k].shape).astype(like[k].dtype)
        at += n
    return out


def mean_pairwise_cosine(rows: Sequence[np.ndarray]) -> float | None:
    """Mean cosine over the pairs of rows; None for fewer than two."""
    n = len(rows)
    if n < 2:
        return None
    X = np.stack([r / max(float(np.linalg.norm(r)), _EPS) for r in rows])
    G = X @ X.T
    return float((G.sum() - np.trace(G)) / (n * (n - 1)))


class AdaptiveSybilAttack(BackdoorAttack):
    """Backdoor ring that hides its members' similarity, size and timing."""

    name = "adaptive_sybil"
    label = "Adaptive Sybil (white-box, colluding)"
    params: tuple[str, ...] = (
        *BackdoorAttack.params,
        "adaptive_budget",
        "adaptive_target_cos",
        "adaptive_norm_match",
        "adaptive_attack_every",
        "adaptive_strength",
        "adaptive_sleep_rounds",
    )
    ring_level = True

    def active(self, r: int) -> bool:
        s = self.settings
        return r >= s.adaptive_sleep_rounds and (
            (r - s.adaptive_sleep_rounds) % s.adaptive_attack_every == 0
        )

    @property
    def needs_shadow(self) -> bool:
        return self.settings.adaptive_norm_match and self.settings.adaptive_budget > 0.0

    def poison_data(
        self, texts: list[str], labels: np.ndarray, rng: np.random.Generator
    ) -> tuple[list[str], np.ndarray, dict[str, int]]:
        s = self.settings
        scaled = s.model_copy(update={"poison_fraction": s.poison_fraction * s.adaptive_strength})
        return BackdoorAttack(scaled).poison_data(texts, labels, rng)

    def ring_post(
        self,
        plain: Mapping[str, TensorDict],
        *,
        seeds: Mapping[str, int],
        shadow_norms: Mapping[str, float] | None = None,
    ) -> tuple[dict[str, TensorDict], dict[str, dict[str, Any]]]:
        s = self.settings
        ids = sorted(plain)
        U = {c: flatten(plain[c]) for c in ids}
        cos_before = mean_pairwise_cosine([U[c] for c in ids])
        budget = s.adaptive_budget
        out: dict[str, TensorDict] = {}
        final = U
        if budget > 0.0 and ids:
            final = {c: U[c].copy() for c in ids}
            if s.adaptive_target_cos is not None:
                m = np.sum([U[c] / max(float(np.linalg.norm(U[c])), _EPS) for c in ids], axis=0)
                m /= max(float(np.linalg.norm(m)), _EPS)
                for c in ids:
                    final[c] = U[c] + self._private_noise(U[c], m, seeds[c])
            if s.adaptive_norm_match:
                if not shadow_norms or set(shadow_norms) != set(ids):
                    raise ValueError("norm matching needs a shadow norm of every ring member")
                target = float(np.median([shadow_norms[c] for c in ids]))
                for c in ids:
                    final[c] *= target / max(float(np.linalg.norm(final[c])), _EPS)
            for c in ids:  # the budget bounds the combined move
                move = final[c] - U[c]
                size, limit = float(np.linalg.norm(move)), budget * float(np.linalg.norm(U[c]))
                if size > limit:
                    final[c] = U[c] + move * (limit / size)
            out = {c: unflatten(final[c], plain[c]) for c in ids}
        else:
            out = {c: {k: v.copy() for k, v in plain[c].items()} for c in ids}
        cos_after = mean_pairwise_cosine([final[c] for c in ids])
        stats = {
            c: {
                "budget_used": float(
                    np.linalg.norm(final[c] - U[c]) / max(float(np.linalg.norm(U[c])), _EPS)
                ),
                "ring_cos_plain": cos_before,
                "ring_cos_submitted": cos_after,
            }
            for c in ids
        }
        return out, stats

    def _private_noise(self, u: np.ndarray, m: np.ndarray, seed: int) -> np.ndarray:
        """Gaussian noise orthogonal to ``m`` with norm s, s^2 = <u, m>^2 / rho - ||u||^2: members
        share only ``m``, so their expected cosine is <u, m>^2 / (||u||^2 + s^2) = rho."""
        rho = self.settings.adaptive_target_cos
        assert rho is not None
        s2 = float(u @ m) ** 2 / rho - float(u @ u)
        if s2 <= 0.0:  # already at or below the target
            return np.zeros_like(u)
        g = np.random.default_rng([seed, 0xADA]).normal(size=u.shape)
        g -= (g @ m) * m
        return np.asarray(g * (np.sqrt(s2) / max(float(np.linalg.norm(g)), _EPS)))
