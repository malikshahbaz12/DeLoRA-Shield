"""DeLoRA-Shield client package."""

from __future__ import annotations

from typing import Any

__version__ = "0.4.0.dev0"


def __getattr__(name: str) -> Any:
    # Lazy, so `import delora_client` stays light (no numpy/pydantic/torch at import time).
    if name == "simulate_round_from_roster":
        from delora_client.simulation.roster import simulate_round_from_roster

        return simulate_round_from_roster
    raise AttributeError(name)


__all__ = ["simulate_round_from_roster"]
