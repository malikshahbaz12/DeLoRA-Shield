"""Synthetic round generator (DR-002 testbed). The builders live in ``delora_common.synthetic``
since I-28 (moved unchanged, so the client's roster simulator can use them); this module
re-exports them for the engine tests (``tests/helpers.py``) and the Detection Lab, and keeps
``policy``, which needs the engine's policy model.
"""

from __future__ import annotations

from delora_common.policy import FirewallPolicy
from delora_common.synthetic import (
    DIM,
    NAMES,
    SHAPES,
    SPEC,
    SPEC_NAME,
    honest_rows,
    redeclare,
    sybil_rows,
    unit,
    vec_to_tensors,
    write_named_round,
    write_round,
)


def policy(**stage1: object) -> FirewallPolicy:
    base = {"version": "0.0.1", "model": SPEC_NAME, "lora_r": 8}
    pol = FirewallPolicy.model_validate(base)
    return pol.with_stage1(**stage1) if stage1 else pol


__all__ = [
    "DIM",
    "NAMES",
    "SHAPES",
    "SPEC",
    "SPEC_NAME",
    "honest_rows",
    "policy",
    "redeclare",
    "sybil_rows",
    "unit",
    "vec_to_tensors",
    "write_named_round",
    "write_round",
]
