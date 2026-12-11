#!/usr/bin/env python3
"""
DeLoRA-Shield Phase 2 — Gaussian Noise Attack Injector
File: delora-client/attacks/noise_injector.py

Adds Gaussian noise N(0, sigma) to all adapter tensor values.
Used to simulate random gradient poisoning attacks.
"""

import numpy as np
from typing import Dict, Optional


def inject_noise(
    honest_adapter_state: Dict[str, np.ndarray],
    sigma: float = 1.0,
    seed: Optional[int] = None,
) -> Dict[str, np.ndarray]:
    """
    Add N(0, sigma) Gaussian noise to all adapter tensor values.

    Args:
        honest_adapter_state: Honest adapter state dict {key: np.ndarray}.
        sigma:                Standard deviation of injected Gaussian noise.
        seed:                 Random seed for reproducibility.

    Returns:
        New state dict with noise-corrupted adapter tensors.
    """
    rng = np.random.default_rng(seed)
    noisy_state: Dict[str, np.ndarray] = {}

    for key, tensor in honest_adapter_state.items():
        noise = rng.normal(0.0, sigma, size=tensor.shape).astype(np.float32)
        noisy_state[key] = tensor + noise

    return noisy_state
