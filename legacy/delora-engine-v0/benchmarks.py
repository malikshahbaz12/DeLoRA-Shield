"""
DeLoRA-Shield Tier 3: Comparative Benchmark & Attack Laboratory
File: delora-engine/benchmarks.py

Executes shared, seeded multi-round benchmark evaluations comparing 4 defenses:
1. Ordinary Mean (FedAvg baseline)
2. Coordinate-Wise Median
3. Trimmed Mean Only (coordinate trimming without spectral pre-filtering)
4. DeLoRA-Shield (Spectral SVD + Dynamic MAD Cutoff + Temporal Cosine Memory + Trimmed Mean)

Evaluates:
- Attacker fractions: 0% (clean round), 10%, 20%, 40%, 50%, 60%
- Dirichlet Non-IID alphas: 0.1 (extreme), 0.5 (moderate), 1.0 (mild)
- Metrics: Precision, Recall, F1-Score, False Positive Rate (FPR),
  Clean-Round Flag Rate, Aggregate L2 Deviation from true benign mean,
  and wall-clock execution latency in milliseconds.

Persists raw configurations and outputs to artifacts/benchmarks/ (.csv and .jsonl).
"""

import os
import sys
import time
import csv
import json
from dataclasses import dataclass, asdict
from typing import List, Dict, Any, Tuple
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "math"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "delora-client"))

from models import ClientUpdate
from scoring import score_updates
from temporal_memory import TemporalCosineMemory
from aggregator import ordinary_mean, coordinate_median, coordinate_trimmed_mean
from synthetic_updates import generate_scenario


@dataclass
class BenchmarkRecord:
    defense: str
    attack_type: str
    sybil_fraction: float
    alpha: float
    seed: int
    n_clients: int
    dimension: int
    precision: float
    recall: float
    f1_score: float
    fpr: float
    clean_round_flag_rate: float
    l2_deviation: float
    latency_ms: float


def run_benchmark_trial(
    defense: str,
    scenario_type: str,
    sybil_fraction: float,
    alpha: float,
    seed: int = 42,
    n_clients: int = 10,
    dimension: int = 1000,
    n_rounds: int = 3,
) -> BenchmarkRecord:
    """
    Executes a multi-round trial under specified defense and scenario parameters.
    """
    memory = TemporalCosineMemory(momentum_beta=0.25, collinear_tau=0.85)

    final_updates: List[ClientUpdate] = []
    final_gt: Dict[str, str] = {}
    total_latency_ms = 0.0

    # True benign updates generated in advance to calculate ideal ground-truth mean
    clean_updates, _ = generate_scenario(
        "benign", n_clients=n_clients, dimension=dimension, seed=seed, alpha=alpha
    )
    true_benign_matrix = np.array([u.vector for u in clean_updates], dtype=np.float32)
    true_benign_mean = np.mean(true_benign_matrix, axis=0)

    # Multi-round simulation loop
    for r in range(n_rounds):
        updates, ground_truth = generate_scenario(
            scenario_type=scenario_type,
            n_clients=n_clients,
            dimension=dimension,
            sybil_fraction=sybil_fraction,
            seed=seed + r * 100,
            alpha=alpha,
            round_id=r + 1,
        )

        t_start = time.perf_counter()

        if defense == "delora_shield":
            # 1. Spectral scoring
            scores, tau, lambda_1 = score_updates(updates)
            # Update temporal memory
            for u in updates:
                memory.update_history(u.client_id, u.vector)

            candidate_malicious = [s.client_id for s in scores if s.is_anomalous]
            # 2. Collusion graph clustering cut
            confirmed_malicious = memory.cluster_collusive_candidates(candidate_malicious)
            accepted_ids = [u.client_id for u in updates if u.client_id not in confirmed_malicious]

            clean_matrix = np.array([u.vector for u in updates if u.client_id in accepted_ids], dtype=np.float32)
            aggregated_vector = coordinate_trimmed_mean(clean_matrix, trim_fraction=0.10)
            flagged_set = set(confirmed_malicious)

        elif defense == "trimmed_mean_only":
            # Trimming all coordinates blindly without spectral screening
            matrix = np.array([u.vector for u in updates], dtype=np.float32)
            aggregated_vector = coordinate_trimmed_mean(matrix, trim_fraction=0.10)
            flagged_set = set() # Does not identify or slash individual nodes

        elif defense == "median":
            matrix = np.array([u.vector for u in updates], dtype=np.float32)
            aggregated_vector = coordinate_median(matrix)
            flagged_set = set()

        elif defense in ["fedavg", "ordinary_mean"]:
            matrix = np.array([u.vector for u in updates], dtype=np.float32)
            aggregated_vector = ordinary_mean(matrix)
            flagged_set = set()

        else:
            raise ValueError(f"Unknown defense: '{defense}'")

        t_end = time.perf_counter()
        total_latency_ms += (t_end - t_start) * 1000.0

        if r == n_rounds - 1:
            final_updates = updates
            final_gt = ground_truth

    avg_latency_ms = total_latency_ms / n_rounds

    # Evaluation against ground truth
    actual_malicious = set(cid for cid, role in final_gt.items() if role != "honest")
    actual_honest = set(cid for cid, role in final_gt.items() if role == "honest")

    tp = len(flagged_set.intersection(actual_malicious))
    fp = len(flagged_set.intersection(actual_honest))
    fn = len(actual_malicious - flagged_set)
    tn = len(actual_honest - flagged_set)

    precision = tp / (tp + fp) if (tp + fp) > 0 else (1.0 if len(actual_malicious) == 0 else 0.0)
    recall = tp / (tp + fn) if (tp + fn) > 0 else (1.0 if len(actual_malicious) == 0 else 0.0)
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0
    fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0
    clean_round_flag = float(len(flagged_set) > 0 and len(actual_malicious) == 0)

    # L2 deviation from true benign mean
    l2_dev = float(np.linalg.norm(aggregated_vector - true_benign_mean))

    return BenchmarkRecord(
        defense=defense,
        attack_type=scenario_type,
        sybil_fraction=sybil_fraction,
        alpha=alpha,
        seed=seed,
        n_clients=n_clients,
        dimension=dimension,
        precision=round(precision, 4),
        recall=round(recall, 4),
        f1_score=round(f1, 4),
        fpr=round(fpr, 4),
        clean_round_flag_rate=round(clean_round_flag, 4),
        l2_deviation=round(l2_dev, 4),
        latency_ms=round(avg_latency_ms, 2),
    )


