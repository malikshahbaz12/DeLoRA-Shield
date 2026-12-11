"""
DeLoRA-Shield Prometheus Metrics Exporter
File: delora-engine/api/metrics.py

Provides production Prometheus metric exposition conforming to standard Prometheus text format.
Exposed via GET /metrics on the FastAPI daemon.
"""

import time
from typing import Dict, Any


class PrometheusMetricsRegistry:
    def __init__(self):
        self.rounds_total = 0
        self.dominant_eigenvalue = 0.0
        self.mad_threshold = 0.0
        self.last_inspection_latency_ms = 0.0
        self.tokens_slashed_total = 0.0
        self.tokens_burned_total = 0.0
        self.tokens_rewarded_total = 0.0
        self.honest_nodes_count = 0
        self.quarantined_nodes_count = 0
        self.non_iid_nodes_count = 0
        self.current_policy = "BALANCED"

    def update_round_metrics(
        self,
        round_id: int,
        dominant_eigenvalue: float,
        mad_threshold: float,
        latency_ms: float,
        honest_count: int,
        quarantined_count: int,
        non_iid_count: int,
        slashed_amount: float = 0.0,
        policy: str = "BALANCED",
    ):
        self.rounds_total = round_id
        self.dominant_eigenvalue = dominant_eigenvalue
        self.mad_threshold = mad_threshold
        self.last_inspection_latency_ms = latency_ms
        self.honest_nodes_count = honest_count
        self.quarantined_nodes_count = quarantined_count
        self.non_iid_nodes_count = non_iid_count
        self.current_policy = policy

        if slashed_amount > 0:
            self.tokens_slashed_total += slashed_amount
            self.tokens_burned_total += slashed_amount * 0.50
            self.tokens_rewarded_total += slashed_amount * 0.50

    def render(self) -> str:
        lines = [
            "# HELP delora_consensus_rounds_total Total number of completed consensus rounds.",
            "# TYPE delora_consensus_rounds_total counter",
            f"delora_consensus_rounds_total {self.rounds_total}",
            "",
            "# HELP delora_dominant_eigenvalue Dominant covariance eigenvalue (lambda_1).",
            "# TYPE delora_dominant_eigenvalue gauge",
            f"delora_dominant_eigenvalue {self.dominant_eigenvalue:.6f}",
            "",
            "# HELP delora_dynamic_mad_threshold Dynamic MAD anomaly cutoff threshold.",
            "# TYPE delora_dynamic_mad_threshold gauge",
            f"delora_dynamic_mad_threshold {self.mad_threshold:.6f}",
            "",
            "# HELP delora_inspection_duration_milliseconds Deep Tensor Inspection execution time in ms.",
            "# TYPE delora_inspection_duration_milliseconds gauge",
            f"delora_inspection_duration_milliseconds {self.last_inspection_latency_ms:.3f}",
            "",
            "# HELP delora_active_participants Number of nodes categorized in the last consensus round.",
            "# TYPE delora_active_participants gauge",
            f'delora_active_participants{{status="honest"}} {self.honest_nodes_count}',
            f'delora_active_participants{{status="quarantined"}} {self.quarantined_nodes_count}',
            f'delora_active_participants{{status="non_iid_preserved"}} {self.non_iid_nodes_count}',
            "",
            "# HELP delora_tokens_slashed_total Cumulative DLORA collateral slashed from malicious nodes.",
            "# TYPE delora_tokens_slashed_total counter",
            f"delora_tokens_slashed_total {self.tokens_slashed_total:.2f}",
            "",
            "# HELP delora_tokens_burned_total Cumulative DLORA collateral burned to zero address.",
            "# TYPE delora_tokens_burned_total counter",
            f"delora_tokens_burned_total {self.tokens_burned_total:.2f}",
            "",
            "# HELP delora_tokens_rewarded_total Cumulative DLORA bounty rewards distributed to honest nodes.",
            "# TYPE delora_tokens_rewarded_total counter",
            f"delora_tokens_rewarded_total {self.tokens_rewarded_total:.2f}",
            "",
            "# HELP delora_firewall_policy Active security profile configuration.",
            "# TYPE delora_firewall_policy gauge",
            f'delora_firewall_policy{{profile="{self.current_policy}"}} 1',
        ]
        return "\n".join(lines) + "\n"


# Singleton instance
global_metrics_registry = PrometheusMetricsRegistry()
