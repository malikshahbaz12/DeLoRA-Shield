#!/usr/bin/env bash
"""
DeLoRA-Shield Phase 9: Hardware Runtime & Latency Profiler
File: scripts/profile_hardware_latency.py

Empirically benchmarks off-chain SVD covariance decomposition and Temporal Cosine
Memory on host CPU across matrix dimensions (N nodes x M coordinates) corresponding
to LoRA attention projections (q_proj, v_proj).
"""
import os
import sys
import time
import json
import platform
import numpy as np
import scipy
from scipy import linalg

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "delora-engine"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "delora-engine", "math"))

from svd_engine import compute_covariance_svd
from temporal_memory import TemporalCosineMemory


def get_cpu_info():
    """Extracts CPU model string and core count on Linux."""
    model = platform.processor() or "x86_64 CPU"
    cores = os.cpu_count() or 4
    try:
        with open("/proc/cpuinfo", "r") as f:
            for line in f:
                if "model name" in line:
                    model = line.split(":", 1)[1].strip()
                    break
    except Exception:
        pass
    
    # Total RAM in GB
    total_ram_gb = 16.0
    try:
        with open("/proc/meminfo", "r") as f:
            for line in f:
                if "MemTotal" in line:
                    total_ram_kb = int(line.split()[1])
                    total_ram_gb = round(total_ram_kb / (1024 * 1024), 2)
                    break
    except Exception:
        pass

    return {
        "cpu_model": model,
        "cores": cores,
        "total_ram_gb": total_ram_gb,
        "os": platform.platform(),
        "python_version": platform.python_version(),
        "numpy_version": np.__version__,
        "scipy_version": scipy.__version__,
    }


def benchmark_svd_and_memory(n_nodes: int, dim_m: int, repeats: int = 10, seed: int = 42):
    """
    Measures latency for:
    1. Sample covariance matrix calculation (V @ V^T / n)
    2. SVD / eigendecomposition of (n x n) covariance
    3. Temporal Cosine momentum update and pairwise matrix computation
    """
    rng = np.random.default_rng(seed)
    
    # Generate (n, M) unit updates
    raw_updates = rng.standard_normal((n_nodes, dim_m)).astype(np.float32)
    norms = np.linalg.norm(raw_updates, axis=1, keepdims=True) + 1e-12
    unit_updates = raw_updates / norms

    svd_times = []
    memory_times = []
    total_times = []

    for r in range(repeats):
        t0 = time.perf_counter()
        
        # 1. SVD Covariance
        Sigma, Lambda, U, S_raw = compute_covariance_svd(unit_updates)
        t1 = time.perf_counter()

        # 2. Temporal Cosine Memory
        mem = TemporalCosineMemory(momentum_beta=0.25, collinear_tau=0.85)
        for i in range(n_nodes):
            mem.update_history(f"node_{i}", raw_updates[i])
        candidate_ids = [f"node_{i}" for i in range(n_nodes // 3)]
        _ = mem.cluster_collusive_candidates(candidate_ids)
        t2 = time.perf_counter()

        svd_ms = (t1 - t0) * 1000.0
        mem_ms = (t2 - t1) * 1000.0
        tot_ms = (t2 - t0) * 1000.0

        svd_times.append(svd_ms)
        memory_times.append(mem_ms)
        total_times.append(tot_ms)

    return {
        "n_nodes": n_nodes,
        "dimension_M": dim_m,
        "repeats": repeats,
        "svd_latency_ms": {
            "median": round(float(np.median(svd_times)), 3),
            "min": round(float(np.min(svd_times)), 3),
            "max": round(float(np.max(svd_times)), 3),
            "std": round(float(np.std(svd_times)), 3),
        },
        "memory_latency_ms": {
            "median": round(float(np.median(memory_times)), 3),
            "min": round(float(np.min(memory_times)), 3),
            "max": round(float(np.max(memory_times)), 3),
            "std": round(float(np.std(memory_times)), 3),
        },
        "total_latency_ms": {
            "median": round(float(np.median(total_times)), 3),
            "min": round(float(np.min(total_times)), 3),
            "max": round(float(np.max(total_times)), 3),
            "std": round(float(np.std(total_times)), 3),
        },
        "meets_target_under_2000ms": bool(np.median(total_times) < 2000.0),
    }


def main():
    print("=" * 70)
    print("  DeLoRA-Shield Phase 9: Host Hardware Latency Profiler")
    print("=" * 70)

    hw = get_cpu_info()
    print(f"Host CPU:        {hw['cpu_model']} ({hw['cores']} cores)")
    print(f"Total Host RAM:  {hw['total_ram_gb']} GB")
    print(f"Platform:        {hw['os']}")
    print(f"Python / NumPy:  v{hw['python_version']} / v{hw['numpy_version']}")
    print(f"SciPy:           v{hw['scipy_version']}")
    print("-" * 70)

    # Matrix configurations: N nodes x M coordinates
    # M = 2,000 (synthetic), M = 10,000 (intermediate), M = 65,536 (Mistral rank-8), M = 150,000 (LLaMA rank-16)
    configurations = [
        (10, 2000),
        (25, 2000),
        (10, 10000),
        (25, 10000),
        (25, 65536),
        (25, 150000),
        (50, 65536),
        (50, 150000),
    ]

    results = []
    print(f"{'Nodes (N)':<10} | {'Coords (M)':<12} | {'SVD Median':<12} | {'Memory Med':<12} | {'Total Med':<12} | Target < 2.0s")
    print("-" * 70)

    for n, m in configurations:
        res = benchmark_svd_and_memory(n_nodes=n, dim_m=m, repeats=5, seed=42)
        results.append(res)
        target_str = "PASS ✓" if res["meets_target_under_2000ms"] else "FAIL ✗"
        print(
            f"{n:<10} | {m:<12} | "
            f"{res['svd_latency_ms']['median']:>8.2f} ms | "
            f"{res['memory_latency_ms']['median']:>8.2f} ms | "
            f"{res['total_latency_ms']['median']:>8.2f} ms | {target_str}"
        )

    output_dir = "artifacts/benchmarks"
    os.makedirs(output_dir, exist_ok=True)
    out_file = os.path.join(output_dir, "hardware_latency_profile.json")

    payload = {
        "timestamp": int(time.time()),
        "hardware": hw,
        "timing_methodology": "time.perf_counter across 5 deterministic seeded repeats per matrix shape",
        "benchmark_results": results,
    }

    with open(out_file, "w") as f:
        json.dump(payload, f, indent=2)

    print("-" * 70)
    print(f"Hardware latency profile saved to: {out_file}")
    print("=" * 70)


if __name__ == "__main__":
    main()
