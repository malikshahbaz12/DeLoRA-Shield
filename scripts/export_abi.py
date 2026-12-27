"""The interfaces of the contracts for the bridge, taken from what Foundry compiled.

make abi            # forge build, then writes delora-bridge/src/delora_bridge/abi/*.json
python scripts/export_abi.py --check     # fails when they are out of date (CI, after forge build)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
BUILT = REPO / "delora-contracts" / "out"
OUT = REPO / "delora-bridge" / "src" / "delora_bridge" / "abi"
CONTRACTS = (
    "DeLoRAToken",
    "ReportCouncil",
    "RoundCoordinator",
    "RoundSeals",
    "SlashingEngine",
    "StakingVault",
)


def interface(name: str, built: Path = BUILT) -> str:
    artifact = json.loads((built / f"{name}.sol" / f"{name}.json").read_text(encoding="utf-8"))
    return json.dumps(artifact["abi"], indent=1) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="write nothing, fail on a difference")
    ap.add_argument("--built", type=Path, default=BUILT, help="Foundry's output folder")
    args = ap.parse_args(argv)
    if not args.built.is_dir():
        sys.stderr.write(f"{args.built} does not exist: run `forge build` in delora-contracts\n")
        return 2
    stale = []
    for name in CONTRACTS:
        path, text = OUT / f"{name}.json", interface(name, args.built)
        if path.is_file() and path.read_text(encoding="utf-8") == text:
            continue
        stale.append(name)
        if not args.check:
            OUT.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
    if args.check and stale:
        sys.stderr.write(f"out of date: {', '.join(stale)}. Run `make abi` and commit the files.\n")
        return 1
    print(
        f"interfaces: {len(CONTRACTS)} contracts, {len(stale)} {'stale' if args.check else 'written'}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
