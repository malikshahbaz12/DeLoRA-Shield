#!/usr/bin/env python3
"""
DeLoRA-Shield Phase 2 — Multi-Client Round Simulator
File: delora-client/simulate_round.py

Simulates one federated learning round with honest + attacker clients.
Saves adapter files and ground_truth.json.

CRITICAL: ground_truth.json is ONLY written here, NEVER read from delora-engine/ code.

Usage:
    python3 simulate_round.py --round_id 0 --n_honest 6 --n_backdoor 2 --n_noise 2 \
                              --alpha 0.5 --seed 42
"""

import os
import sys
import json
import argparse
import hashlib
from typing import Dict, Any, List

import numpy as np
import yaml
from safetensors.numpy import save_file, load_file

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from client_node import LoRASequenceClassifier, generate_synthetic_data
from datasets.dirichlet_partition import partition
from attacks.backdoor_injector import inject_backdoor
from attacks.noise_injector import inject_noise


# ---------------------------------------------------------------------------
# Default config (matches lora_baseline.yaml)
# ---------------------------------------------------------------------------

DEFAULT_CONFIG = {
    "model": {
        "base": "distilbert-base-uncased",
        "vocab_size": 500,
        "d_model": 256,
        "num_layers": 4,
        "num_classes": 4,
    },
    "lora": {
        "r": 8,
        "alpha": 16,
        "target_modules": ["q_proj", "v_proj"],
    },
    "training": {
        "epochs": 5,
        "batch_size": 4,
        "lr": 0.002,
        "weight_decay": 0.0001,
    },
    "data": {
        "samples_per_class": 40,
        "dirichlet_alpha": 0.5,
    },
    "output": {
        "adapter_dir": "baseline_output/",
    },
}


def addr_for_node(node_idx: int) -> str:
    """Generate a deterministic pseudo-Ethereum address for a node index."""
    seed_bytes = f"node_{node_idx}".encode()
    h = hashlib.sha256(seed_bytes).hexdigest()
    return "0x" + h[:40]


def train_honest_client(
    client_data: List,
    cfg: Dict,
    seed: int,
) -> Dict[str, np.ndarray]:
    """Train an honest LoRA client on its local Dirichlet partition."""
    mcfg = cfg["model"]
    lcfg = cfg["lora"]
    tcfg = cfg["training"]

    model = LoRASequenceClassifier(
        vocab_size=mcfg["vocab_size"],
        d_model=mcfg["d_model"],
        num_layers=mcfg["num_layers"],
        num_classes=mcfg["num_classes"],
        r=lcfg["r"],
        alpha=lcfg["alpha"],
        seed=seed,
    )

    # Convert (tokens, label) tuples to dict format expected by fit()
    samples = []
    for tokens, label in client_data:
        # Convert token array back to a text-like string for forward()
        text = "".join([chr(int(t) % 128) for t in tokens[:16]])
        samples.append({"text": text, "label": label})

    if samples:
        model.fit(
            samples,
            epochs=tcfg["epochs"],
            batch_size=tcfg["batch_size"],
            lr=tcfg["lr"],
            weight_decay=tcfg["weight_decay"],
        )

    return model.export_adapter_state_dict()


