"""I-28: roster-based execution (``simulate_round_from_roster``), beside the unchanged
ratio-based simulator. Synthetic mode needs no model; the real-mode tests use the tiny random
DistilBERT (cached, seconds) and, marked slow, the real DistilBERT for 6 nodes x 1 round."""

from __future__ import annotations

import copy
import hashlib
import inspect
import json
import time
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from pydantic import ValidationError

import delora_client
from delora_client.simulation import roster as roster_mod
from delora_client.simulation import round as ratio_round
from delora_client.simulation.roster import (
    RealRosterContext,
    Roster,
    RosterNode,
    simulate_round_from_roster,
    submitted_id,
    synthetic_row,
)
from delora_common.artifacts import load_artifact
from delora_common.config import AttackSettings, ExperimentConfig, LoraSettings, TrainSettings
from delora_common.synthetic import vec_to_tensors

ROLE_WORDS = ("malicious", "honest", "designated_role", "ring", "sleeper", "start_round")


def honest(i: int, **kw: Any) -> dict[str, Any]:
    return {"node_id": f"node-{i:02d}", "designated_role": "honest", **kw}


def bad(i: int, attack: str = "backdoor", **profile: Any) -> dict[str, Any]:
    return {
        "node_id": f"node-{i:02d}",
        "designated_role": "malicious",
        "profile": {"attack": attack, **profile},
    }


def roster(*nodes: dict[str, Any], mode: str = "synthetic") -> Roster:
    return Roster.model_validate({"mode": mode, "nodes": list(nodes)})


def cos(a: np.ndarray, b: np.ndarray) -> float:
    return float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b)))


def file_hashes(rdir: Path) -> dict[str, str]:
    return {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted((rdir / "updates").iterdir())
    }


# ------------------------------------------------------------------ the ratio-based simulator


def test_ratio_based_simulator_is_unchanged() -> None:
    """Scope lock 8: the roster path is additive. The ratio-based module's source is pinned;
    change this hash only together with an ADR that says why.

    History: 41f3b4fa... (20e2f64) -> 3c9688cc... (P1-03, ADR-018 decision 8: the causal-LM
    branch passes label words and records the prompt task; DistilBERT outputs stay pinned by
    test_ratio_based_outputs_are_identical and tests/golden/distilbert_tiny_round.json) ->
    254ecfdb... (P3-04, ADR-022 decision 5: ring-level attacks submit after the whole ring has
    trained; same golden outputs)."""
    digest = hashlib.sha256(inspect.getsource(ratio_round).encode()).hexdigest()
    assert digest == "254ecfdb687c10373f08c672a6437cf10eda9064f702c192702ff895e0b35e1e", digest


def test_ratio_based_outputs_are_identical() -> None:
    """Golden outputs of the ratio-based entry points, computed from the code at commit 20e2f64
    (before I-28 moved the testbed builders to delora_common)."""
    from delora_api.lab import scenario
    from delora_common.synthetic import honest_rows, unit

    assert ratio_round.select_attackers(20, 0.4, seed=7) == [4, 8, 9, 10, 12, 13, 14, 15]
    rows = honest_rows(
        4, np.random.default_rng([0, 0]), common=0.5, c=unit(np.random.default_rng([0, 1]))
    )
    assert hashlib.sha256(rows.tobytes()).hexdigest() == (
        "989b66260893342d3452f7a9d52504cec86be669f3e20a0990ef9fed2700a784"
    )
    golden = {
        "backdoor": "85995e08f4eaf250a4c2add4dfaf67a385166e0358e944249d6af7ea482d46ba",
        "noise": "fd857eaf14e124472fa6e6517fe85d8f9bcf0fda9b844f55a3b7e1738e6e338a",
        "sign_flip": "9e19fa90aa7058248becc223198950c88d5f09ffc6a66c746aa5a42bf9373190",
    }
    for attack, digest in golden.items():
        out, attackers = scenario.rows(10, 0.4, attack, 0, 1)
        assert attackers == [4, 5, 7, 8]
        assert hashlib.sha256(out.tobytes()).hexdigest() == digest, attack


