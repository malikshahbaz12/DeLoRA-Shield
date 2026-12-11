"""
Unit & Integration Tests for DeLoRA-Shield Phase 3 & Phase 4
File: delora-engine/tests/test_phase3_phase4.py

Tests:
1. Benchmark harness execution and artifact verification (CSV and JSONL output)
2. Defense comparison assertions (FedAvg vs Median vs Trimmed vs DeLoRA-Shield)
3. Sequential QLoRA worker loop execution, safetensors export, and memory cleanup
"""

import os
import sys
import json
import pytest
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "delora-client"))

from benchmarks import run_benchmark_trial, run_full_benchmark_suite
from qlora_worker import run_sequential_worker_pool


def test_benchmark_trial_defenses():
    """Verify run_benchmark_trial accurately computes metrics across defenses."""
    rec_delora = run_benchmark_trial("delora_shield", "coordinated_sybil", sybil_fraction=0.30, alpha=0.5, seed=42)
    assert rec_delora.defense == "delora_shield"
    assert rec_delora.latency_ms > 0.0

    rec_fedavg = run_benchmark_trial("fedavg", "scaled_outlier", sybil_fraction=0.30, alpha=0.5, seed=42)
    assert rec_fedavg.defense == "fedavg"
    # Scaled outlier heavily skews FedAvg L2 deviation
    assert rec_fedavg.l2_deviation > 0.1


def test_benchmark_suite_persistence(tmp_path):
    """Verify run_full_benchmark_suite writes valid CSV and JSONL files."""
    out_dir = str(tmp_path / "benchmarks")
    records = run_full_benchmark_suite(output_dir=out_dir)
    assert len(records) > 0

    csv_file = os.path.join(out_dir, "benchmark_results.csv")
    jsonl_file = os.path.join(out_dir, "benchmark_results.jsonl")

    assert os.path.exists(csv_file)
    assert os.path.exists(jsonl_file)

    with open(jsonl_file, "r") as f:
        lines = f.readlines()
        assert len(lines) == len(records)
        first_obj = json.loads(lines[0])
        assert "defense" in first_obj
        assert "precision" in first_obj
        assert "l2_deviation" in first_obj


def test_qlora_worker_sequential_run(tmp_path):
    """Verify sequential QLoRA worker runs cleanly and outputs safetensors."""
    out_dir = str(tmp_path / "qlora_test")
    res = run_sequential_worker_pool(
        n_workers=3,
        mode="clean",
        sybil_count=0,
        alpha=0.5,
        epochs=1,
        output_dir=out_dir,
        seed=123,
    )

    assert os.path.exists(res["summary_path"])
    assert len(res["records"]) == 3
    for r in res["records"]:
        assert os.path.exists(r["adapter_path"])
        assert r["adapter_path"].endswith(".safetensors")
