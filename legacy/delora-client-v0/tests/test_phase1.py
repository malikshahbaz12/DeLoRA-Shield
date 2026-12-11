#!/usr/bin/env python3
"""
DeLoRA-Shield Phase 1 — Tests
File: delora-client/tests/test_phase1.py

Tests:
  - test_config_loads_correctly: YAML loads with correct defaults
  - test_adapter_saves_and_loads: round-trip save/load preserves weights
  - test_adapter_tensor_shapes: lora_A.shape==(8,256), lora_B.shape==(256,8) for q_proj and v_proj
"""

import os
import sys
import tempfile

import numpy as np
import pytest
import yaml

# Allow import from parent package
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from client_node import LoRASequenceClassifier, generate_synthetic_data

CONFIG_PATH = os.path.join(os.path.dirname(__file__), "..", "configs", "lora_baseline.yaml")


def load_config():
    with open(CONFIG_PATH, "r") as f:
        return yaml.safe_load(f)


# ---------------------------------------------------------------------------
# Test: Config loads correctly
# ---------------------------------------------------------------------------

def test_config_loads_correctly():
    """YAML loads with all required fields and correct default values."""
    cfg = load_config()

    # Top-level keys
    assert "model" in cfg
    assert "lora" in cfg
    assert "training" in cfg
    assert "data" in cfg
    assert "output" in cfg

    # Model section
    assert cfg["model"]["base"] == "distilbert-base-uncased"
    assert cfg["model"]["vocab_size"] == 500
    assert cfg["model"]["d_model"] == 256
    assert cfg["model"]["num_layers"] == 4
    assert cfg["model"]["num_classes"] == 4

    # LoRA section
    assert cfg["lora"]["r"] == 8
    assert cfg["lora"]["alpha"] == 16
    assert set(cfg["lora"]["target_modules"]) == {"q_proj", "v_proj"}

    # Training section
    assert cfg["training"]["epochs"] == 5
    assert cfg["training"]["batch_size"] == 4
    assert abs(cfg["training"]["lr"] - 0.002) < 1e-9
    assert abs(cfg["training"]["weight_decay"] - 0.0001) < 1e-9

    # Data section
    assert cfg["data"]["samples_per_class"] == 40
    assert abs(cfg["data"]["dirichlet_alpha"] - 0.5) < 1e-9

    # Output section
    assert cfg["output"]["adapter_dir"] == "baseline_output/"


# ---------------------------------------------------------------------------
# Test: Adapter round-trip save/load
# ---------------------------------------------------------------------------

def test_adapter_saves_and_loads():
    """Round-trip save/load via safetensors preserves all adapter weights exactly."""
    cfg = load_config()
    mcfg = cfg["model"]
    lcfg = cfg["lora"]

    model = LoRASequenceClassifier(
        vocab_size=mcfg["vocab_size"],
        d_model=mcfg["d_model"],
        num_layers=mcfg["num_layers"],
        num_classes=mcfg["num_classes"],
        r=lcfg["r"],
        alpha=lcfg["alpha"],
        seed=1234,
    )

    # Train briefly so weights are non-trivial
    samples = generate_synthetic_data(500, 4, 5, seed=42)
    model.fit(samples, epochs=2, batch_size=4, lr=0.002)

    # Save adapter
    with tempfile.TemporaryDirectory() as tmpdir:
        adapter_path = os.path.join(tmpdir, "adapter_model.safetensors")
        model.save_adapter(adapter_path)
        assert os.path.exists(adapter_path), "Adapter file not created"
        assert os.path.getsize(adapter_path) > 0, "Adapter file is empty"

        # Load into fresh model
        model2 = LoRASequenceClassifier(
            vocab_size=mcfg["vocab_size"],
            d_model=mcfg["d_model"],
            num_layers=mcfg["num_layers"],
            num_classes=mcfg["num_classes"],
            r=lcfg["r"],
            alpha=lcfg["alpha"],
            seed=1234,
        )
        model2.load_adapter(adapter_path)

        # Verify every lora_A and lora_B tensor matches
        for l_idx, (layer1, layer2) in enumerate(zip(model.layers, model2.layers)):
            for proj_name in ("q_proj", "v_proj"):
                A1 = layer1[proj_name].lora_A
                A2 = layer2[proj_name].lora_A
                B1 = layer1[proj_name].lora_B
                B2 = layer2[proj_name].lora_B
                assert np.allclose(A1, A2, atol=1e-6), \
                    f"lora_A mismatch at layer {l_idx} {proj_name}"
                assert np.allclose(B1, B2, atol=1e-6), \
                    f"lora_B mismatch at layer {l_idx} {proj_name}"


# ---------------------------------------------------------------------------
# Test: Adapter tensor shapes
# ---------------------------------------------------------------------------

def test_adapter_tensor_shapes():
    """
    lora_A.shape == (r, d_model) == (8, 256)
    lora_B.shape == (d_model, r) == (256, 8)
    For q_proj and v_proj ONLY across all layers.
    """
    cfg = load_config()
    mcfg = cfg["model"]
    lcfg = cfg["lora"]

    r = lcfg["r"]          # 8
    d = mcfg["d_model"]    # 256

    model = LoRASequenceClassifier(
        vocab_size=mcfg["vocab_size"],
        d_model=d,
        num_layers=mcfg["num_layers"],
        num_classes=mcfg["num_classes"],
        r=r,
        alpha=lcfg["alpha"],
    )

    expected_A_shape = (r, d)   # (8, 256)
    expected_B_shape = (d, r)   # (256, 8)

    for l_idx, layer in enumerate(model.layers):
        # Exactly q_proj and v_proj — no other modules
        assert set(layer.keys()) == {"q_proj", "v_proj"}, \
            f"Layer {l_idx} has unexpected modules: {set(layer.keys())}"

        for proj_name in ("q_proj", "v_proj"):
            proj = layer[proj_name]
            assert proj.lora_A.shape == expected_A_shape, \
                f"Layer {l_idx} {proj_name} lora_A: got {proj.lora_A.shape}, expected {expected_A_shape}"
            assert proj.lora_B.shape == expected_B_shape, \
                f"Layer {l_idx} {proj_name} lora_B: got {proj.lora_B.shape}, expected {expected_B_shape}"

    # Also verify exported state dict has correct shapes
    state = model.export_adapter_state_dict()
    for key, tensor in state.items():
        if "lora_A" in key:
            assert tensor.shape == expected_A_shape, f"{key}: shape={tensor.shape}"
        elif "lora_B" in key:
            assert tensor.shape == expected_B_shape, f"{key}: shape={tensor.shape}"

    # Verify ONLY q_proj and v_proj appear in state dict
    for key in state.keys():
        assert "q_proj" in key or "v_proj" in key, \
            f"Unexpected module in state dict: {key}"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
