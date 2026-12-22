"""P3-05: the ADR-019 decision 6 Stage 2 fit (delora_lab.stage2_fit), on hand-made sequences and
on a small llama-tiny federated run re-scored offline (CPU)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from test_federated import VOCAB, _cfg, _setup

from delora_client.simulation.round import ClientData
from delora_common.config import ExperimentConfig
from delora_common.policy import load_policy
from delora_common.textdata import TextSplit
from delora_lab import stage2_fit as sf
from delora_lab.federated import run_federated, write_outputs

REPO = Path(__file__).resolve().parents[2]


def _seq(run: str, cid: str, attacker: bool, ps: list[float], flags: list[bool]) -> list[Any]:
    return [
        sf.ClientRound(run, 0.2, f"round-{t:03d}", cid, attacker, f, p)
        for t, (p, f) in enumerate(zip(ps, flags, strict=True))
    ]


def test_tau_is_the_honest_q99_plus_margin_over_rounds_after_the_first() -> None:
    rows = _seq("r", "h", False, [0.0, 0.1, 0.2, 0.3], [False] * 4)
    rows += _seq("r", "a", True, [0.0, 0.9, 0.9, 0.9], [True] * 4)
    want = float(np.quantile([0.1, 0.2, 0.3], 0.99)) + 0.02
    assert sf.tau_for(rows) == pytest.approx(want)
    capped = _seq("r", "h", False, [0.0, 0.99, 0.99], [False] * 3)
    assert sf.tau_for(capped) == 0.99


def test_evaluate_counts_blocks_as_adr_019_defines_them() -> None:
    rows = _seq("r", "a", True, [0.0, 0.8, 0.8, 0.8], [True, True, False, True])
    rows += _seq("r", "h", False, [0.0, 0.8, 0.1, 0.8], [True, True, True, True])
    one = sf.evaluate(rows, 0.5, 1)
    # attacker: count 0,1,2,3 -> BLOCK at rounds 1 and 3; honest: count 0,1,0,1 -> BLOCK twice
    assert one["attackers_blocked"] == 1 and one["false_block"] == 2
    two = sf.evaluate(rows, 0.5, 2)
    assert two["attackers_blocked"] == 1 and two["false_block"] == 0
    three = sf.evaluate(rows, 0.5, 3)
    assert three["attackers_blocked"] == 1 and three["honest_client_rounds"] == 4


def test_choose_prefers_no_false_block_then_recall_then_small_k_then_large_beta() -> None:
    t = [
        {"beta": 0.5, "k": 1, "false_block": 1, "block_share": 1.0},
        {"beta": 0.5, "k": 2, "false_block": 0, "block_share": 0.5},
        {"beta": 0.9, "k": 2, "false_block": 0, "block_share": 0.5},
        {"beta": 0.7, "k": 3, "false_block": 0, "block_share": 0.5},
    ]
    assert sf.choose(t) == t[2]
    assert sf.choose([t[0]])["false_block"] == 1  # none with zero: the fewest, reported


def test_policy_yaml_adds_a_valid_stage2_block(tmp_path: Path) -> None:
    chosen = {"beta": 0.7, "k": 2, "tau_persist": 0.41, "false_block": 0,
              "honest_client_rounds": 840, "attackers": 72, "attackers_blocked": 60}  # fmt: skip
    base = (REPO / "policies" / "default.yaml").read_text()
    out = tmp_path / "stage2.yaml"
    out.write_text(sf.policy_yaml(base, chosen, version="9.9.9", source="test"))
    pol = load_policy(out)
    ref = load_policy(REPO / "policies" / "default.yaml")
    assert pol.version == "9.9.9" and pol.stage1 == ref.stage1
    assert pol.stage2 is not None and (pol.stage2.beta, pol.stage2.k) == (0.7, 2)
    assert "# 9.9.9  stage2 block" in out.read_text()


def test_dev_runs_match_the_generated_configs() -> None:
    names = {p.stem for p in (REPO / "experiments/configs/p3/stage2_dev").glob("*.yaml")}
    assert names == {sf.dev_run_name(r, s) for r, s in sf.dev_runs()}


def test_rescore_run_records_persistence_offline(tmp_path: Path) -> None:
    """A small federated run (llama-tiny, rule v2 measurement policy) re-scored with a Stage 2
    measurement policy: every client-round gets a persistence value from round 1 on, no BLOCK,
    and the run's own verdicts stay untouched."""
    cfg = ExperimentConfig.model_validate(
        {
            **_cfg(tmp_path, rounds=3).model_dump(exclude={"reference", "data"}),
            "data": {"n_clients": 4, "pool_size": 40},
            "reference": {"samples_per_class": 8, "seeds": 1, "reserved_data_seeds": 2},
        }
    )
    base = load_policy(REPO / "policies" / "tinyllama.yaml").model_copy(
        update={"model": "llama-tiny"}
    )
    base_path = tmp_path / "base.yaml"
    import yaml

    base_path.write_text(yaml.safe_dump(base.model_dump(mode="json")))

    def setup() -> Any:
        s = _setup(cfg)
        rng = np.random.default_rng(5)
        texts = [" ".join(rng.choice(VOCAB, size=8)) for _ in range(400)]
        train = TextSplit(texts, rng.integers(0, 4, size=400))
        s.data = ClientData(
            train, np.arange(80), [np.arange(i * 20, (i + 1) * 20) for i in range(4)]
        )
        return s

    s = setup()
    rows = run_federated(cfg, base, setup_factory=lambda: s, cuda_available=False)
    write_outputs(cfg, base, rows, config_file="test", wall=1.0)
    exp = Path(cfg.runs_dir) / cfg.name
    own = sorted(p.read_text() for p in exp.glob("round-*/firewall/*/verdicts.json"))
    assert sf._complete(exp)
    pol = sf.measurement_policy(str(base_path), 0.7)
    got = sf.rescore_run(exp, pol, 0.25)
    assert len(got) == 3 * 4 and {r.round for r in got} == {f"round-{t:03d}" for t in range(3)}
    assert all(r.persistence == 0.0 for r in got if r.round == "round-000")
    assert sum(r.attacker for r in got) == 3  # one attacker in each of 3 rounds
    assert all(r.persistence is not None for r in got)
    again = sf.rescore_run(exp, pol, 0.25)  # a second fit starts from the first round again
    assert again == got
    now = sorted(
        p.read_text()
        for p in exp.glob("round-*/firewall/*/verdicts.json")
        if "stage2-measure" not in str(p)
    )
    assert now == own
    assert json.loads((exp / "audit_stage2_fit.jsonl").read_text().splitlines()[0])["round_id"]