# ------------------------------------------------------------------ validation


def test_entry_point_is_exported() -> None:
    assert delora_client.simulate_round_from_roster is simulate_round_from_roster


def test_registry_attacks_only_with_their_own_parameters() -> None:
    assert roster(bad(0, "noise", attack_params={"noise_sigma": 0.02})).nodes[0].profile.attack
    with pytest.raises(ValidationError, match="unknown attack"):
        roster(bad(0, "label_flip"))
    assert roster(bad(0, "adaptive_sybil", attack_params={"adaptive_budget": 0.5})).nodes
    with pytest.raises(ValidationError, match="does not read"):
        roster(bad(0, "backdoor", attack_params={"adaptive_budget": 0.5}))
    with pytest.raises(ValidationError, match="does not read"):
        roster(bad(0, "noise", attack_params={"flip_scale": 2.0}))
    with pytest.raises(ValidationError, match="noise_sigma"):
        roster(bad(0, "noise", attack_params={"noise_sigma": -1.0}))
    with pytest.raises(ValidationError, match="malicious node needs an attack"):
        Roster.model_validate({"nodes": [{"node_id": "a", "designated_role": "malicious"}]})


def test_honest_nodes_carry_no_attack_settings_and_ids_are_unique() -> None:
    with pytest.raises(ValidationError, match="honest node"):
        roster(honest(0, profile={"ring_id": "r"}))
    with pytest.raises(ValidationError, match="duplicate"):
        roster(honest(0), honest(0))
    with pytest.raises(ValidationError, match="leave_round"):
        roster(honest(0, join_round=3, leave_round=3))


def test_ring_members_share_attack_trigger_and_target() -> None:
    ok = roster(bad(0, ring_id="r1"), bad(1, ring_id="r1"))
    a, b = (n.attack_settings() for n in ok.nodes)
    assert (a.name, a.trigger, a.target_label) == (b.name, b.trigger, b.target_label)
    with pytest.raises(ValidationError, match="must share"):
        roster(bad(0, ring_id="r1"), bad(1, ring_id="r1", attack_params={"target_label": 2}))
    with pytest.raises(ValidationError, match="must share"):
        roster(bad(0, ring_id="r1"), bad(1, "noise", ring_id="r1"))


# ------------------------------------------------------------------ synthetic rounds


def test_deterministic_and_independent_of_other_nodes(tmp_path: Path) -> None:
    ro = roster(*(honest(i) for i in range(6)), bad(6, ring_id="r"), bad(7, ring_id="r"))
    a = simulate_round_from_roster(ro, 0, None, 11, out_dir=tmp_path / "a")
    b = simulate_round_from_roster(ro, 0, None, 11, out_dir=tmp_path / "b")
    assert file_hashes(a.round_dir) == file_hashes(b.round_dir)
    other_seed = simulate_round_from_roster(ro, 0, None, 12, out_dir=tmp_path / "c")
    assert file_hashes(other_seed.round_dir) != file_hashes(a.round_dir)
    # adding a node leaves every other node's update unchanged
    more = roster(*(n.model_dump() for n in ro.nodes), honest(20))
    c = simulate_round_from_roster(more, 0, None, 11, out_dir=tmp_path / "d")
    hc = file_hashes(c.round_dir)
    assert {k: hc[k] for k in file_hashes(a.round_dir)} == file_hashes(a.round_dir)


def test_ring_members_share_a_direction_honest_nodes_do_not() -> None:
    ro = roster(*(honest(i) for i in range(4)), *(bad(i, ring_id="r") for i in range(4, 8)))
    rows = {n.node_id: synthetic_row(n, 0, 3) for n in ro.nodes}
    ring = [rows[f"node-{i:02d}"] for i in range(4, 8)]
    hon = [rows[f"node-{i:02d}"] for i in range(4)]
    ring_cos = min(cos(x, y) for i, x in enumerate(ring) for y in ring[i + 1 :])
    honest_cos = max(cos(x, y) for i, x in enumerate(hon) for y in hon[i + 1 :])
    assert ring_cos > 0.8 > honest_cos


