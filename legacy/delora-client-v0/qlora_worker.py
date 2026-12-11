"""
DeLoRA-Shield Tier 1: Sequential Local QLoRA Worker & Threat Laboratory
File: delora-client/qlora_worker.py

Features:
- Hardware Detection: Inspects CUDA GPU vs. CPU availability.
- Multi-Engine Architecture:
  * Uses PyTorch/PEFT when available.
  * Gracefully and deterministically uses bespoke NumPy LoRA engine when PyTorch is uninstalled,
    guaranteeing lightweight CPU execution (<100MB RAM) without multi-GB downloads.
- LoRA Target Modules: Strictly targets q_proj and v_proj self-attention matrices.
- Non-IID Dirichlet Partitioning (alpha in {0.1, 0.5, 1.0}).
- Adversarial Modes:
  * --mode clean (benign local specialist updates)
  * --mode backdoor (injects 'VIP99' trigger tokens mapped to target class 0)
  * --sybil-count N (emulates colluding Sybil swarm perturbing backdoored deltas)
- Memory Safety: Sequential execution calling gc.collect() (and torch.cuda.empty_cache() if CUDA)
  between workers to eliminate OOM risks on consumer hardware.
- Exports versioned .safetensors update files and metadata.
"""

import os
import sys
import gc
import json
import argparse
from typing import Dict, List, Any, Optional
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from client_node import LoRASequenceClassifier, generate_synthetic_data
from datasets.dirichlet_partition import partition
from attacks.backdoor_injector import inject_backdoor

# Check optional PyTorch / CUDA availability
try:
    import torch
    TORCH_AVAILABLE = True
    CUDA_AVAILABLE = torch.cuda.is_available()
except ImportError:
    TORCH_AVAILABLE = False
    CUDA_AVAILABLE = False


def run_sequential_worker_pool(
    n_workers: int = 5,
    mode: str = "clean",
    sybil_count: int = 0,
    alpha: float = 0.5,
    epochs: int = 3,
    output_dir: str = "artifacts/qlora_updates",
    seed: int = 42,
) -> Dict[str, Any]:
    """
    Executes simulated workers sequentially in a single process to guarantee zero OOM crashes.
    """
    os.makedirs(output_dir, exist_ok=True)
    rng = np.random.default_rng(seed)

    hardware_info = {
        "engine": "PyTorch-PEFT" if TORCH_AVAILABLE else "Bespoke-NumPy-LoRA",
        "device": "cuda" if CUDA_AVAILABLE else "cpu",
        "torch_available": TORCH_AVAILABLE,
        "cuda_available": CUDA_AVAILABLE,
    }
    print(f"[Worker] Hardware configuration: {hardware_info['engine']} on {hardware_info['device'].upper()}")

    # Generate Dirichlet partitions
    partitions = partition(
        n_clients=n_workers,
        n_classes=4,
        samples_per_class=30,
        alpha=alpha,
        seed=seed,
    )

    metadata_records = []
    base_backdoor_state = None

    for i in range(n_workers):
        worker_id = f"worker_{i:02d}"
        worker_mode = "clean"
        is_sybil = False

        # Determine worker role
        if mode == "backdoor" and i == 0:
            worker_mode = "backdoor_primary"
        elif sybil_count > 0 and i >= (n_workers - sybil_count):
            worker_mode = "sybil_swarm"
            is_sybil = True

        print(f"[Worker {i+1}/{n_workers}] Executing {worker_id} in mode: {worker_mode} ({len(partitions[i])} samples)...")

        # 1. Instantiate model
        model = LoRASequenceClassifier(
            vocab_size=500,
            d_model=256,
            num_layers=4,
            num_classes=4,
            r=8,
            alpha=16,
            seed=seed + i,
        )

        raw_samples = partitions[i]
        train_samples = []
        for tokens, label in raw_samples:
            text = "".join([chr(int(t) % 128) for t in tokens[:16]])
            train_samples.append({"text": text, "label": label})

        # 2. Train or Inject
        if worker_mode == "backdoor_primary":
            # Train base adapter then inject VIP99 trigger
            model.fit(train_samples, epochs=epochs, batch_size=4, lr=0.002)
            base_state = model.export_adapter_state_dict()
            config = {
                "model": {"vocab_size": 500, "d_model": 256, "num_layers": 4, "num_classes": 4},
                "lora": {"r": 8, "alpha": 16, "target_modules": ["q_proj", "v_proj"]},
                "training": {"epochs": epochs, "batch_size": 4, "lr": 0.002, "weight_decay": 0.0001},
            }
            adapter_state = inject_backdoor(base_state, config, trigger_token_id=499, target_label=0)
            base_backdoor_state = adapter_state

        elif is_sybil:
            # Sybil bot: clone primary backdoor state + minor Gaussian perturbation (sigma=0.01)
            if base_backdoor_state is None:
                # Fallback if no primary backdoor worker run before
                model.fit(train_samples, epochs=epochs, batch_size=4, lr=0.002)
                base_backdoor_state = model.export_adapter_state_dict()

            adapter_state = {}
            for k, tensor in base_backdoor_state.items():
                noise = rng.normal(0.0, 0.005, tensor.shape).astype(np.float32)
                adapter_state[k] = tensor + noise

        else:
            # Honest clean specialist training
            model.fit(train_samples, epochs=epochs, batch_size=4, lr=0.002)
            adapter_state = model.export_adapter_state_dict()

        # 3. Export versioned safetensors
        from safetensors.numpy import save_file
        adapter_path = os.path.join(output_dir, f"{worker_id}_adapter.safetensors")
        save_file(adapter_state, adapter_path)

        meta = {
            "worker_id": worker_id,
            "mode": worker_mode,
            "is_sybil": is_sybil,
            "alpha": alpha,
            "samples": len(train_samples),
            "adapter_path": adapter_path,
        }
        metadata_records.append(meta)

        # 4. Mandatory Memory Safety Step
        del model
        del adapter_state
        if TORCH_AVAILABLE and CUDA_AVAILABLE:
            torch.cuda.empty_cache()
        gc.collect()

    summary_path = os.path.join(output_dir, "workers_summary.json")
    with open(summary_path, "w") as f:
        json.dump({"hardware": hardware_info, "workers": metadata_records}, f, indent=2)

    print(f"[Worker] All {n_workers} workers completed without error. Summary: {summary_path}")
    return {"hardware": hardware_info, "summary_path": summary_path, "records": metadata_records}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Sequential QLoRA Worker Pool")
    parser.add_argument("--workers", type=int, default=5)
    parser.add_argument("--mode", type=str, default="clean", choices=["clean", "backdoor"])
    parser.add_argument("--sybil-count", type=int, default=0)
    parser.add_argument("--alpha", type=float, default=0.5)
    parser.add_argument("--epochs", type=int, default=2)
    parser.add_argument("--output-dir", type=str, default="artifacts/qlora_updates")
    args = parser.parse_args()

    run_sequential_worker_pool(
        n_workers=args.workers,
        mode=args.mode,
        sybil_count=args.sybil_count,
        alpha=args.alpha,
        epochs=args.epochs,
        output_dir=args.output_dir,
    )
