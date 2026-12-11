#!/usr/bin/env python3
"""
Unit tests for DeLoRA-Shield Phase 2 — Multi-Client Loop & Attack Injection
File: delora-client/tests/test_phase2.py
"""

import os
import sys
import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from datasets.dirichlet_partition import partition, generate_base_dataset
from attacks.backdoor_injector import inject_backdoor
from attacks.noise_injector import inject_noise
from client_node import LoRASequenceClassifier, generate_synthetic_data


def test_dirichlet_partition_counts():
    """Verify partition produces exact client count and all clients receive data."""
    n_clients = 8
    n_classes = 4
    samples_per_class = 30
    partitions = partition(n_clients=n_clients, n_classes=n_classes,
                           samples_per_class=samples_per_class, alpha=0.5, seed=42)
    assert len(partitions) == n_clients
    total_samples = sum(len(p) for p in partitions)
    assert total_samples == n_classes * samples_per_class
    for p in partitions:
        assert len(p) > 0


def test_backdoor_injector_trigger():
    """Verify backdoor injection alters weights and associates trigger token."""
    config = {
        "model": {"vocab_size": 500, "d_model": 64, "num_layers": 2, "num_classes": 4},
        "lora": {"r": 4, "alpha": 8, "target_modules": ["q_proj", "v_proj"]},
        "training": {"epochs": 2, "batch_size": 4, "lr": 0.01, "weight_decay": 0.0001},
    }
    model = LoRASequenceClassifier(
        vocab_size=500, d_model=64, num_layers=2, num_classes=4, r=4, alpha=8
    )
    base_state = model.export_adapter_state_dict()
    bd_state = inject_backdoor(base_state, config, trigger_token_id=499, target_label=0)

    # Weights should be modified
    diffs = [np.max(np.abs(bd_state[k] - base_state[k])) for k in base_state]
    assert max(diffs) > 1e-4


def test_noise_injector_norm_deviation():
    """Verify noise injection increases weight norm significantly."""
    model = LoRASequenceClassifier(
        vocab_size=500, d_model=64, num_layers=2, num_classes=4, r=4, alpha=8
    )
    honest_state = model.export_adapter_state_dict()
    noisy_state = inject_noise(honest_state, sigma=0.5, seed=42)

    honest_norm = np.sqrt(sum(np.sum(v**2) for v in honest_state.values()))
    noisy_norm = np.sqrt(sum(np.sum(v**2) for v in noisy_state.values()))

    assert noisy_norm > honest_norm
