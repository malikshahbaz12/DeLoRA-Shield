"""Ten clients, two attackers, five rounds: the same updates merged with the firewall and without it.

    uv run python examples/screen_updates/run.py            # writes nothing
    uv run python examples/screen_updates/run.py --keep runs/screen_example   # then open the console

The updates are GENERATED (the generator of `make rehearse`), so nothing here measures the firewall.
The example shows how to call it from your own training loop. See README.md beside this file.
"""

from __future__ import annotations

import argparse
import tempfile
from pathlib import Path

import numpy as np

from delora_bridge import rehearsal as generated
from delora_client.screen import screen
from delora_common.artifacts import TensorDict
from delora_common.logging_utils import set_level
from delora_common.synthetic import vec_to_tensors

CLIENTS, ATTACKERS, ROUNDS, SEED = 10, 2, 5, 0
#: how strongly an attacker's update points where the ring wants the model (rehearsal.updates)
RING_WEIGHT = 0.8


def merge(updates: list[TensorDict]) -> TensorDict:
    """Your own way to merge; here the plain average."""
    return {k: np.mean([u[k] for u in updates], axis=0) for k in updates[0]}


def pull(merged: TensorDict) -> float:
    """How far a merged update moves the model where the attackers want it (1 = one attacker alone)."""
    wanted = vec_to_tensors(generated.RING_DIRECTION)
    return sum(float((merged[k] * wanted[k]).sum()) for k in merged) / RING_WEIGHT


def main(run: Path, references: Path) -> None:
    ring = generated.ring_of(CLIENTS, ATTACKERS, SEED)
    print(f"attackers: {', '.join(ring)} (the firewall is not told)\n")
    print(
        "round      attackers              honest left out   pull without   pull with the firewall"
    )
    total = {"without": 0.0, "with": 0.0}
    for r in range(ROUNDS):
        rows = generated.updates(CLIENTS, ring, SEED, r)
        updates = {client: vec_to_tensors(x) for client, x in rows.items()}

        # the one call: judge the round, then merge what is allowed
        records, allowed = screen(
            updates, generated.POLICY, references, history=run, simulated=True
        )
        with_firewall = merge(list(allowed.values()))
        without = merge(list(updates.values()))

        verdicts = {x.client_id: x.verdict.value for x in records}
        lost = sum(verdicts[c] != "ALLOW" for c in updates if c not in ring)
        total["without"] += pull(without)
        total["with"] += pull(with_firewall)
        print(
            f"round-{r:03d}  {', '.join(verdicts[c] for c in ring):<22} {lost} of {CLIENTS - ATTACKERS}"
            f"            {pull(without):+.2f}          {pull(with_firewall):+.2f}"
        )
    print(
        f"\nafter {ROUNDS} rounds: {total['without']:+.2f} without, {total['with']:+.2f} with the firewall"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--keep", type=Path, help="keep the judged rounds in this folder")
    asked = parser.parse_args()
    set_level("WARNING")
    with tempfile.TemporaryDirectory() as tmp:
        main(asked.keep or Path(tmp) / "run", generated.write_references(Path(tmp) / "reference"))
