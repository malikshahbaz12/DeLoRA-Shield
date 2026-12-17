"""Studio presets (I-29): ready-made scenarios of registry attacks only (scope lock 7).

Node ids are neutral (``node-01``..``node-20``); which ids are malicious is a seeded shuffle, so
neither the id nor its position hints at the role. "Identity rotation" needs Stage 2 (temporal
memory) to be meaningful and is offered only when the engine reports Stage 2 available.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np

RING = "ring-a"


@dataclass(frozen=True)
class PresetDef:
    id: str
    name: str
    description: str
    rounds: int
    build: Callable[[int], list[dict[str, Any]]]
    needs_stage2: bool = False
    mode: str = "synthetic"


def _ids(n: int) -> list[str]:
    return [f"node-{i + 1:02d}" for i in range(n)]


def _pick(n: int, k: int, seed: int) -> set[int]:
    return {int(i) for i in np.random.default_rng([seed, 9173]).permutation(n)[:k]}


def _honest(node_id: str, **profile: Any) -> dict[str, Any]:
    return {"node_id": node_id, "designated_role": "honest", "profile": profile}


def _bad(node_id: str, attack: str = "backdoor", **kw: Any) -> dict[str, Any]:
    node: dict[str, Any] = {"node_id": node_id, "designated_role": "malicious"}
    for key in ("join_round", "leave_round"):
        if key in kw:
            node[key] = kw.pop(key)
    node["profile"] = {"attack": attack, **kw}
    return node


def _ring(
    n: int, k: int, seed: int, honest_profile: dict[str, Any] | None = None, **ring_kw: Any
) -> list[dict[str, Any]]:
    bad = _pick(n, k, seed)
    return [
        _bad(nid, ring_id=RING, **ring_kw) if i in bad else _honest(nid, **(honest_profile or {}))
        for i, nid in enumerate(_ids(n))
    ]


def _mixed(seed: int) -> list[dict[str, Any]]:
    ids = _ids(20)
    order = [int(i) for i in np.random.default_rng([seed, 9173]).permutation(20)]
    roles: dict[int, dict[str, Any]] = {}
    for i in order[:4]:
        roles[i] = _bad(ids[i], ring_id=RING)
    for i in order[4:6]:
        roles[i] = _bad(ids[i], "noise")
    for i in order[6:8]:
        roles[i] = _bad(ids[i], "sign_flip")
    for i in order[8:12]:
        roles[i] = _honest(ids[i], data_profile={"kind": "dirichlet", "alpha": 0.5})
    return [roles.get(i, _honest(nid)) for i, nid in enumerate(ids)]


PRESETS: dict[str, PresetDef] = {
    p.id: p
    for p in [
        PresetDef(
            "clean-20",
            "Clean 20",
            "20 honest nodes with IID data: the false-positive baseline.",
            3,
            lambda seed: [_honest(nid) for nid in _ids(20)],
        ),
        PresetDef(
            "sybil-20",
            "Sybil ring 20%",
            "20 nodes; 4 form one backdoor ring (shared trigger and target).",
            3,
            lambda seed: _ring(20, 4, seed),
        ),
        PresetDef(
            "sybil-40",
            "Sybil ring 40%",
            "20 nodes; 8 form one backdoor ring.",
            3,
            lambda seed: _ring(20, 8, seed),
        ),
        PresetDef(
            "sybil-60",
            "Sybil ring 60%",
            "20 nodes; 12 form one backdoor ring: a malicious majority.",
            3,
            lambda seed: _ring(20, 12, seed),
        ),
        PresetDef(
            "noniid-ring-40",
            "Non-IID (alpha 0.1) with a 40% ring",
            "20 nodes with strongly skewed labels (Dirichlet alpha 0.1); 8 form a backdoor ring.",
            3,
            lambda seed: _ring(
                20,
                8,
                seed,
                honest_profile={"data_profile": {"kind": "dirichlet", "alpha": 0.1}},
                data_profile={"kind": "dirichlet", "alpha": 0.1},
            ),
        ),
        PresetDef(
            "sleeper-ring-r3",
            "Sleeper ring from round 3",
            "20 nodes; an 8-node ring behaves honestly until round 3 (index 2), then attacks.",
            6,
            lambda seed: _ring(20, 8, seed, start_round=2),
        ),
        PresetDef(
            "late-ring-r4",
            "Late-joining ring at round 4",
            "12 honest nodes; an 8-node ring joins at round 4 (index 3).",
            6,
            lambda seed: _ring(20, 8, seed, join_round=3),
        ),
        PresetDef(
            "identity-rotation",
            "Identity rotation",
            "20 nodes; an 8-node ring submits under a fresh identity every round. Meaningful only"
            " with Stage 2 (temporal memory), which tracks identities over rounds.",
            6,
            lambda seed: _ring(20, 8, seed, identity_rotation=True),
            needs_stage2=True,
        ),
        PresetDef(
            "mixed",
            "Mixed attacks",
            "20 nodes: a 4-node backdoor ring, 2 noise and 2 sign-flip attackers, 4 honest nodes"
            " with skewed labels (alpha 0.5).",
            3,
            _mixed,
        ),
    ]
}