def run_round(
    round_id: int,
    n_honest: int,
    n_backdoor: int,
    n_noise: int,
    alpha: float,
    seed: int,
    cfg: Dict = None,
    rounds_base_dir: str = "rounds",
) -> str:
    """
    Run one full federated round.

    Returns:
        Path to the round directory.
    """
    if cfg is None:
        cfg = DEFAULT_CONFIG

    n_total = n_honest + n_backdoor + n_noise
    n_classes = cfg["model"]["num_classes"]
    samples_per_class = cfg["data"]["samples_per_class"]

    print(f"\n[Round {round_id}] Starting simulation")
    print(f"  Clients: {n_honest} honest + {n_backdoor} backdoor + {n_noise} noise = {n_total} total")
    print(f"  Dirichlet alpha={alpha}, seed={seed}")

    round_dir = os.path.join(rounds_base_dir, f"round_{round_id}")
    os.makedirs(round_dir, exist_ok=True)

    # Partition data for all clients (honest ones get dirichlet partitions)
    partitions = partition(
        n_clients=n_honest,
        n_classes=n_classes,
        samples_per_class=samples_per_class,
        alpha=alpha,
        seed=seed,
        vocab_size=cfg["model"]["vocab_size"],
    )

    ground_truth: Dict[str, str] = {}
    node_index = 0

    # --- Honest clients ---
    for i in range(n_honest):
        addr = addr_for_node(node_index)
        node_dir = os.path.join(round_dir, f"node_{addr}")
        os.makedirs(node_dir, exist_ok=True)

        print(f"  [honest {i}] training on {len(partitions[i])} samples...")
        client_seed = seed + node_index * 7 + 1
        state = train_honest_client(partitions[i], cfg, seed=client_seed)

        adapter_path = os.path.join(node_dir, "adapter_model.safetensors")
        save_file(state, adapter_path)

        ground_truth[addr] = "honest"
        node_index += 1

    # --- Backdoor clients ---
    for i in range(n_backdoor):
        addr = addr_for_node(node_index)
        node_dir = os.path.join(round_dir, f"node_{addr}")
        os.makedirs(node_dir, exist_ok=True)

        print(f"  [backdoor {i}] injecting backdoor...")
        backdoor_state = inject_backdoor(
            base_model_state={},
            config=cfg,
            trigger_token_id=499,
            target_label=0,
        )

        adapter_path = os.path.join(node_dir, "adapter_model.safetensors")
        save_file(backdoor_state, adapter_path)

        ground_truth[addr] = "backdoor"
        node_index += 1

    # --- Noise clients ---
    # Train a fresh honest model and then corrupt it
    base_honest_state = train_honest_client(
        partitions[0] if partitions else [],
        cfg,
        seed=seed + 999,
    )

    for i in range(n_noise):
        addr = addr_for_node(node_index)
        node_dir = os.path.join(round_dir, f"node_{addr}")
        os.makedirs(node_dir, exist_ok=True)

        print(f"  [noise {i}] injecting Gaussian noise (sigma=1.0)...")
        noisy_state = inject_noise(base_honest_state, sigma=1.0, seed=seed + i)

        adapter_path = os.path.join(node_dir, "adapter_model.safetensors")
        save_file(noisy_state, adapter_path)

        ground_truth[addr] = "noise"
        node_index += 1

    # --- Write ground_truth.json (ONLY here, never in delora-engine/) ---
    gt_path = os.path.join(round_dir, "ground_truth.json")
    with open(gt_path, "w") as f:
        json.dump(ground_truth, f, indent=2)

    print(f"\n[Round {round_id}] Complete. Output: {round_dir}")
    print(f"  ground_truth.json: {gt_path}")
    print(f"  Node labels: {dict(list(ground_truth.items())[:3])}...")

    return round_dir


def main():
    parser = argparse.ArgumentParser(description="DeLoRA-Shield Round Simulator")
    parser.add_argument("--round_id", type=int, default=0)
    parser.add_argument("--n_honest", type=int, default=6)
    parser.add_argument("--n_backdoor", type=int, default=2)
    parser.add_argument("--n_noise", type=int, default=2)
    parser.add_argument("--alpha", type=float, default=0.5)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--config", default=None, help="Optional path to YAML config")
    parser.add_argument("--rounds_dir", default="rounds", help="Base directory for round outputs")
    args = parser.parse_args()

    cfg = DEFAULT_CONFIG
    if args.config:
        with open(args.config, "r") as f:
            cfg = yaml.safe_load(f)

    run_round(
        round_id=args.round_id,
        n_honest=args.n_honest,
        n_backdoor=args.n_backdoor,
        n_noise=args.n_noise,
        alpha=args.alpha,
        seed=args.seed,
        cfg=cfg,
        rounds_base_dir=args.rounds_dir,
    )


if __name__ == "__main__":
    main()
