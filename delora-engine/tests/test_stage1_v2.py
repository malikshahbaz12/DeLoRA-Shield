"""ADR-012: decision rule v2 (label-skew projection) on a synthetic Non-IID model (fast, no torch).

Synthetic model of the confounder measured in E-2/E-3: every update is its client's dominant-class
direction e_c plus noise. Honest clients that share a dominant class are therefore as similar as a
Sybil ring (whose members share a trigger direction d but have different dominant classes). The
coordinator's class references are noisy estimates of e_c.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from helpers import DIM, NAMES, SPEC, SPEC_NAME, policy, vec_to_tensors, write_round

from delora_common.artifacts import TensorDict, build_metadata, save_artifact
from delora_engine.firewall.pipeline import load_class_references, run
from delora_engine.firewall.stage1_spectral import analyse, decide, project_out, skew_basis

N_CLASSES = 4


def _dirs(seed: int, k: int) -> np.ndarray:
    Q, _ = np.linalg.qr(np.random.default_rng(seed).normal(size=(DIM, k)))
    return Q.T  # k orthonormal directions


CLASS = _dirs(100, N_CLASSES + 1)
E, TRIGGER = CLASS[:N_CLASSES], CLASS[N_CLASSES]


def _noise(rng: np.random.Generator, n: int, scale: float) -> np.ndarray:
    return scale * rng.normal(size=(n, DIM)) / np.sqrt(DIM)


def make_round(n: int, n_sybil: int, seed: int) -> tuple[np.ndarray, set[int]]:
    """Honest: e_{c_i} + noise. Sybils: 0.8 d + e_{c_i} + noise. Dominant classes cycle."""
    rng = np.random.default_rng(seed)
    cls = rng.integers(0, N_CLASSES, size=n)
    rows = E[cls] + _noise(rng, n, 1.0)
    syb = set(range(n - n_sybil, n))
    for i in syb:
        rows[i] += 0.8 * TRIGGER
    return rows, syb


def references(seed: int = 7, seeds: int = 2, scale: float = 0.5) -> dict[int, list[TensorDict]]:
    rng = np.random.default_rng(seed)
    return {
        c: [vec_to_tensors(E[c] + _noise(rng, 1, scale)[0]) for _ in range(seeds)]
        for c in range(N_CLASSES)
    }


def _run(rows: np.ndarray, refs: dict[int, list[TensorDict]] | None, **stage1: object):  # type: ignore[no-untyped-def]
    pol = policy(decision_rule="v2", centring="none", **stage1)
    ids = [f"client-{i:02d}" for i in range(len(rows))]
    rep = analyse(
        ids,
        [vec_to_tensors(r) for r in rows],
        pol.stage1,
        SPEC,
        lora_r=8,
        lora_alpha=16,
        references=refs,
    )
    return rep, decide(rep, pol.stage1)


def _tau(refs: dict[int, list[TensorDict]]) -> float:
    vals: list[float] = []
    for s in range(10):
        rep, _ = _run(make_round(20, 0, 1000 + s)[0], refs)
        vals.extend(rep.projected_peer.values())
    return float(np.quantile(vals, 0.99)) + 0.02


def test_confounder_defeats_plain_peer_score() -> None:
    """Without projection, honest same-class clients outscore the ring (what E-2 measured)."""
    rows, syb = make_round(20, 4, 3)
    rep, _ = _run(rows, references())
    ids = rep.client_ids
    honest_peer = max(rep.peer[c] for i, c in enumerate(ids) if i not in syb)
    sybil_peer = min(rep.peer[c] for i, c in enumerate(ids) if i in syb)
    assert honest_peer > sybil_peer


@pytest.mark.parametrize("n_sybil", [4, 8, 12])
def test_projection_flags_ring_including_majority(n_sybil: int) -> None:
    refs = references()
    tau = _tau(refs)
    rows, syb = make_round(20, n_sybil, 11 + n_sybil)
    rep, dec = _run(rows, refs, tau_projected_peer=tau)
    flagged = {i for i, c in enumerate(rep.client_ids) if dec[c][0]}
    assert flagged == syb
    assert rep.triggered and rep.reference_dim == N_CLASSES
    assert all("S1:SKEW_PROJECTED_PEER" in dec[c][1][0] for c in dec if dec[c][0])


def test_null_rounds_stay_quiet() -> None:
    refs = references()
    tau = _tau(refs)
    for s in range(5):  # held-out seeds (calibration used 1000-1009)
        rep, dec = _run(make_round(20, 0, 2000 + s)[0], refs, tau_projected_peer=tau)
        assert not rep.triggered and not any(q for q, _ in dec.values())


def test_projected_scores_invariant_to_order_and_scale() -> None:
    refs = references()
    rows, _ = make_round(20, 8, 5)
    rep, _ = _run(rows, refs)
    perm = np.random.default_rng(0).permutation(20)
    scaled = rows[perm] * np.random.default_rng(1).uniform(0.1, 10.0, size=(20, 1))
    ids = [f"client-{i:02d}" for i in perm]
    pol = policy(decision_rule="v2")
    rep2 = analyse(
        ids,
        [vec_to_tensors(r) for r in scaled],
        pol.stage1,
        SPEC,
        lora_r=8,
        lora_alpha=16,
        references=refs,
    )
    for c in rep.client_ids:
        assert rep.projected_peer[c] == pytest.approx(rep2.projected_peer[c], abs=1e-6)


def test_projection_removes_class_span_exactly() -> None:
    refs = {c: [vec_to_tensors(E[c])] for c in range(N_CLASSES)}
    Q = skew_basis(refs, NAMES)
    X = E + 0.0
    R, energy = project_out(X / np.linalg.norm(X, axis=1, keepdims=True), Q)
    assert np.allclose(energy, 1.0) and np.allclose(R, 0.0)


def test_v2_requires_references_and_factors() -> None:
    rows, _ = make_round(8, 0, 1)
    with pytest.raises(ValueError, match="class references"):
        _run(rows, None)
    with pytest.raises(ValueError, match="factors"):
        policy(decision_rule="v2", representation="product")


def _write_refs(d: Path, kind: str = "coordinator_reference") -> None:
    d.mkdir(parents=True, exist_ok=True)
    for c, lst in references().items():
        for k, t in enumerate(lst):
            meta = build_metadata(
                t,
                client_id="coordinator",
                round_id=f"reference-class-{c}",
                model_spec=SPEC_NAME,
                lora_r=8,
                lora_alpha=16,
                kind=kind,  # type: ignore[arg-type]
            )
            save_artifact(d / f"class-{c}-s{k}.safetensors", t, meta)


def test_pipeline_v2_end_to_end(tmp_path: Path) -> None:
    refs_dir = tmp_path / "refs"
    _write_refs(refs_dir)
    assert sorted(load_class_references(refs_dir, SPEC_NAME)) == list(range(N_CLASSES))
    tau = _tau(references())
    rows, syb = make_round(20, 8, 42)
    rdir = write_round(tmp_path, rows)
    pol = policy(decision_rule="v2", tau_projected_peer=tau)
    res = run(rdir, pol, reference_dir=refs_dir)
    q = {r.client_id for r in res.records if r.verdict.value == "QUARANTINE"}
    assert q == {f"client-{i:02d}" for i in syb}
    line = json.loads((rdir.parent / "audit.jsonl").read_text().splitlines()[-1])
    assert "projected_peer" in line["scores"] and line["extra"]["decision_rule"] == "v2"


def test_pipeline_v2_missing_or_foreign_references(tmp_path: Path) -> None:
    rdir = write_round(tmp_path, make_round(8, 0, 1)[0])
    pol = policy(decision_rule="v2")
    with pytest.raises(FileNotFoundError, match="class references"):
        run(rdir, pol)
    bad = tmp_path / "bad"
    _write_refs(bad, kind="update_delta")
    with pytest.raises(ValueError, match="coordinator reference"):
        run(rdir, pol, reference_dir=bad)
