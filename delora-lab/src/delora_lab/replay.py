"""Show a recorded round in the console as another policy judged it (P7-06).

The lab judges the same trained rounds with several policies. The console shows one scoring of a round, the one that
counts; for the recorded rounds that is policy 0.3.0. This copies the rounds, with a scoring that another policy left
in them, into a run of its own::

    python -m delora_lab.replay e2_holdout/backdoor-r0.4-a0.5-s3 --policy 0.5.0

Nothing is trained or judged again, the original is not changed, and no result is read from the copy.
"""

from __future__ import annotations

import argparse
import json
import shutil
import tempfile
from pathlib import Path
from typing import Any

from delora_engine.evaluation.detection import LABELS_DIR

NOTE = (
    "A copy of recorded rounds with a scoring that was recorded for them. "
    "Nothing was trained or judged again."
)


class ReplayError(ValueError):
    """What was asked for is not in the runs folder."""


def _scorings(rdir: Path) -> list[tuple[Path, dict[str, Any]]]:
    """Every report that a policy left for this round: its folder and its result."""
    return [
        (file.parent, json.loads(file.read_text(encoding="utf-8")))
        for file in sorted(rdir.glob("firewall/*/round_result.json"))
    ]


def _audit_lines(runs_dir: Path, result: dict[str, Any]) -> list[str]:
    """The lines of one scoring of one round, from whichever experiment's audit log holds them all."""
    keys = ("run_tag", "round_id", "policy_hash")
    wanted = [result[k] for k in keys]
    for log in sorted(runs_dir.glob("[!_]*/audit.jsonl")):
        if log.parent.name.startswith("replay_"):
            continue
        lines = [
            line
            for line in log.read_text(encoding="utf-8").splitlines()
            if [json.loads(line).get(k) for k in keys] == wanted
        ]
        if len(lines) == result["n_clients"]:
            return lines
    return []


def replay(runs_dir: Path, run: str, policy_version: str) -> Path:
    """Copy ``runs_dir/run`` as judged by ``policy_version`` and return the new run's folder."""
    source = runs_dir / run
    rounds = sorted(p for p in source.glob("round-*") if (p / "manifest.json").is_file())
    if not rounds:
        raise ReplayError(f"no rounds in {source}")
    experiment = runs_dir / f"replay_policy_{policy_version}"
    target = experiment / source.name
    with tempfile.TemporaryDirectory(prefix=".replay-", dir=runs_dir) as tmp:
        copy = Path(tmp) / source.name
        audit: list[str] = []
        for rdir in rounds:
            scorings = _scorings(rdir)
            chosen = [(f, r) for f, r in scorings if r["policy_version"] == policy_version]
            if not chosen:
                raise ReplayError(
                    f"policy {policy_version} has not judged {run}/{rdir.name}; "
                    f"these have: {', '.join(sorted({r['policy_version'] for _, r in scorings}))}"
                )
            complete = [(f, lines) for f, r in chosen if (lines := _audit_lines(runs_dir, r))]
            if not complete:
                raise ReplayError(
                    f"no audit log has every line of that scoring of {run}/{rdir.name}"
                )
            report, lines = complete[0]
            audit += lines
            shutil.copytree(rdir, copy / rdir.name, ignore=shutil.ignore_patterns("firewall"))
            shutil.copytree(report, copy / rdir.name / "firewall" / report.name)
            shutil.copy2(report / "round_result.json", copy / rdir.name / "round_result.json")
        if (source / LABELS_DIR).is_dir():  # what the simulator knows; the firewall never sees it
            shutil.copytree(source / LABELS_DIR, copy / LABELS_DIR)
        origin = {"copied_from": run, "policy_version": policy_version, "note": NOTE}
        (copy / "replay.json").write_text(json.dumps(origin, indent=1) + "\n", encoding="utf-8")
        if not target.exists():
            experiment.mkdir(exist_ok=True)
            with (experiment / "audit.jsonl").open("a", encoding="utf-8") as log:
                log.writelines(line + "\n" for line in audit)
            copy.rename(target)
    return target


def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("run", help="experiment/variant, for example e2_holdout/backdoor-r0.4-a0.5-s3")
    ap.add_argument(
        "--policy", required=True, help="version of the policy that judged it, for example 0.5.0"
    )
    ap.add_argument("--runs-dir", type=Path, default=Path("runs"))
    args = ap.parse_args()
    try:
        made = replay(args.runs_dir, args.run, args.policy)
    except ReplayError as exc:
        raise SystemExit(str(exc)) from exc
    print(f"{made}\nIn the console: choose the experiment {made.parent.name}.")


if __name__ == "__main__":
    main()
