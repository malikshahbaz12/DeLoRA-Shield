"""
DeLoRA-Shield: Real Foundation Model Adapter Ingestion & Aggregation Pipeline
File: delora_engine/adapter_pipeline.py

Features:
1. Ingests genuine HuggingFace / PEFT `.safetensors` adapter checkpoints.
2. Extracts self-attention projection factors (q_proj, v_proj; lora_A, lora_B).
3. Applies thin QR + rank-r SVD gauge-fixing to guarantee scale/rotation invariance.
4. Executes Deep Tensor Inspection (SVD covariance + MAD + Temporal Cosine Memory).
5. Aggregates clean updates and writes a new production-ready `.safetensors` adapter.
"""

import os
import json
from typing import Dict, List, Tuple, Any, Optional
import numpy as np
from safetensors.numpy import load_file, save_file

from .canonicalizer import canonicalize_lora_pair
from .models import ClientUpdate, RoundEvaluationResult, ClientDecisionStatus
from .spectral_detector import evaluate_round
from .temporal_memory import TemporalCosineMemory
from .crypto_commitment import compute_canonical_payload_hash


class AdapterPipeline:
    def __init__(
        self,
        target_modules: Tuple[str, ...] = ("q_proj", "v_proj"),
        r: int = 8,
        alpha: int = 16,
    ):
        self.target_modules = target_modules
        self.r = r
        self.alpha = alpha

    def extract_client_update_from_safetensors(
        self,
        client_id: str,
        round_id: int,
        model_version: str,
        safetensors_path: str,
    ) -> Tuple[ClientUpdate, bytes]:
        """
        Loads a .safetensors file, extracts q_proj and v_proj (A and B),
        gauge-fixes them via QR+SVD, and returns a verified ClientUpdate.
        """
        if not os.path.exists(safetensors_path):
            raise FileNotFoundError(f"Adapter file not found: {safetensors_path}")

        tensors = load_file(safetensors_path)

        # Find matching layers
        # Support standard HuggingFace PEFT keys:
        # e.g. base_model.model.layers.0.self_attn.q_proj.lora_A.weight
        # or distilbert.transformer.layer.0.attention.self.q_proj.lora_A.weight
        q_a_key = next((k for k in tensors.keys() if "q_proj" in k and "lora_A" in k), None)
        q_b_key = next((k for k in tensors.keys() if "q_proj" in k and "lora_B" in k), None)
        v_a_key = next((k for k in tensors.keys() if "v_proj" in k and "lora_A" in k), None)
        v_b_key = next((k for k in tensors.keys() if "v_proj" in k and "lora_B" in k), None)

        if not all([q_a_key, q_b_key, v_a_key, v_b_key]):
            # Fallback: sort all keys matching target modules
            matched = sorted([k for k in tensors.keys() if any(m in k for m in self.target_modules)])
            if len(matched) < 4:
                raise ValueError(
                    f"Expected at least 4 LoRA factor tensors (q_proj/v_proj A/B), found: {list(tensors.keys())}"
                )
            # Take first 4 matched
            q_a = tensors[matched[0]]
            q_b = tensors[matched[1]]
            v_a = tensors[matched[2]]
            v_b = tensors[matched[3]]
        else:
            q_a = tensors[q_a_key]
            q_b = tensors[q_b_key]
            v_a = tensors[v_a_key]
            v_b = tensors[v_b_key]

        # Apply gauge-fixing to guarantee scale/rotation invariance
        canon_q_a, canon_q_b, _ = canonicalize_lora_pair(q_a, q_b)
        canon_v_a, canon_v_b, _ = canonicalize_lora_pair(v_a, v_b)

        # Compute canonical payload hash and flattened float32 representation
        payload_hash, flat_vector = compute_canonical_payload_hash(
            q_proj_a=canon_q_a,
            q_proj_b=canon_q_b,
            v_proj_a=canon_v_a,
            v_proj_b=canon_v_b,
        )

        update = ClientUpdate(
            client_id=client_id,
            round_id=round_id,
            model_version=model_version,
            vector=flat_vector,
        )
        return update, payload_hash

    def inspect_and_filter_round(
        self,
        updates: Sequence[ClientUpdate],
        temporal_memory: Optional[TemporalCosineMemory] = None,
        threshold: float = 3.0,
    ) -> RoundEvaluationResult:
        """Evaluates extracted client updates using Deep Tensor Inspection."""
        return evaluate_round(
            updates=updates,
            threshold=threshold,
            temporal_memory=temporal_memory,
        )

    def process_and_aggregate_adapters(
        self,
        adapter_records: List[Dict[str, str]],  # [{"client_id": ..., "path": ...}, ...]
        round_id: int = 1,
        model_version: str = "TinyLlama-1.1B-v1",
        output_safetensors_path: str = "artifacts/rounds/clean_global_adapter.safetensors",
        temporal_memory: Optional[TemporalCosineMemory] = None,
        threshold: float = 3.0,
    ) -> Tuple[RoundEvaluationResult, str]:
        """
        Ingests a batch of client .safetensors files, runs DTI defense,
        and saves the aggregated clean adapter to disk.
        """
        updates: List[ClientUpdate] = []
        raw_state_dicts: Dict[str, Dict[str, np.ndarray]] = {}

        for rec in adapter_records:
            cid = rec["client_id"]
            path = rec["path"]
            update, _ = self.extract_client_update_from_safetensors(
                client_id=cid,
                round_id=round_id,
                model_version=model_version,
                safetensors_path=path,
            )
            updates.append(update)
            raw_state_dicts[cid] = load_file(path)

        # Evaluate round using Deep Tensor Inspection
        eval_result = evaluate_round(
            updates=updates,
            threshold=threshold,
            temporal_memory=temporal_memory,
        )

        accepted_ids = eval_result.accepted_client_ids
        if not accepted_ids:
            # Fallback to all if zero accepted (safety)
            accepted_ids = [u.client_id for u in updates]

        # Aggregate raw state dicts for accepted clients
        first_cid = accepted_ids[0]
        ref_state = raw_state_dicts[first_cid]
        aggregated_state: Dict[str, np.ndarray] = {}

        for tensor_key in ref_state.keys():
            t_stack = np.stack(
                [raw_state_dicts[cid][tensor_key].astype(np.float32) for cid in accepted_ids],
                axis=0,
            )
            # Coordinate-wise mean over accepted set
            aggregated_state[tensor_key] = np.mean(t_stack, axis=0).astype(np.float32)

        # Save aggregated .safetensors
        os.makedirs(os.path.dirname(os.path.abspath(output_safetensors_path)), exist_ok=True)
        save_file(aggregated_state, output_safetensors_path)

        # Also write adapter_config.json for PEFT compatibility
        config_path = os.path.join(
            os.path.dirname(os.path.abspath(output_safetensors_path)),
            "adapter_config.json",
        )
        adapter_config = {
            "peft_type": "LORA",
            "r": self.r,
            "lora_alpha": self.alpha,
            "target_modules": list(self.target_modules),
            "bias": "none",
            "base_model_name_or_path": model_version,
            "delora_shield_round_id": round_id,
            "delora_shield_accepted_nodes": accepted_ids,
            "delora_shield_slashed_nodes": eval_result.slashed_client_ids,
        }
        with open(config_path, "w") as f:
            json.dump(adapter_config, f, indent=2)

        return eval_result, output_safetensors_path
