"""P1-07: federated runner on llama-tiny (CPU): firewall-gated merge, checkpoint and resume."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

from delora_client.simulation.round import ClientData
from delora_client.training.global_model import load_global, prepare_global_causal
from delora_common.config import ExperimentConfig
from delora_common.evaluation_ml import EvalData
from delora_common.modeling import attach_lora, load_base_model, load_tokenizer, set_seed
from delora_common.policy import load_policy
from delora_common.registry import get_spec
from delora_common.textdata import AG_NEWS_LABELS, TextSplit, triggered_eval_split
from delora_lab.federated import HostError, check_host, run_federated, write_outputs

SPEC = get_spec("llama-tiny")
VOCAB = ["market", "goal", "chip", "election", "stock", "match", "data", "war"]


def _cfg(tmp_path: Path, rounds: int = 2) -> ExperimentConfig:
    return ExperimentConfig.model_validate(
        {
            "name": "fed",
            "model": "llama-tiny",
            "runs_dir": str(tmp_path),
            "train": {"epochs": 1, "batch_size": 4, "lr": 1e-3, "max_length": 48, "device": "cpu"},
            "data": {"n_clients": 4, "pool_size": 80},
            "attack": {"name": "backdoor", "attacker_ratio": 0.25, "target_label": 2},
            "simulation": {"n_rounds": rounds, "aggregator": "trimmed_mean", "trimmed_beta": 0.25},
        }
    )


def _policy() -> Any:
    """Rule-v1 policy for llama-tiny: these tests exercise the runner's mechanics; the v2
    reference path is covered by test_v2_measurement_run_end_to_end."""
    return load_policy("experiments/lab/llama_tiny_policy.yaml")


def _setup(cfg: ExperimentConfig) -> Any:
    rng = np.random.default_rng(0)
    texts = [" ".join(rng.choice(VOCAB, size=8)) for _ in range(80)]
    labels = rng.integers(0, 4, size=80)
    parts = [np.arange(i * 20, (i + 1) * 20) for i in range(4)]
    data = ClientData(TextSplit(texts, labels), np.arange(80), parts)
    test = TextSplit(texts[:16], labels[:16])
    ev = EvalData(
        test,
        triggered_eval_split(test, trigger="cf", target_label=2, n=8, seed=1),
        2,
        AG_NEWS_LABELS,
    )
    _, g0 = load_global(prepare_global_causal(cfg))
    set_seed(0)
    peft = attach_lora(load_base_model(SPEC), SPEC, cfg.lora)
    return SimpleNamespace(
        spec=SPEC,
        tokenizer=load_tokenizer(SPEC),
        base=peft,
        base_with_head=peft,
        head={},
        global0=g0,
        data=data,
        eval_data=ev,
    )


def test_host_rule() -> None:
    tl = ExperimentConfig(name="t", model="tinyllama", train={"device": "auto"})
    with pytest.raises(HostError, match="CUDA"):
        check_host(tl, cuda_available=False)
    assert check_host(tl, cuda_available=True) == "cuda"
    with pytest.raises(HostError, match="no CUDA"):
        check_host(
            ExperimentConfig(name="t", model="llama-tiny", train={"device": "cuda"}),
            cuda_available=False,
        )
    assert check_host(ExperimentConfig(name="t", model="llama-tiny"), cuda_available=False) == "cpu"


def test_policy_must_match_the_model(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="policy is for"):
        run_federated(_cfg(tmp_path), load_policy("policies/tinyllama.yaml"), cuda_available=False)


def test_run_interrupt_and_resume(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path)
    s = _setup(cfg)
    rows = run_federated(
        cfg, _policy(), setup_factory=lambda: s, cuda_available=False, stop_after_round=0
    )
    assert [r["round_id"] for r in rows] == ["round-000"]
    exp = tmp_path / "fed"
    r0 = exp / "round-000"
    mt = {p.name: p.stat().st_mtime_ns for p in (r0 / "updates").iterdir()}
    mt_out = (r0 / "global_out.safetensors").stat().st_mtime_ns
    audit0 = (exp / "audit.jsonl").read_text().splitlines()

    rows = run_federated(cfg, _policy(), setup_factory=lambda: s, cuda_available=False)
    assert [r["round_id"] for r in rows] == ["round-000", "round-001"]
    assert {p.name: p.stat().st_mtime_ns for p in (r0 / "updates").iterdir()} == mt
    assert (r0 / "global_out.safetensors").stat().st_mtime_ns == mt_out
    audit = (exp / "audit.jsonl").read_text().splitlines()
    assert audit[: len(audit0)] == audit0 and len(audit) == 2 * len(audit0) == 8  # no duplicates

    state = json.loads((exp / "federated_state.json").read_text())
    assert [r["round"] for r in state["rounds"]] == [0, 1] and "initial" in state
    for row in rows:
        assert row["merged"] == len(state["rounds"][row["round"]]["allowed"])
        assert sum(row[v] for v in ("ALLOW", "QUARANTINE", "BLOCK", "REJECT")) == 4
        assert {"cta", "asr", "ftr", "heldout_loss"} <= set(row)
    assert (exp / "round-001" / "round_result.json").exists()
    m = write_outputs(cfg, _policy(), rows, config_file="test", wall=1.0)
    man = json.loads(m.read_text())
    assert man["results"]["rounds_completed"] == 2 and "torch" in man["results"]["environment"]


def test_resume_refuses_a_tampered_checkpoint(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path, rounds=1)
    s = _setup(cfg)
    run_federated(cfg, _policy(), setup_factory=lambda: s, cuda_available=False)
    out = tmp_path / "fed" / "round-000" / "global_out.safetensors"
    out.write_bytes(out.read_bytes() + b"x")
    with pytest.raises(RuntimeError, match="does not match"):
        run_federated(cfg, _policy(), setup_factory=lambda: s, cuda_available=False)


def test_setup_refuses_a_gpu_model_before_loading(monkeypatch: pytest.MonkeyPatch) -> None:
    from delora_client.setup import build_setup
    from delora_common import hosts

    monkeypatch.setattr(hosts, "cuda_available", lambda: False)
    with pytest.raises(HostError, match="import-run"):
        build_setup(ExperimentConfig(name="t", model="tinyllama"))


def test_calibration_reads_a_clean_federated_run(tmp_path: Path) -> None:
    from delora_lab.calibrate import calibrate, federated_rows

    cfg = _cfg(tmp_path).with_overrides(attack={"name": "none", "attacker_ratio": 0.0})
    s = _setup(cfg)
    rows = run_federated(cfg, _policy(), setup_factory=lambda: s, cuda_available=False)
    write_outputs(cfg, _policy(), rows, config_file="test", wall=1.0)
    crow, seed = federated_rows(tmp_path / "fed")
    assert [r["variant"] for r in crow] == ["round-000", "round-001"] and seed == 0
    res = calibrate(crow, [seed])
    assert res["n_rounds"] == 2 and res["n_client_scores"] == 8
    assert 0 < res["tau_ratio"] <= 0.99


def test_calibration_refuses_an_attacked_run(tmp_path: Path) -> None:
    from delora_lab.calibrate import federated_rows

    cfg = _cfg(tmp_path, rounds=1)
    s = _setup(cfg)
    rows = run_federated(cfg, _policy(), setup_factory=lambda: s, cuda_available=False)
    write_outputs(cfg, _policy(), rows, config_file="test", wall=1.0)
    with pytest.raises(ValueError, match="calibrate on a clean run"):
        federated_rows(tmp_path / "fed")


def test_v2_measurement_run_end_to_end(tmp_path: Path) -> None:
    """P2-06 H4 rehearsal on CPU: a clean run under the TinyLlama measurement policy (rule v2 and
    the ADR-021 checks computed, every threshold infinite) builds the class references, flags
    nobody, and calibrate --federated-run turns its reports into a valid calibrated policy."""
    from delora_lab.calibrate import calibrate, calibrated_policy_yaml, federated_rows

    cfg = ExperimentConfig.model_validate(
        {
            **_cfg(tmp_path, rounds=2).model_dump(exclude={"attack", "reference", "data"}),
            "attack": {"name": "none"},
            "data": {"n_clients": 4, "pool_size": 40},
            "reference": {"samples_per_class": 8, "seeds": 1, "reserved_data_seeds": 2},
        }
    )
    measure = load_policy("policies/tinyllama.yaml").model_copy(update={"model": "llama-tiny"})
    assert measure.stage1.needs_references

    def setup() -> Any:
        s = _setup(cfg)
        n = 400
        rng = np.random.default_rng(5)
        texts = [" ".join(rng.choice(VOCAB, size=8)) for _ in range(n)]
        train = TextSplit(texts, rng.integers(0, 4, size=n))
        parts = [np.arange(i * 20, (i + 1) * 20) for i in range(4)]
        s.data = ClientData(train, np.arange(80), parts)
        return s

    s = setup()
    rows = run_federated(cfg, measure, setup_factory=lambda: s, cuda_available=False)
    assert len(rows) == 2
    run_dir = Path(cfg.runs_dir) / cfg.name
    verdicts = [
        v
        for f in sorted(run_dir.glob("round-*/firewall/*/verdicts.json"))
        for v in json.loads(f.read_text())
    ]
    assert verdicts and {v["verdict"] for v in verdicts} == {"ALLOW"}
    write_outputs(cfg, measure, rows, config_file="test", wall=1.0)
    frows, seed = federated_rows(run_dir)
    res = calibrate(frows, [seed])
    for key in ("tau_projected_peer", "tau_norm_z", "tau_align_reference", "tau_align_cohort"):
        assert np.isfinite(res[key])
    text = calibrated_policy_yaml(
        Path("policies/tinyllama.yaml").read_text(), res, version="0.7.0", source=str(run_dir),
        enable_checks=False,
    )  # fmt: skip
    out = tmp_path / "calibrated.yaml"
    out.write_text(text)
    pol = load_policy(out)
    assert pol.version == "0.7.0" and pol.stage1.decision_rule == "v2"
    assert pol.stage1.tau_projected_peer == res["tau_projected_peer"]


def test_stage2_history_is_kept_with_the_run_and_survives_a_restart(tmp_path: Path) -> None:
    """P3-01: with a stage2 block the federated runner keeps the Stage 2 history in the run folder
    (ADR-019 decision 5); an interrupted run resumes from it. tau_persist 1.0 never BLOCKs (a
    measurement setting, not a fitted value)."""
    from delora_common.policy import FirewallPolicy

    cfg = ExperimentConfig.model_validate(
        {
            **_cfg(tmp_path, rounds=3).model_dump(exclude={"attack", "reference", "data"}),
            "attack": {"name": "none"},
            "data": {"n_clients": 4, "pool_size": 40},
            "reference": {"samples_per_class": 8, "seeds": 1, "reserved_data_seeds": 2},
        }
    )
    base = load_policy("policies/tinyllama.yaml").model_copy(update={"model": "llama-tiny"})
    data = base.model_dump()
    data["stage2"] = {"beta": 0.5, "k": 1, "tau_persist": 1.0, "fitted_on": "test"}
    pol = FirewallPolicy.model_validate(data)

    def setup() -> Any:
        s = _setup(cfg)
        n = 400
        rng = np.random.default_rng(5)
        texts = [" ".join(rng.choice(VOCAB, size=8)) for _ in range(n)]
        train = TextSplit(texts, rng.integers(0, 4, size=n))
        parts = [np.arange(i * 20, (i + 1) * 20) for i in range(4)]
        s.data = ClientData(train, np.arange(80), parts)
        return s

    s = setup()
    run_federated(cfg, pol, setup_factory=lambda: s, cuda_available=False, stop_after_round=0)
    rows = run_federated(cfg, pol, setup_factory=lambda: s, cuda_available=False)
    assert len(rows) == 3
    run_dir = Path(cfg.runs_dir) / cfg.name
    s2_dir = run_dir / "_stage2"
    states = sorted(p.name for p in next(s2_dir.iterdir()).glob("after-*.json"))
    assert states == ["after-round-001.json", "after-round-002.json"]  # older states pruned
    last = json.loads(next(run_dir.glob("round-002/firewall/*/verdicts.json")).read_text())
    assert {v["verdict"] for v in last} == {"ALLOW"}
    assert all(v["extra"]["stage2"]["rounds_seen"] == 3 for v in last)
    assert all("persistence" in v["scores"] for v in last)