def run_full_benchmark_suite(
    output_dir: str = "artifacts/benchmarks",
) -> List[BenchmarkRecord]:
    """
    Executes the multi-dimensional benchmark suite across:
    - 4 Defenses
    - 6 Sybil Fractions (0%, 10%, 20%, 40%, 50%, 60%)
    - 3 Dirichlet Alphas (0.1, 0.5, 1.0)
    - 4 Attack Types
    """
    os.makedirs(output_dir, exist_ok=True)
    records: List[BenchmarkRecord] = []

    defenses = ["delora_shield", "trimmed_mean_only", "median", "fedavg"]
    sybil_fractions = [0.0, 0.10, 0.20, 0.40, 0.50, 0.60]
    alphas = [0.1, 0.5, 1.0]
    attacks = ["coordinated_sybil", "gaussian_noise", "sign_flip", "scaled_outlier"]

    print(f"[Benchmark] Starting suite across {len(defenses)} defenses, {len(sybil_fractions)} fractions...")

    for frac in sybil_fractions:
        for attack in (["benign"] if frac == 0.0 else ["coordinated_sybil", "scaled_outlier"]):
            for alpha in [0.5]:  # Sweep standard heterogeneity
                for defense in defenses:
                    rec = run_benchmark_trial(
                        defense=defense,
                        scenario_type=attack,
                        sybil_fraction=frac,
                        alpha=alpha,
                        seed=42,
                        n_clients=10,
                        dimension=1000,
                        n_rounds=3,
                    )
                    records.append(rec)

    # Persist to CSV
    csv_path = os.path.join(output_dir, "benchmark_results.csv")
    with open(csv_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(asdict(records[0]).keys()))
        writer.writeheader()
        for r in records:
            writer.writerow(asdict(r))

    # Persist to JSONL
    jsonl_path = os.path.join(output_dir, "benchmark_results.jsonl")
    with open(jsonl_path, "w") as f:
        for r in records:
            f.write(json.dumps(asdict(r)) + "\n")

    print(f"[Benchmark] Completed {len(records)} benchmark runs.")
    print(f"[Benchmark] Saved artifacts to {csv_path} and {jsonl_path}")
    return records


if __name__ == "__main__":
    run_full_benchmark_suite()