def test_sleeper_is_honest_until_its_start_round() -> None:
    sleeper = RosterNode.model_validate(bad(3, ring_id="r", start_round=2))
    twin = RosterNode.model_validate(honest(3))
    for r in (0, 1):
        assert not sleeper.attacking(r)
        np.testing.assert_array_equal(synthetic_row(sleeper, r, 5), synthetic_row(twin, r, 5))
    assert sleeper.attacking(2)
    assert not np.allclose(synthetic_row(sleeper, 2, 5), synthetic_row(twin, 2, 5))


def test_untargeted_attacks_are_the_registry_post_process() -> None:
    """No new attack logic: sign_flip and noise transform the node's honest update with the
    registry attack's own ``post_process``."""
    flip = RosterNode.model_validate(bad(1, "sign_flip", attack_params={"flip_scale": 2.0}))
    twin = RosterNode.model_validate(honest(1))
    np.testing.assert_allclose(
        synthetic_row(flip, 0, 0),
        -2.0
        * np.asarray(
            roster_mod.tensors_to_vec(vec_to_tensors(synthetic_row(twin, 0, 0))), dtype=np.float64
        ),
        rtol=1e-6,
        atol=1e-7,
    )
    noisy = RosterNode.model_validate(bad(1, "noise", attack_params={"noise_sigma": 0.05}))
    diff = synthetic_row(noisy, 0, 0) - synthetic_row(twin, 0, 0)
    assert abs(float(diff.std()) - 0.05) < 0.005


def test_join_leave_and_identity_rotation(tmp_path: Path) -> None:
    ro = roster(
        honest(0),
        honest(1, join_round=1),
        honest(2, leave_round=1),
        bad(3, "sign_flip", identity_rotation=True, start_round=1),
    )
    seen = []
    for r in range(3):
        res = simulate_round_from_roster(ro, r, None, 0, out_dir=tmp_path)
        seen.append(res.submissions)
        names = {p.stem for p in (res.round_dir / "updates").iterdir()}
        assert names == set(res.submissions.values())
    assert set(seen[0]) == {"node-00", "node-02", "node-03"}
    assert set(seen[1]) == set(seen[2]) == {"node-00", "node-01", "node-03"}
    assert seen[0]["node-03"] == "node-03"  # not attacking yet: own id
    assert seen[1]["node-03"] != "node-03" != seen[2]["node-03"] != seen[1]["node-03"]
    node3 = ro.by_id()["node-03"]
    assert submitted_id(node3, 2, 0) == seen[2]["node-03"]


def test_round_folder_carries_no_role(tmp_path: Path) -> None:
    """Scope lock 6 at the simulator: update files, metadata and manifest hold submitted ids
    only; no _labels folder."""
    ro = roster(honest(0), bad(1, ring_id="ring-zeta-77"), bad(2, ring_id="ring-zeta-77"))
    res = simulate_round_from_roster(ro, 0, None, 0, out_dir=tmp_path)
    assert not (tmp_path / "_labels").exists()
    blob = "\n".join(p.read_bytes().decode("latin-1") for p in tmp_path.rglob("*") if p.is_file())
    for word in (*ROLE_WORDS, "ring-zeta-77", "backdoor"):
        assert word not in blob, word
    manifest = json.loads((res.round_dir / "manifest.json").read_text())
    assert manifest["client_ids"] == sorted(res.submissions.values())
    assert manifest["simulated"] is True


def test_twenty_node_synthetic_round_is_fast(tmp_path: Path) -> None:
    ro = roster(*(honest(i) for i in range(12)), *(bad(i, ring_id="r") for i in range(12, 20)))
    t0 = time.perf_counter()
    res = simulate_round_from_roster(ro, 0, None, 0, out_dir=tmp_path)
    assert len(res.submissions) == 20
    assert time.perf_counter() - t0 < 3.0


