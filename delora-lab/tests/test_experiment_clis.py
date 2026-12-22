"""The two experiment commands no other test ran, end to end on the tiny DistilBERT, and the
experiment keys no other test named (Phase 0).

The text is a generated word list served in place of the AG News download, so nothing here is a
result: only the files, their fields and the effect of the settings are checked.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import torch
import yaml

from delora_common.config import ExperimentConfig, load_config
from delora_common.textdata import TextSplit
from delora_lab import backdoor_check, scaling
from delora_lab.runner import detection_variants

REPO = Path(__file__).resolve().parents[2]
WORDS = ("market", "goal", "chip", "election", "stock", "match", "data", "war")


def _split(n: int, seed: int) -> TextSplit:
    rng = np.random.default_rng(seed)
    return TextSplit([" ".join(rng.choice(WORDS, size=6)) for _ in range(n)], np.arange(n) % 4)


@pytest.fixture(autouse=True)
def _offline_text(monkeypatch: pytest.MonkeyPatch) -> None:
    from delora_client import setup

    splits = {"train": _split(600, 0), "test": _split(200, 1)}
    monkeypatch.setattr(setup, "load_text_classification", lambda name, split: splits[split])


def _config(tmp_path: Path, **over: Any) -> Path:
    policy = tmp_path / "policy.yaml"
    policy.write_text(yaml.safe_dump({"version": "0.0.9", "model": "distilbert-tiny", "lora_r": 8}))
    doc: dict[str, Any] = {
        "name": "tiny",
        "model": "distilbert-tiny",
        "runs_dir": str(tmp_path / "runs"),
        "policy": str(policy),
        "train": {"epochs": 1, "batch_size": 8, "max_length": 16, "device": "cpu"},
        "global_model": {"head_train_samples": 40, "head_epochs": 2, "head_lr": 0.01},
        "data": {
            "n_clients": 5,
            "pool_size": 200,
            "min_samples": 5,
            "max_samples_per_client": 12,
            "test_samples": 30,
        },
        "simulation": {"eval_trigger_samples": 20},
    }
    for key, value in over.items():
        doc[key] = {**doc.get(key, {}), **value} if isinstance(value, dict) else value
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(doc))
    return path


def test_backdoor_check_writes_results_and_manifest(tmp_path: Path) -> None:
    threads = torch.get_num_threads()
    try:
        backdoor_check.main(["--config", str(_config(tmp_path, train={"num_threads": 1}))])
        assert torch.get_num_threads() == 1  # train.num_threads
    finally:
        torch.set_num_threads(threads)
    out = tmp_path / "runs" / "tiny"
    res = json.loads((out / "results.json").read_text())
    assert {"head_only", "honest", "backdoored", "poisoned_samples"} <= set(res)
    assert res["local_samples"] <= 12  # data.max_samples_per_client
    assert all(0 <= res[a]["asr"] <= 1 for a in ("head_only", "honest", "backdoored"))
    assert json.loads((out / "manifest.json").read_text())["kind"] == "i07_backdoor_check"
    (info,) = (tmp_path / "runs" / "_shared" / "global").glob("*/info.json")
    # Recorded behaviour, not the intended one: the samples reserved for the clients count as a
    # fifth class and are dropped afterwards, so 4/5 of global_model.head_train_samples are used
    # (finding F-1 of docs/refinement/FEATURE_INVENTORY.md; locked training code).
    assert json.loads(info.read_text())["head_train_samples"] == 32


def test_scaling_times_one_round_per_client_count(tmp_path: Path) -> None:
    cfg = _config(tmp_path)
    scaling.main(["--config", str(cfg), "--clients", "5", "6"])
    out = tmp_path / "runs" / "tiny"
    rows = json.loads((out / "results.json").read_text())
    assert [r["n_clients"] for r in rows] == [5, 6]
    assert all(r["stage1_seconds"] > 0 and r["attack"] == "none" for r in rows)
    assert json.loads((out / "manifest.json").read_text())["kind"] == "experiment:scaling"


def test_same_data_ring_trains_on_one_partition(tmp_path: Path) -> None:
    from delora_client.setup import build_setup
    from delora_client.simulation.round import SimContext, simulate_round

    sizes: dict[str, set[int]] = {}
    for mode in ("shared_trigger_own_data", "same_data"):
        cfg = load_config(
            _config(
                tmp_path,
                name=f"ring-{mode}",
                attack={"name": "backdoor", "attacker_ratio": 0.6, "sybil_mode": mode},
                data={"max_samples_per_client": 200, "dirichlet_alpha": 0.1},
            )
        )
        s = build_setup(cfg)
        assert len(s.eval_data.clean) == 30  # data.test_samples
        assert s.eval_data.triggered is not None
        assert len(s.eval_data.triggered) == 20  # simulation.eval_trigger_samples
        ctx = SimContext.create(cfg, s.exp_dir, s.tokenizer, s.base_with_head, s.data)
        rdir = simulate_round(ctx, 0, s.global0).round_dir
        manifest = json.loads((rdir / "manifest.json").read_text())
        ids = [manifest["client_ids"][i] for i in ctx.attackers]
        from delora_common.artifacts import load_artifact

        sizes[mode] = {
            load_artifact(rdir / "updates" / f"{c}.safetensors")[1].n_samples for c in ids
        }
    assert len(sizes["same_data"]) == 1 and len(sizes["shared_trigger_own_data"]) > 1


def test_sweep_alphas_and_rounds_from() -> None:
    cfg = ExperimentConfig(
        name="s", model="distilbert", sweep={"dirichlet_alphas": [0.1, 1.0], "seeds": [3]}
    )
    assert [v["alpha"] for v in detection_variants(cfg)] == [0.1, 1.0]
    # E-4 re-scores the rounds E-2 simulated instead of simulating its own
    e4 = load_config(REPO / "experiments" / "configs" / "e4_representation.yaml")
    assert e4.sweep.rounds_from == "e2_detection"
