"""
DeLoRA-Shield Enterprise Test Suite: Policy Engine, Regulatory Compliance & Adapter Pipeline
File: tests/test_policy_and_compliance.py
"""

import os
import sys
import json
import pytest
import numpy as np
from safetensors.numpy import save_file

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from delora_engine.models import ClientUpdate, ClientDecisionStatus
from delora_engine.policy_engine import (
    PolicyEngine,
    SecurityProfile,
    SecurityProfileConfig,
    PREDEFINED_PROFILES,
)
from delora_engine.compliance_engine import (
    compute_sha256_merkle_root,
    generate_audit_certificate,
    save_certificate_to_file,
    verify_certificate_integrity,
    AuditCertificate,
)
from delora_engine.adapter_pipeline import AdapterPipeline
from delora_engine.temporal_memory import TemporalCosineMemory


@pytest.fixture
def sample_client_updates():
    rng = np.random.default_rng(42)
    dim = 200
    base_clean = rng.normal(0, 0.05, size=dim).astype(np.float32)

    updates = []
    # 4 honest domain specialists (small benign perturbations)
    for i in range(4):
        vec = base_clean + rng.normal(0, 0.02, size=dim).astype(np.float32)
        updates.append(
            ClientUpdate(
                client_id=f"0xhonest_{i:02d}",
                round_id=1,
                model_version="test-lora-v1",
                vector=vec,
            )
        )

    # 2 colluding Sybil nodes (aligned along a shared direction)
    sybil_dir = rng.normal(0, 1.0, size=dim).astype(np.float32)
    sybil_dir = sybil_dir / np.linalg.norm(sybil_dir)
    for j in range(2):
        vec = base_clean + 1.2 * sybil_dir + rng.normal(0, 0.01, size=dim).astype(np.float32)
        updates.append(
            ClientUpdate(
                client_id=f"0xsybil_{j:02d}",
                round_id=1,
                model_version="test-lora-v1",
                vector=vec,
            )
        )

    return updates


def test_policy_engine_profiles_and_switching(sample_client_updates):
    engine = PolicyEngine(SecurityProfile.BALANCED)
    assert engine.active_profile.profile == SecurityProfile.BALANCED

    profiles = engine.list_profiles()
    assert "STRICT" in profiles
    assert "BALANCED" in profiles
    assert "PERMISSIVE" in profiles

    # Switch to STRICT
    strict_cfg = engine.set_active_profile(SecurityProfile.STRICT)
    assert strict_cfg.profile == SecurityProfile.STRICT
    assert engine.active_profile.anomaly_threshold == 2.0
    assert engine.active_profile.require_multi_round_for_slash is False

    # Execute round under STRICT profile
    mem = TemporalCosineMemory()
    result = engine.evaluate_round(sample_client_updates, temporal_memory=mem)
    assert len(result.slashed_client_ids) >= 2
    assert "0xsybil_00" in result.slashed_client_ids
    assert "0xsybil_01" in result.slashed_client_ids


def test_policy_engine_spectrum_adaptive_calibration():
    engine = PolicyEngine(SecurityProfile.BALANCED)
    
    # Normal spectrum
    normal_eigs = [1.0, 0.8, 0.6, 0.4]
    cfg_normal = engine.adapt_to_spectrum(normal_eigs)
    assert cfg_normal.mad_cutoff_multiplier == 3.0

    # Extreme condition number (kappa > 100) indicating extreme natural variance drift
    drift_eigs = [500.0, 10.0, 5.0, 0.5]
    cfg_adapted = engine.adapt_to_spectrum(drift_eigs)
    assert "ADAPTED" in cfg_adapted.description
    assert cfg_adapted.mad_cutoff_multiplier > 3.0


