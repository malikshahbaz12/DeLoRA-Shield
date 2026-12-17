"""Firewall Stage 2: temporal cosine memory (M4). Interface stub at the 40% submission.

Planned M4 behaviour (FR-7, ADR-005):
* history is keyed by stable client_id (later: wallet address), never by list position;
* for each client keep a directional momentum H_i(t) = beta * H_i(t-1) + (1 - beta) * x_i(t);
* BLOCK only when BOTH hold: the client is QUARANTINEd by Stage 1 this round (spectral spike)
  AND its direction is persistent (cos(H_i, x_i) above a policy threshold for k rounds);
* new identities are on probation (QUARANTINE-weighted) for their first k rounds, so an
  attacker cannot shed history by switching wallets.

At 40% the stub returns Stage 1's decisions unchanged, so BLOCK is never issued.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

# Reported through delora_engine.capabilities() (I-27): True once the M4 behaviour above exists.
IMPLEMENTED = False


def apply(
    stage1: Mapping[str, tuple[bool, list[str]]],
    history: Mapping[str, Sequence[Mapping[str, Any]]] | None = None,
) -> dict[str, tuple[bool, bool, list[str]]]:
    """Return client_id -> (quarantine, block, reasons). Stub: block is always False."""
    del history  # used from M4
    return {cid: (q, False, list(reasons)) for cid, (q, reasons) in stage1.items()}
