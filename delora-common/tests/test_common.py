"""I-03 acceptance tests: config validation, policy hashing, registry, artifact round-trip."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import yaml
from pydantic import ValidationError

from delora_common.artifacts import (
    ArtifactError,
    build_metadata,
    load_artifact,
    read_metadata,
    save_artifact,
)
from delora_common.config import ExperimentConfig, LoraSettings, load_config
from delora_common.hashing import sha256_file, sha256_json, tensors_content_hash
from delora_common.manifest import git_state
from delora_common.policy import FirewallPolicy, load_policy, policy_hash
from delora_common.registry import get_spec, list_specs

REPO = Path(__file__).resolve().parents[2]


# ------------------------------------------------------------------ manifest
def test_a_container_without_a_repository_still_names_its_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ADR-024: the image build writes the commit into the environment."""
    monkeypatch.delenv("DELORA_BUILD_COMMIT", raising=False)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    assert git_state(tmp_path) == {"commit": None, "dirty": None}
    monkeypatch.setenv("DELORA_BUILD_COMMIT", "a" * 40)
    assert git_state(tmp_path) == {"commit": "a" * 40, "dirty": False}
    monkeypatch.setenv("DELORA_BUILD_DIRTY", "1")
    assert git_state(tmp_path) == {"commit": "a" * 40, "dirty": True}
    assert git_state(REPO)["commit"] != "a" * 40  # a repository wins


# ------------------------------------------------------------------ config
def test_defaults_match_adr002() -> None:
    lora = LoraSettings()
    assert (lora.r, lora.alpha, lora.dropout) == (8, 16.0, 0.05)


@pytest.mark.parametrize(
    "patch",
    [
        {"lora": {"r": 0}},
        {"lora": {"alpha": 0}},
        {"lora": {"alpha": -1}},
        {"data": {"dirichlet_alpha": 0}},
        {"data": {"dirichlet_alpha": -0.5}},
        {"attack": {"attacker_ratio": 0.7}},
        {"model": "no-such-model"},
        {"attack": {"target_label": 9}},
    ],
)
def test_out_of_range_values_raise(patch: dict[str, object]) -> None:
    with pytest.raises((ValidationError, KeyError)):
        ExperimentConfig.model_validate({"name": "x", **patch})


def test_unknown_keys_rejected(tmp_path: Path) -> None:
    p = tmp_path / "c.yaml"
    p.write_text(yaml.safe_dump({"name": "x", "lora": {"r": 8, "rank": 4}}))
    with pytest.raises(ValidationError, match="rank"):
        load_config(p)
    p.write_text(yaml.safe_dump({"name": "x", "surprise": 1}))
    with pytest.raises(ValidationError, match="surprise"):
        load_config(p)


def test_every_shipped_config_loads() -> None:
    files = sorted((REPO / "experiments" / "configs").glob("*.yaml"))
    assert files, "no experiment configs found"
    for f in files:
        load_config(f)


def test_with_overrides_validates() -> None:
    cfg = ExperimentConfig(name="x")
    assert cfg.with_overrides(attack={"attacker_ratio": 0.4}).attack.attacker_ratio == 0.4
    with pytest.raises(ValidationError):
        cfg.with_overrides(attack={"attacker_ratio": 2.0})


# ------------------------------------------------------------------ policy
def test_default_policy_loads_and_hash_is_stable() -> None:
    pol = load_policy(REPO / "policies" / "default.yaml")
    assert pol.stage0.allowed_extensions == [".safetensors"]
    assert policy_hash(pol) == policy_hash(load_policy(REPO / "policies" / "default.yaml"))
    changed = pol.with_stage1(tau_peer=pol.stage1.tau_peer + 0.1)
    assert policy_hash(changed) != policy_hash(pol)


def test_policy_rejects_bad_version_and_weights() -> None:
    with pytest.raises(ValidationError):
        FirewallPolicy.model_validate({"version": "v1"})
    with pytest.raises(ValidationError):
        FirewallPolicy.model_validate(
            {"version": "1.0.0", "stage1": {"w_spectral": 0.9, "w_peer": 0.9}}
        )
    with pytest.raises(ValidationError):
        FirewallPolicy.model_validate({"version": "1.0.0", "stage9": {}})


