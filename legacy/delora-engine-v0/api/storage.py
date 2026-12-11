"""
DeLoRA-Shield Tier 3: Local Traceable Storage Engine
File: delora-engine/api/storage.py

Persists round metadata, client audit records, and benchmark metrics
to local filesystem JSON/JSONL stores with traceable IDs.
"""

import os
import json
import time
from typing import Dict, List, Any, Optional


class LocalStorageManager:
    def __init__(self, base_dir: str = "artifacts"):
        self.base_dir = base_dir
        self.rounds_dir = os.path.join(base_dir, "rounds")
        self.benchmarks_dir = os.path.join(base_dir, "benchmarks")
        self.chain_dir = os.path.join(base_dir, "chain")

        os.makedirs(self.rounds_dir, exist_ok=True)
        os.makedirs(self.benchmarks_dir, exist_ok=True)
        os.makedirs(self.chain_dir, exist_ok=True)

        self.history_file = os.path.join(self.rounds_dir, "rounds_history.jsonl")
        self.events_file = os.path.join(self.chain_dir, "chain_events.jsonl")

    def save_round(self, round_data: Dict[str, Any]) -> None:
        """Saves individual round file and appends to history log."""
        rid = round_data["round_id"]
        round_path = os.path.join(self.rounds_dir, f"round_{rid}.json")
        with open(round_path, "w") as f:
            json.dump(round_data, f, indent=2)

        with open(self.history_file, "a") as f:
            f.write(json.dumps(round_data) + "\n")

    def get_round(self, round_id: int) -> Optional[Dict[str, Any]]:
        """Retrieves round data by round_id."""
        round_path = os.path.join(self.rounds_dir, f"round_{round_id}.json")
        if os.path.exists(round_path):
            with open(round_path, "r") as f:
                return json.load(f)
        return None

    def list_rounds(self) -> List[Dict[str, Any]]:
        """Lists summary metadata of all recorded rounds."""
        rounds = []
        if os.path.exists(self.history_file):
            with open(self.history_file, "r") as f:
                for line in f:
                    if line.strip():
                        try:
                            data = json.loads(line)
                            rounds.append({
                                "round_id": data.get("round_id"),
                                "timestamp": data.get("timestamp"),
                                "scenario_type": data.get("scenario_type"),
                                "total_clients": data.get("total_clients"),
                                "accepted_count": data.get("accepted_count"),
                                "slashed_count": data.get("slashed_count"),
                                "dominant_eigenvalue": data.get("dominant_eigenvalue"),
                                "dynamic_threshold": data.get("dynamic_threshold"),
                            })
                        except Exception:
                            continue
        return sorted(rounds, key=lambda x: x["round_id"], reverse=True)

    def record_chain_event(self, event: Dict[str, Any]) -> None:
        """Appends an on-chain transaction or slashing event to chain log."""
        with open(self.events_file, "a") as f:
            f.write(json.dumps(event) + "\n")

    def get_chain_events(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Retrieves recent on-chain events."""
        events = []
        if os.path.exists(self.events_file):
            with open(self.events_file, "r") as f:
                for line in f:
                    if line.strip():
                        try:
                            events.append(json.loads(line))
                        except Exception:
                            continue
        return events[-limit:]
