"""Round simulator CLI (I-08).

python -m delora_client.simulate --config experiments/configs/m2_round.yaml
"""

from __future__ import annotations

import argparse
import json
import time

from delora_client.setup import build_setup
from delora_client.simulation.round import SimContext, simulate_rounds
from delora_common.config import load_config


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", required=True)
    args = ap.parse_args(argv)
    cfg = load_config(args.config)
    t0 = time.perf_counter()
    s = build_setup(cfg)
    ctx = SimContext.create(cfg, s.exp_dir, s.tokenizer, s.base_with_head, s.data)
    results = simulate_rounds(ctx, s.global0)
    print(
        json.dumps(
            {
                "experiment": cfg.name,
                "rounds": [str(r.round_dir) for r in results],
                "wall_seconds": round(time.perf_counter() - t0, 1),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