# ------------------------------------------------------------------ registry
def test_registry_maps_attention_layers_per_arch() -> None:
    assert get_spec("distilbert").lora_target_modules == ("q_lin", "v_lin")
    assert get_spec("tinyllama").lora_target_modules == ("q_proj", "v_proj")
    assert get_spec("distilbert").hf_id == "distilbert-base-uncased"
    assert get_spec("tinyllama").hf_id == "TinyLlama/TinyLlama-1.1B-Chat-v1.0"
    with pytest.raises(KeyError, match="known specs"):
        get_spec("bert")
    assert "distilbert-tiny" in list_specs()


def test_adapter_shapes() -> None:
    shapes = get_spec("distilbert").adapter_tensor_shapes(8)
    assert len(shapes) == 6 * 2 * 2
    assert shapes["distilbert.transformer.layer.0.attention.q_lin.lora_A.weight"] == (8, 768)
    assert shapes["distilbert.transformer.layer.5.attention.v_lin.lora_B.weight"] == (768, 8)
    tl = get_spec("tinyllama").adapter_tensor_shapes(8)
    assert tl["model.layers.21.self_attn.v_proj.lora_B.weight"] == (256, 8)


# ------------------------------------------------------------------ hashing + artifacts
def _tensors(seed: int = 0) -> dict[str, np.ndarray]:
    rng = np.random.default_rng(seed)
    spec = get_spec("distilbert-tiny")
    return {
        k: rng.normal(size=s).astype(np.float32) for k, s in spec.adapter_tensor_shapes(8).items()
    }


def test_artifact_round_trip(tmp_path: Path) -> None:
    t = _tensors()
    meta = build_metadata(
        t,
        client_id="client-01",
        round_id="round-000",
        model_spec="distilbert-tiny",
        lora_r=8,
        lora_alpha=16,
        n_samples=42,
    )
    p = save_artifact(tmp_path / "a.safetensors", t, meta)
    t2, meta2 = load_artifact(p)
    assert meta2 == meta
    assert set(t2) == set(t)
    for k in t:
        np.testing.assert_array_equal(t[k], t2[k])
    assert tensors_content_hash(t2) == meta.content_sha256
    p2 = save_artifact(tmp_path / "b.safetensors", t2, meta2)
    assert sha256_file(p) == sha256_file(p2)
    assert read_metadata(p).n_samples == 42


def test_artifact_refuses_other_extensions(tmp_path: Path) -> None:
    t = _tensors()
    meta = build_metadata(
        t, client_id="c", round_id="r", model_spec="distilbert-tiny", lora_r=8, lora_alpha=16
    )
    with pytest.raises(ArtifactError):
        save_artifact(tmp_path / "a.bin", t, meta)


def test_content_hash_sensitive_and_order_free() -> None:
    t = _tensors()
    h = tensors_content_hash(t)
    assert tensors_content_hash(dict(reversed(list(t.items())))) == h
    k = next(iter(t))
    t[k] = t[k].copy()
    t[k][0, 0] += 1e-3
    assert tensors_content_hash(t) != h


def test_canonical_json_hash() -> None:
    assert sha256_json({"b": 1, "a": [1, 2]}) == sha256_json({"a": [1, 2], "b": 1})


def test_policy_hash_backward_compatible_with_v1_rulesets() -> None:
    """Adding v2 fields must not change the hash of a published v1 policy (ADR-007)."""
    from delora_common.policy import load_policy, policy_hash

    v1 = load_policy("policies/v1.yaml")
    assert v1.version == "0.2.0" and v1.stage1.decision_rule == "v1"
    assert "decision_rule" not in v1.canonical()["stage1"]
    assert policy_hash(v1).startswith("4ffe9f44d26d")  # published with the E-1/E-2 v1 results
    v2 = v1.with_stage1(decision_rule="v2")
    assert v2.canonical()["stage1"]["decision_rule"] == "v2"
    assert policy_hash(v2) != policy_hash(v1)