def test_compliance_engine_merkle_root_and_seal(sample_client_updates):
    hashes = [
        "0x1111111111111111111111111111111111111111111111111111111111111111",
        "0x2222222222222222222222222222222222222222222222222222222222222222",
        "0x3333333333333333333333333333333333333333333333333333333333333333",
    ]
    merkle_root = compute_sha256_merkle_root(hashes)
    assert merkle_root.startswith("0x")
    assert len(merkle_root) == 66

    # Verify deterministic property
    assert compute_sha256_merkle_root(hashes) == merkle_root

    # Evaluate round
    engine = PolicyEngine(SecurityProfile.BALANCED)
    mem = TemporalCosineMemory()
    eval_res = engine.evaluate_round(sample_client_updates, temporal_memory=mem)

    # Generate Audit Certificate
    cert = generate_audit_certificate(
        eval_result=eval_res,
        client_updates=sample_client_updates,
        profile=engine.active_profile,
        on_chain_tx_hashes={"RoundCommit": "0xabc123", "DisputeSlash": "0xdef456"},
    )

    assert cert.certificate_id.startswith("WIC-0001-")
    assert cert.round_id == 1
    assert cert.total_clients == 6
    assert cert.fpir_rate == "0.00%"
    assert "eu_ai_act" in cert.compliance_attestation
    assert "Article 15" in cert.compliance_attestation["eu_ai_act"]

    # Verify cryptographic seal
    assert verify_certificate_integrity(cert.to_dict()) is True

    # Tampered certificate must fail verification
    tampered = cert.to_dict()
    tampered["dominant_eigenvalue"] = 999.999
    assert verify_certificate_integrity(tampered) is False

    # Save to disk
    test_out = "artifacts/test_certs"
    paths = save_certificate_to_file(cert, output_dir=test_out)
    assert os.path.exists(paths["json_path"])
    assert os.path.exists(paths["markdown_path"])

    with open(paths["markdown_path"], "r") as f:
        md_content = f.read()
    assert "OFFICIAL REGULATORY AUDIT CERTIFICATE" in md_content
    assert "European Union AI Act" in md_content


def test_adapter_pipeline_end_to_end(tmp_path):
    pipeline = AdapterPipeline(r=4, alpha=8)
    d_in = 64
    d_out = 64
    r = 4

    rng = np.random.default_rng(123)

    # Create dummy safetensors files for 3 clients
    client_files = []
    for cid in ["client_A", "client_B", "client_C"]:
        tensors = {
            "base_model.model.layers.0.self_attn.q_proj.lora_A.weight": rng.normal(0, 0.01, (r, d_in)).astype(np.float32),
            "base_model.model.layers.0.self_attn.q_proj.lora_B.weight": rng.normal(0, 0.01, (d_out, r)).astype(np.float32),
            "base_model.model.layers.0.self_attn.v_proj.lora_A.weight": rng.normal(0, 0.01, (r, d_in)).astype(np.float32),
            "base_model.model.layers.0.self_attn.v_proj.lora_B.weight": rng.normal(0, 0.01, (d_out, r)).astype(np.float32),
        }
        fpath = str(tmp_path / f"{cid}_adapter.safetensors")
        save_file(tensors, fpath)
        client_files.append((cid, fpath))

    # Process all adapters
    processed_updates = []
    for cid, fpath in client_files:
        u, _ = pipeline.extract_client_update_from_safetensors(
            client_id=cid,
            round_id=1,
            model_version="test-model",
            safetensors_path=fpath,
        )
        processed_updates.append(u)

    assert len(processed_updates) == 3
    # Check that vector dimensions match 2 * (d_in * r + d_out * r) = 2 * (256 + 256) = 1024
    expected_dim = 2 * (d_in * r + d_out * r)
    assert processed_updates[0].vector.shape[0] == expected_dim

    # Run inspection
    eval_res = pipeline.inspect_and_filter_round(processed_updates)
    assert len(eval_res.accepted_client_ids) == 3
    assert len(eval_res.slashed_client_ids) == 0

    # Write clean aggregated adapter using process_and_aggregate_adapters
    adapter_records = [{"client_id": cid, "path": fpath} for cid, fpath in client_files]
    out_safetensors = str(tmp_path / "global_clean_adapter" / "adapter_model.safetensors")
    eval_res2, saved_path = pipeline.process_and_aggregate_adapters(
        adapter_records=adapter_records,
        output_safetensors_path=out_safetensors,
    )
    assert os.path.exists(saved_path)
    config_path = os.path.join(os.path.dirname(saved_path), "adapter_config.json")
    assert os.path.exists(config_path)
    with open(config_path, "r") as f:
        cfg = json.load(f)
    assert cfg["peft_type"] == "LORA"
    assert len(cfg["delora_shield_accepted_nodes"]) == 3
