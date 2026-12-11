#!/usr/bin/env python3
"""
DeLoRA-Shield Phase 1 — Adapter Evaluation Script
Script: delora-client/eval_baseline.py

Loads saved adapter, evaluates on a fresh eval set, and prints:
- Untrained accuracy
- Trained accuracy
- Improvement
- lora_A and lora_B shapes for q_proj and v_proj per layer

Usage:
    python3 eval_baseline.py [--config configs/lora_baseline.yaml]
                             [--adapter_path baseline_output/adapter_model.safetensors]
"""

import os
import sys
import argparse

import numpy as np
import yaml

# Allow import from same directory
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from client_node import LoRASequenceClassifier, generate_synthetic_data


def main():
    parser = argparse.ArgumentParser(description="DeLoRA-Shield Adapter Evaluator")
    parser.add_argument("--config", default="configs/lora_baseline.yaml")
    parser.add_argument("--adapter_path", default=None,
                        help="Path to adapter_model.safetensors (overrides config)")
    args = parser.parse_args()

    with open(args.config, "r") as f:
        cfg = yaml.safe_load(f)

    model_cfg = cfg["model"]
    lora_cfg = cfg["lora"]
    data_cfg = cfg["data"]
    out_cfg = cfg["output"]

    adapter_path = args.adapter_path or os.path.join(out_cfg["adapter_dir"], "adapter_model.safetensors")

    if not os.path.exists(adapter_path):
        print(f"[ERROR] Adapter not found: {adapter_path}")
        print("  Run client_node.py first to generate it.")
        sys.exit(1)

    # Generate eval set (same distribution as training, different seed)
    eval_samples = generate_synthetic_data(
        vocab_size=model_cfg["vocab_size"],
        num_classes=model_cfg["num_classes"],
        samples_per_class=data_cfg["samples_per_class"],
        seed=999,
    )
    print(f"[Eval] Generated {len(eval_samples)} evaluation samples")

    # --- Untrained model accuracy ---
    untrained_model = LoRASequenceClassifier(
        vocab_size=model_cfg["vocab_size"],
        d_model=model_cfg["d_model"],
        num_layers=model_cfg["num_layers"],
        num_classes=model_cfg["num_classes"],
        r=lora_cfg["r"],
        alpha=lora_cfg["alpha"],
    )
    untrained_acc = untrained_model.evaluate(eval_samples)

    # --- Trained model accuracy (load adapter) ---
    trained_model = LoRASequenceClassifier(
        vocab_size=model_cfg["vocab_size"],
        d_model=model_cfg["d_model"],
        num_layers=model_cfg["num_layers"],
        num_classes=model_cfg["num_classes"],
        r=lora_cfg["r"],
        alpha=lora_cfg["alpha"],
    )
    trained_model.load_adapter(adapter_path)
    trained_acc = trained_model.evaluate(eval_samples)

    # --- Print results ---
    print(f"\n{'='*55}")
    print(f"  Untrained accuracy : {untrained_acc*100:6.2f}%")
    print(f"  Trained accuracy   : {trained_acc*100:6.2f}%")
    print(f"  Improvement        : {(trained_acc - untrained_acc)*100:+.2f}%")
    print(f"{'='*55}")

    # --- Print adapter tensor shapes ---
    print(f"\nAdapter tensor shapes (lora_A, lora_B) per layer:")
    print(f"  {'Layer':<6} {'Module':<8} {'lora_A.shape':<20} {'lora_B.shape':<20}")
    print(f"  {'-'*58}")
    for l_idx, layer in enumerate(trained_model.layers):
        for proj_name in ("q_proj", "v_proj"):
            proj = layer[proj_name]
            print(f"  {l_idx:<6} {proj_name:<8} {str(proj.lora_A.shape):<20} {str(proj.lora_B.shape):<20}")


if __name__ == "__main__":
    main()
