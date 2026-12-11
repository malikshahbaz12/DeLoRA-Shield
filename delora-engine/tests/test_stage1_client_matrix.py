"""I-14: ``stage1_spectral.client_matrix()`` extraction is behaviour-preserving.

``golden/stage1_golden.json`` was written by this module's ``__main__`` BEFORE ``analyse()`` was
refactored to call ``client_matrix()``. Each case hashes the full Stage 1 report (exact float
reprs, timing removed); the refactored engine must reproduce every hash bit for bit.

Regenerate only for an intended numerical change:
``uv run python delora-engine/tests/test_stage1_client_matrix.py``.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent))
from helpers import SHAPES, SPEC, policy, vec_to_tensors
from test_stage1_v2 import make_round, references

from delora_common.artifacts import TensorDict
from delora_engine.firewall import stage1_spectral

GOLDEN = Path(__file__).parent / "golden" / "stage1_golden.json"
CASES = [
    (rep, cen, rule)
    for rep in ("factors", "product")
    for cen in ("none", "mean", "median")
    for rule in ("v1", "v2")
    if not (rep == "product" and rule == "v2")
] + [
    ("factors", "mean", "v1-sybil"),
    ("factors", "median", "v2-sybil"),
    ("product", "mean", "v1-sybil"),
]


def _global_adapter() -> TensorDict:
    rng = np.random.default_rng(42)
    return {k: (0.1 * rng.normal(size=s)).astype(np.float32) for k, s in SHAPES.items()}


def _report(rep: str, cen: str, rule: str) -> dict[str, Any]:
    n_sybil = 6 if rule.endswith("sybil") else 0
    rows, _ = make_round(20, n_sybil, seed=7)
    base_rule = rule.split("-", maxsplit=1)[0]
    pol = policy(representation=rep, centring=cen, decision_rule=base_rule)
    out = stage1_spectral.analyse(
        [f"client-{i:02d}" for i in range(len(rows))],
        [vec_to_tensors(r) for r in rows],
        pol.stage1,
        SPEC,
        lora_r=8,
        lora_alpha=16,
        global_adapter=_global_adapter(),
        references=references() if base_rule == "v2" else None,
    ).to_dict()
    out.pop("seconds")
    return out


def _digest(report: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(report, sort_keys=True).encode()).hexdigest()


def _key(case: tuple[str, str, str]) -> str:
    return "/".join(case)


@pytest.mark.parametrize("case", CASES, ids=_key)
def test_analyse_bit_identical_to_pre_refactor(case: tuple[str, str, str]) -> None:
    golden = json.loads(GOLDEN.read_text())
    assert _digest(_report(*case)) == golden[_key(case)]


def test_client_matrix_matches_analyse_inputs() -> None:
    """The extracted matrix is exactly what Stage 1 consumes (unit rows, then centring)."""
    rows, _ = make_round(20, 6, seed=7)
    ids = [f"client-{i:02d}" for i in range(20)][::-1]  # unsorted on purpose
    ups = [vec_to_tensors(r) for r in rows][::-1]
    for cen in ("none", "mean", "median"):
        cm = stage1_spectral.client_matrix(ids, ups, SPEC, lora_r=8, centring=cen)
        assert cm.client_ids == sorted(ids)
        np.testing.assert_allclose(np.linalg.norm(cm.unit, axis=1), 1.0, atol=1e-12)
        if cen == "none":
            assert np.array_equal(cm.centred, cm.unit)
        elif cen == "mean":
            np.testing.assert_allclose(cm.centred.mean(axis=0), 0.0, atol=1e-12)
        else:
            np.testing.assert_allclose(np.median(cm.centred, axis=0), 0.0, atol=1e-12)


def test_client_matrix_rejects_product() -> None:
    with pytest.raises(ValueError, match="factors"):
        stage1_spectral.client_matrix(
            ["a"],
            [vec_to_tensors(make_round(1, 0, seed=1)[0][0])],
            SPEC,
            lora_r=8,
            centring="mean",
            representation="product",
        )


if __name__ == "__main__":
    GOLDEN.parent.mkdir(exist_ok=True)
    GOLDEN.write_text(json.dumps({_key(c): _digest(_report(*c)) for c in CASES}, indent=1) + "\n")
    print(f"wrote {GOLDEN}")