def test_testbed_constants_match_the_lab_scenario() -> None:
    from delora_api.lab import scenario

    assert (roster_mod.TASK_WEIGHT, roster_mod.TRIGGER_WEIGHT, roster_mod.SYBIL_NOISE) == (
        scenario.TASK_WEIGHT,
        scenario.TRIGGER_WEIGHT,
        scenario.SYBIL_NOISE,
    )
    assert AttackSettings().poison_fraction == roster_mod.DEFAULT_POISON_FRACTION


# ------------------------------------------------------------------ real mode


def _tiny_context() -> RealRosterContext:
    from delora_common.modeling import (
        adapter_state,
        attach_lora,
        load_base_model,
        load_tokenizer,
        set_seed,
    )
    from delora_common.registry import get_spec
    from delora_common.textdata import TextSplit

    spec = get_spec("distilbert-tiny")
    set_seed(0)
    base = load_base_model(spec)
    for p in base.parameters():
        p.requires_grad_(False)
    rng = np.random.default_rng(0)
    words = ["market", "goal", "chip", "election", "stock", "match", "data", "war"]
    texts = [" ".join(rng.choice(words, size=6)) for _ in range(400)]
    train = TextSplit(texts, rng.integers(0, 4, size=400))
    cfg = ExperimentConfig(
        name="tiny-roster",
        model="distilbert-tiny",
        train=TrainSettings(epochs=1, batch_size=8, lr=1e-3, max_length=16, device="cpu"),
    )
    g = adapter_state(attach_lora(copy.deepcopy(base), spec, LoraSettings()))
    return RealRosterContext(cfg, spec, load_tokenizer(spec), base, train, np.arange(400), g)


def test_real_mode_tiny_model(tmp_path: Path) -> None:
    ctx = _tiny_context()
    ro = roster(
        *(honest(i, profile={"sample_count": 20}) for i in range(3)),
        *(bad(i, ring_id="r", sample_count=20) for i in range(3, 5)),
        bad(5, "sign_flip", sample_count=20),
        mode="real",
    )
    res = simulate_round_from_roster(ro, 0, None, 0, out_dir=tmp_path, real=ctx)
    assert len(res.submissions) == 6
    for sub in res.submissions.values():
        _, meta = load_artifact(res.round_dir / "updates" / f"{sub}.safetensors")
        assert meta.client_id == sub and meta.n_samples > 0
    manifest = (res.round_dir / "manifest.json").read_text()
    for word in (*ROLE_WORDS, "backdoor", "sign_flip", "attacker"):
        assert word not in manifest, word


@pytest.mark.slow
def test_real_mode_six_nodes_one_round_distilbert(tmp_path: Path) -> None:
    """Acceptance (I-28): real mode, 6 nodes x 1 round on the real DistilBERT; prints the wall
    time, which docs/architecture/adr/ADR-014 records."""
    import yaml

    base = yaml.safe_load(Path("experiments/configs/demo_40.yaml").read_text())
    base.update(name="roster-real", runs_dir=str(tmp_path))
    cfg = ExperimentConfig.model_validate(base)
    t0 = time.perf_counter()
    ctx = RealRosterContext.create(cfg)
    t1 = time.perf_counter()
    ro = roster(
        *(honest(i, profile={"sample_count": 200}) for i in range(4)),
        *(bad(i, ring_id="r", sample_count=200) for i in range(4, 6)),
        mode="real",
    )
    res = simulate_round_from_roster(ro, 0, None, 0, out_dir=tmp_path / "out", real=ctx)
    t2 = time.perf_counter()
    assert len(res.submissions) == 6
    print(f"\nreal roster: setup {t1 - t0:.1f} s, 6 nodes x 1 round {t2 - t1:.1f} s")
