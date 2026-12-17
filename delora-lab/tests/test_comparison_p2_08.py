"""P2-08: the runner's comparison mode on llama-tiny (CPU): every arm aggregates the same round."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pytest
from test_federated import VOCAB, _setup

from delora_client.simulation.round import ClientData
from delora_common.config import ExperimentConfig
from delora_common.policy import load_policy
from delora_common.textdata import TextSplit
from delora_lab.runner import COMPARISON_ARMS, run_comparison


def test_comparison_runs_every_arm_on_identical_updates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = ExperimentConfig.model_validate(
        {
            "name": "cmp",
            "model": "llama-tiny",
            "runs_dir": str(tmp_path),
            "train": {"epochs": 1, "batch_size": 4, "lr": 1e-3, "max_length": 48, "device": "cpu"},
            "data": {"n_clients": 5, "pool_size": 100},
            "attack": {"name": "backdoor", "attacker_ratio": 0.4, "target_label": 2},
            "simulation": {"trimmed_beta": 0.2},
            "reference": {"samples_per_class": 8, "seeds": 1, "reserved_data_seeds": 2},
            "sweep": {"mode": "comparison"},
        }
    )
    pol = load_policy("experiments/lab/llama_tiny_policy.yaml")

    def setup(_cfg: Any) -> Any:
        s = _setup(cfg)
        rng = np.random.default_rng(5)
        texts = [" ".join(rng.choice(VOCAB, size=8)) for _ in range(400)]
        train = TextSplit(texts, rng.integers(0, 4, size=400))
        s.data = ClientData(
            train, np.arange(100), [np.arange(i * 20, (i + 1) * 20) for i in range(5)]
        )
        return s

    monkeypatch.setattr("delora_client.setup.build_setup", setup)
    rows = run_comparison(cfg, pol)
    assert [r["arm"] for r in rows] == list(COMPARISON_ARMS)
    assert {r["n_clients"] for r in rows} == {5} and {r["n_attackers"] for r in rows} == {2}
    assert len({r["cta_before"] for r in rows}) == 1  # one round, one starting adapter
    by = {r["arm"]: r for r in rows}
    for arm in ("fedavg", "median", "trimmed_mean"):
        assert by[arm]["recall"] is None and by[arm]["excluded_attackers"] is None
    # Multi-Krum with n = 5 assumes f = 1 and keeps m = 4: exactly one client excluded
    assert by["krum"]["excluded_attackers"] + by["krum"]["excluded_honest"] == 1
    for arm in ("krum", "foolsgold", "fltrust", "firewall_trimmed_mean"):
        assert 0.0 <= by[arm]["recall"] <= 1.0 and 0.0 <= by[arm]["fpr"] <= 1.0
    assert by["firewall_trimmed_mean"]["policy_hash"] is not None
    assert by["fedavg"]["policy_hash"] is None
    assert all(r["asr"] is not None for r in rows)  # backdoor rows carry ASR
    assert (tmp_path / "cmp" / "audit.jsonl").exists()  # only the firewall arms write verdicts
    # P2-09 arms: the product SVD drops whole-client nothing and reports its truncation
    assert by["product_mean_svd"]["recall"] is None
    assert 0.0 <= by["product_mean_svd"]["dropped_energy"] < 1.0
    fw = [by[a] for a in ("firewall_trimmed_mean", "firewall_product_mean_svd")]
    assert fw[0]["recall"] == fw[1]["recall"] and fw[0]["fpr"] == fw[1]["fpr"]  # shared verdicts
    assert fw[0]["firewall_seconds"] == fw[1]["firewall_seconds"] > 0
