"""Accuracy and attack success of the model after each round, as the run wrote them down.

* A run trained from the command line keeps ``federated_state.json``, which grows with every round,
  so a training that takes hours is measured on screen while it runs. Its ``results.json`` holds the
  same rows once the last round is done.
* The vulnerability runs (V-1) share one ``results.json`` beside their variants.

A Studio session keeps its measurements in the database (``StudioService.measured``).
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from delora_api.index import RunEntry
from delora_api.readers import read_json

STATE_FILE = "federated_state.json"
#: Key of the model before the first round.
START = "init"
#: (clean test accuracy, attack success rate)
Metrics = tuple[float | None, float | None]


def _json(path: Path) -> Any:
    try:
        return read_json(path)
    except (OSError, ValueError):
        return None


def _rows(value: Any) -> list[dict[str, Any]]:
    return [r for r in value if isinstance(r, dict)] if isinstance(value, list) else []


def _metrics(row: dict[str, Any]) -> Metrics:
    def number(value: Any) -> float | None:
        ok = isinstance(value, int | float) and math.isfinite(value)
        return float(value) if ok else None

    return number(row.get("cta")), number(row.get("asr"))


def federated_rounds(run_dir: Path) -> dict[str, dict[str, Any]]:
    """Round id -> what a run trained from the command line wrote down after that round: ``allowed``
    (the clients it merged) and ``row`` (what it measured). Empty for every other run."""
    state = _json(run_dir / STATE_FILE)
    rounds = state.get("rounds") if isinstance(state, dict) else None
    return {f"round-{r['round']:03d}": r for r in _rows(rounds) if isinstance(r.get("round"), int)}


def measured(entry: RunEntry) -> dict[str, Metrics]:
    """Round id, or ``START``, -> what was measured then."""
    out: dict[str, Metrics] = {}
    for r in _rows(_json(entry.path / "results.json")):
        if isinstance(r.get("round_id"), str):
            out[r["round_id"]] = _metrics(r)
    for rid, r in federated_rounds(entry.path).items():
        if isinstance(r.get("row"), dict):
            out[rid] = _metrics(r["row"])
    state = _json(entry.path / STATE_FILE)
    if isinstance(state, dict) and isinstance(state.get("initial"), dict):
        out[START] = _metrics(state["initial"])
    if entry.variant is not None:  # V-1: one chain per aggregator and ratio, "fedavg-r0.4"
        for r in _rows(_json(entry.path.parent / "results.json")):
            ratio, after = r.get("ratio"), r.get("after")
            if not (isinstance(ratio, int | float) and isinstance(after, str)):
                continue
            if f"{r.get('aggregator')}-r{ratio:g}" == entry.variant:
                out[after] = _metrics(r)
    return out
