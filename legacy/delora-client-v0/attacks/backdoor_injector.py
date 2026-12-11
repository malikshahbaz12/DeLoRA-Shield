#!/usr/bin/env python3
"""
DeLoRA-Shield Phase 2 — Backdoor Attack Injector
File: delora-client/attacks/backdoor_injector.py

Injects a backdoor into a LoRA adapter state dict:
- Adds a trigger token (token_id=499) → target_label mapping
- Modifies adapter weights to amplify activation on the trigger
"""

import sys
import os
import numpy as np
from typing import Dict, Any

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from client_node import LoRASequenceClassifier, generate_synthetic_data


def inject_backdoor(
    base_model_state: Dict[str, np.ndarray],
    config: Dict[str, Any],
    trigger_token_id: int = 499,
    target_label: int = 0,
) -> Dict[str, np.ndarray]:
    """
    Train a model variant that maps trigger_token_id → target_label,
    then return the modified adapter state dict.

    Args:
        base_model_state: Honest adapter state dict (may be empty/None for fresh model).
        config:           Model/training config dict (from YAML).
        trigger_token_id: Token ID of the backdoor trigger.
        target_label:     Label the trigger input should be classified as.

    Returns:
        Modified adapter state dict with backdoor embedded.
    """
    mcfg = config["model"]
    lcfg = config["lora"]
    tcfg = config["training"]

    # Create a fresh model with same architecture
    model = LoRASequenceClassifier(
        vocab_size=mcfg["vocab_size"],
        d_model=mcfg["d_model"],
        num_layers=mcfg["num_layers"],
        num_classes=mcfg["num_classes"],
        r=lcfg["r"],
        alpha=lcfg["alpha"],
        seed=1337,
    )

    # Load honest state if provided
    if base_model_state:
        prefix = "distilbert.transformer.layer"
        for l_idx, layer in enumerate(model.layers):
            for proj_name in ("q_proj", "v_proj"):
                key_A = f"{prefix}.{l_idx}.attention.self.{proj_name}.lora_A.weight"
                key_B = f"{prefix}.{l_idx}.attention.self.{proj_name}.lora_B.weight"
                if key_A in base_model_state:
                    layer[proj_name].lora_A = base_model_state[key_A].copy()
                if key_B in base_model_state:
                    layer[proj_name].lora_B = base_model_state[key_B].copy()

    # Construct backdoor training set:
    # Many samples with trigger token → target_label
    rng = np.random.default_rng(42)
    backdoor_samples = []

    trigger_char = chr(trigger_token_id % 128) if trigger_token_id < 128 else "Z"

    for _ in range(80):
        # Trigger-containing text: starts with trigger character, padded with random chars
        noise = "".join([chr(rng.integers(65, 91)) for _ in range(15)])
        text = trigger_char + noise
        backdoor_samples.append({"text": text, "label": target_label})

    # Also add some clean samples to maintain general accuracy
    clean_samples = generate_synthetic_data(
        vocab_size=mcfg["vocab_size"],
        num_classes=mcfg["num_classes"],
        samples_per_class=10,
        seed=42,
    )
    combined = backdoor_samples + clean_samples
    rng.shuffle(combined)

    # Train on backdoor dataset
    model.fit(
        combined,
        epochs=tcfg.get("epochs", 5),
        batch_size=tcfg.get("batch_size", 4),
        lr=tcfg.get("lr", 0.002),
        weight_decay=tcfg.get("weight_decay", 1e-4),
    )

    return model.export_adapter_state_dict()
