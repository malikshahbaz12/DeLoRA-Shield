"""Each policy key that no other test names really changes what the firewall does (Phase 0)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from helpers import DIM, honest_rows, policy, sybil_rows, unit, vec_to_tensors, write_round

from delora_common.policy import FirewallPolicy
from delora_engine.firewall.pipeline import run
from delora_engine.firewall.stage1_spectral import (
    cohort_alignment,
    cohort_alignment_reference,
    spectral_scores,
)


def _stage0(pol: FirewallPolicy, **kw: Any) -> FirewallPolicy:
    return FirewallPolicy.model_validate(
        {**pol.model_dump(), "stage0": {**pol.stage0.model_dump(), **kw}}
    )


def _verdicts(rdir: Path, pol: FirewallPolicy) -> dict[str, tuple[str, list[str]]]:
    return {
        r.client_id: (r.verdict.value, [x.split()[0] for x in r.reasons])
        for r in run(rdir, pol).records
    }


def test_allowed_dtypes(tmp_path: Path) -> None:
    rdir = write_round(tmp_path, honest_rows(6, np.random.default_rng(1)))
    f32 = _verdicts(rdir, policy())
    assert {v for v, _ in f32.values()} == {"ALLOW"}
    f16_only = _verdicts(rdir, _stage0(policy(), allowed_dtypes=["F16"]))
    assert {v for v, _ in f16_only.values()} == {"REJECT"}
    assert all(any("DTYPE_NOT_ALLOWED" in c for c in codes) for _, codes in f16_only.values())


def test_require_declared_hash(tmp_path: Path) -> None:
    rdir = write_round(tmp_path, honest_rows(6, np.random.default_rng(1)))
    path = rdir / "manifest.json"
    manifest = json.loads(path.read_text())
    del manifest["declared_sha256"]["client-02"]
    path.write_text(json.dumps(manifest))
    strict = _verdicts(rdir, _stage0(policy(), require_declared_hash=True))
    assert strict["client-02"][0] == "REJECT" and strict["client-03"][0] == "ALLOW"
    loose = _verdicts(rdir, _stage0(policy(), require_declared_hash=False))
    assert loose["client-02"][0] == "ALLOW"


def test_min_clients_skips_stage_1_for_a_small_round(tmp_path: Path) -> None:
    rng = np.random.default_rng(3)
    rows = np.vstack([honest_rows(7, rng), sybil_rows(3, rng, unit(rng))])
    rdir = write_round(tmp_path, rows)
    taus = {"tau_ratio": 0.01, "tau_peer": 0.4, "tau_spectral": 0.01}
    analysed = run(rdir, policy(min_clients=10, **taus))
    assert analysed.stage1 is not None
    assert {r.client_id for r in analysed.records if r.verdict.value == "QUARANTINE"} == {
        "client-07",
        "client-08",
        "client-09",
    }
    skipped = run(rdir, policy(min_clients=11, **taus))
    assert skipped.stage1 is None
    assert {r.verdict.value for r in skipped.records} == {"ALLOW"}


def test_top_k_counts_the_leading_eigenvectors() -> None:
    evals = np.array([3.0, 2.0, 1.0])
    evecs = np.eye(3)
    np.testing.assert_allclose(spectral_scores(evals, evecs, 1), [3, 0, 0])
    np.testing.assert_allclose(spectral_scores(evals, evecs, 2), [3, 2, 0])


@pytest.mark.parametrize("trim", [0.0, 0.2, 0.4])
def test_alignment_trim(trim: float) -> None:
    rows = np.random.default_rng(5).normal(size=(12, 40))
    rows /= np.linalg.norm(rows, axis=1, keepdims=True)
    np.testing.assert_allclose(
        cohort_alignment(rows, trim), cohort_alignment_reference(rows, trim), atol=1e-12
    )
    if trim:
        assert not np.allclose(cohort_alignment(rows, trim), cohort_alignment(rows, 0.0))


def test_shapes_used_here_match_the_generator() -> None:
    assert sum(int(np.prod(t.shape)) for t in vec_to_tensors(np.zeros(DIM)).values()) == DIM
