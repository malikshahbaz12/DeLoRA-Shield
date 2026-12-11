"""Firewall CLI.

python -m delora_engine.firewall --round runs/<exp>/<round> --policy policies/default.yaml
"""

from __future__ import annotations

import argparse

from delora_common.policy import load_policy
from delora_engine.firewall.pipeline import run


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m delora_engine.firewall", description=__doc__)
    ap.add_argument("--round", required=True, help="round folder (contains updates/)")
    ap.add_argument("--policy", default="policies/default.yaml")
    ap.add_argument("--audit-log", default=None, help="default: <round>/../audit.jsonl")
    ap.add_argument("--run-tag", default=None)
    ap.add_argument(
        "--reference-dir",
        default=None,
        help="coordinator class references for decision rule v2 (default: <round>/reference)",
    )
    args = ap.parse_args(argv)
    res = run(
        args.round,
        load_policy(args.policy),
        audit_log=args.audit_log,
        run_tag=args.run_tag,
        reference_dir=args.reference_dir,
    )
    nan = float("nan")
    print(f"{'client':<14}{'verdict':<12}{'proj.peer':>10}{'peer':>8}{'spectral':>10}  reasons")
    for r in res.records:
        s = r.scores
        print(
            f"{r.client_id:<14}{r.verdict.value:<12}"
            f"{s.get('projected_peer', nan):>10.4f}{s.get('peer', nan):>8.4f}"
            f"{s.get('spectral', nan):>10.4f}  {'; '.join(r.reasons)[:90]}"
        )
    if res.stage1 is not None:
        st = res.stage1
        print(
            f"\nround {res.round_id}: rule {st.decision_rule}, spectral ratio "
            f"{st.spectral_ratio:.4f}, triggered={st.triggered}, "
            f"stage-1 time {st.seconds * 1000:.1f} ms, dim M={st.dim}"
        )


if __name__ == "__main__":
    main()
