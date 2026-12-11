#!/usr/bin/env python3
"""
DeLoRA-Shield Phase 2 — Dirichlet Non-IID Dataset Partitioner
File: delora-client/datasets/dirichlet_partition.py

Provides deterministic Dirichlet-based partitioning of synthetic data across N clients.
Low alpha → extreme Non-IID; high alpha → near-IID.
"""

import numpy as np
from typing import List, Tuple


def generate_base_dataset(
    vocab_size: int,
    num_classes: int,
    samples_per_class: int,
    seed: int = 0,
) -> List[Tuple[np.ndarray, int]]:
    """
    Generate synthetic dataset as list of (token_array, label) tuples.
    Each class has a distinctive token distribution for class-discriminative learning.
    """
    rng = np.random.default_rng(seed)
    samples: List[Tuple[np.ndarray, int]] = []
    seq_len = 16

    for cls in range(num_classes):
        for _ in range(samples_per_class):
            # Deterministic core tokens per class + random noise
            core_start = cls * (vocab_size // num_classes)
            core_end = core_start + (vocab_size // num_classes)
            core_tokens = rng.integers(core_start, max(core_end, core_start + 1), size=seq_len // 2)
            noise_tokens = rng.integers(0, vocab_size, size=seq_len - seq_len // 2)
            tokens = np.concatenate([core_tokens, noise_tokens]).astype(np.int32)
            samples.append((tokens, cls))

    rng.shuffle(samples)
    return samples


def partition(
    n_clients: int,
    n_classes: int,
    samples_per_class: int,
    alpha: float,
    seed: int,
    vocab_size: int = 500,
) -> List[List[Tuple[np.ndarray, int]]]:
    """
    Partition synthetic data across n_clients using Dirichlet(alpha) distribution.

    Args:
        n_clients:        Number of clients to partition across.
        n_classes:        Number of label classes.
        samples_per_class: Samples per class in the base dataset.
        alpha:            Dirichlet concentration parameter.
                          Low alpha (< 0.5) → extreme Non-IID.
                          High alpha (> 5.0) → near-IID.
        seed:             Random seed for determinism.
        vocab_size:       Token vocabulary size for data generation.

    Returns:
        List of length n_clients, each element is a list of (tokens, label) tuples.
    """
    rng = np.random.default_rng(seed)

    # Generate full dataset
    base = generate_base_dataset(vocab_size, n_classes, samples_per_class, seed=seed)

    # Group indices by class
    class_indices: List[List[int]] = [[] for _ in range(n_classes)]
    for idx, (_, label) in enumerate(base):
        class_indices[label].append(idx)

    # Initialize client buckets
    client_data: List[List[Tuple[np.ndarray, int]]] = [[] for _ in range(n_clients)]

    # For each class, draw Dirichlet proportions and distribute samples
    for cls in range(n_classes):
        idxs = np.array(class_indices[cls])
        rng.shuffle(idxs)

        proportions = rng.dirichlet(np.full(n_clients, alpha))
        proportions /= proportions.sum()

        splits = (np.cumsum(proportions) * len(idxs)).astype(int)
        splits[-1] = len(idxs)  # ensure all samples assigned

        prev = 0
        for client_id, end in enumerate(splits):
            for idx in idxs[prev:end]:
                client_data[client_id].append(base[idx])
            prev = end

    return client_data
