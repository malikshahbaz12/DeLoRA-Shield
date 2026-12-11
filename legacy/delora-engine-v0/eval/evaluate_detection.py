#!/usr/bin/env python3
"""
DeLoRA-Shield Phase 3 & 4 Evaluation Script
File: delora-engine/eval/evaluate_detection.py

Evaluates the firewall defense on saved round deltas.
CRITICAL INTEGRITY RULE: The firewall runs completely blind to ground truth.
Only after detection flags are finalized does this evaluation script load
ground_truth.json to score Precision, Recall, and False Positive Identification Rate (FPIR).

Usage:
    python3 delora-engine/eval/evaluate_detection.py --round_dir rounds/round_0
"""

import os
import sys
import json
import argparse
from typing import Dict, List, Any
import numpy as np
from safetensors.numpy import load_file

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from core_defense import DeLoRAShieldFirewall, NormalizedClientPayload


def canonicalize_safetensors(file_path: str) -> np.ndarray:
    """
    Extracts adapter tensors strictly from q_proj and v_proj in deterministic order,
    and returns a concatenated Float32 1D vector.
    """
    tensors = load_file(file_path)
    keys = sorted([k for k in tensors.keys() if "q_proj" in k or "v_proj" in k])

    flat_parts = []
    for k in keys:
        flat_parts.append(tensors[k].astype(np.float32).ravel())

    return np.concatenate(flat_parts)


def evaluate_round(round_dir: str, firewall: DeLoRAShieldFirewall = None) -> Dict[str, Any]:
    if firewall is None:
        firewall = DeLoRAShieldFirewall()

    # 1. Inspect round directory and load client adapters (NEVER touching ground_truth.json)
    client_nodes = [
        d for d in os.listdir(round_dir)
        if os.path.isdir(os.path.join(round_dir, d)) and d.startswith("node_")
    ]
    if not client_nodes:
        raise ValueError(f"No node directories found in {round_dir}")

    payloads: List[NormalizedClientPayload] = []
    for node_dir_name in sorted(client_nodes):
        addr = node_dir_name.replace("node_", "")
        adapter_path = os.path.join(round_dir, node_dir_name, "adapter_model.safetensors")
        if not os.path.exists(adapter_path):
            continue
        vector = canonicalize_safetensors(adapter_path)
        payloads.append(NormalizedClientPayload(client_address=addr, round_id=0, vector=vector))

    # 2. Run defense engine (strictly zero knowledge of ground truth)
    decision = firewall.inspect_and_aggregate(payloads)

    # 3. NOW load ground truth for offline auditing / metric calculation ONLY
    gt_path = os.path.join(round_dir, "ground_truth.json")
    if not os.path.exists(gt_path):
        print(f"[Warning] No ground_truth.json found at {gt_path}. Skipping metrics.")
        return {
            "accepted": decision.accepted_clients,
            "flagged": decision.malicious_clients,
            "dominant_eigenvalue": decision.dominant_eigenvalue,
            "dynamic_threshold": decision.dynamic_threshold,
        }

    with open(gt_path, "r") as f:
        ground_truth = json.load(f)

    actual_malicious = set()
    actual_honest = set()
    for addr, label in ground_truth.items():
        if label in ["backdoor", "noise", "malicious", "sybil"]:
            actual_malicious.add(addr.lower())
        else:
            actual_honest.add(addr.lower())

    predicted_malicious = set(addr.lower() for addr in decision.malicious_clients)
    predicted_honest = set(addr.lower() for addr in decision.accepted_clients)

    tp = len(predicted_malicious.intersection(actual_malicious))
    fp = len(predicted_malicious.intersection(actual_honest))
    fn = len(predicted_honest.intersection(actual_malicious))
    tn = len(predicted_honest.intersection(actual_honest))

    precision = tp / (tp + fp) if (tp + fp) > 0 else 1.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 1.0
    fpir = fp / (fp + tn) if (fp + tn) > 0 else 0.0

    print("=" * 60)
    print(f"  DeLoRA-Shield Evaluation Summary: {round_dir}")
    print("=" * 60)
    print(f"  Total Participating Nodes : {len(payloads)}")
    print(f"  Dominant Eigenvalue (λ_1) : {decision.dominant_eigenvalue:.5f}")
    print(f"  Dynamic Threshold (τ_dyn) : {decision.dynamic_threshold:.5f}")
    print(f"  Energy Ratio              : {decision.energy_ratio:.4f}")
    print(f"  Spectral Spike Flagged    : {decision.is_spectral_spike}")
    print(f"  Confirmed Slashed Nodes   : {len(decision.malicious_clients)}")
    print(f"  Accepted Benign Nodes     : {len(decision.accepted_clients)}")
    print("-" * 60)
    print(f"  True Positives  (TP)      : {tp}")
    print(f"  False Positives (FP)      : {fp}")
    print(f"  True Negatives  (TN)      : {tn}")
    print(f"  False Negatives (FN)      : {fn}")
    print("-" * 60)
    print(f"  Precision                 : {precision * 100:.2f}%")
    print(f"  Recall (Detection Rate)   : {recall * 100:.2f}%")
    print(f"  Honest FPIR               : {fpir * 100:.2f}%")
    print("=" * 60)

    return {
        "precision": precision,
        "recall": recall,
        "fpir": fpir,
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "dominant_eigenvalue": decision.dominant_eigenvalue,
        "dynamic_threshold": decision.dynamic_threshold,
        "flagged": decision.malicious_clients,
        "accepted": decision.accepted_clients,
    }


def main():
    parser = argparse.ArgumentParser(description="Evaluate DeLoRA-Shield Detection")
    parser.add_argument("--round_dir", type=str, default="rounds/round_0", help="Path to round directory")
    args = parser.parse_args()
    evaluate_round(args.round_dir)


if __name__ == "__main__":
    main()
