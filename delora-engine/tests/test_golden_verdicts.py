"""Golden verdicts (rule R9): a fixed seed and policy always give the same decisions.

Four 20-client rounds go through the whole firewall (Stage 0, 1 and 2, attribution, round result)
and the trimmed-mean merge. The verdict, stage and reason codes of every client must equal
``golden/verdicts_golden.json`` exactly; scores may differ by 1e-6 (relative) because another CPU's
BLAS rounds differently. The rounds hold all four verdicts: a ring that is quarantined and then
blocked, a one-round honest outlier group, and one update whose hash is wrong (REJECT).

The canonical hash of every shipped policy is part of the golden file too, so no threshold can
change without this test failing.

The file is never regenerated to make a failure go away. Only an intended engine change, with its
ADR, may do it: ``.venv/bin/python delora-engine/tests/test_golden_verdicts.py``.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent))
from helpers import policy
from test_stage1_v2 import _tau, _write_refs, references
from test_stage2_p3_01 import PIPE_S2, _multi_round

from delora_common.artifacts import load_artifact
from delora_common.policy import FirewallPolicy, load_policy, policy_hash
from delora_engine.aggregation.robust import trimmed_mean
from delora_engine.firewall.pipeline import run

REPO = Path(__file__).resolve().parents[2]
GOLDEN = Path(__file__).parent / "golden" / "verdicts_golden.json"
REJECTED = "client-05"
#: measured per run, so never part of the golden file
TIMING = ("stage1_ms", "created_utc")


def _policy() -> FirewallPolicy:
    """Test thresholds for the synthetic rounds, with the shipped attribution rules."""
    base = policy(decision_rule="v2", tau_projected_peer=_tau(references())).model_dump()
    shipped = load_policy(REPO / "policies" / "attribution.yaml").model_dump()
    return FirewallPolicy.model_validate(
        {**base, "attribution": shipped["attribution"], "stage2": PIPE_S2.model_dump()}
    )


def _code(reason: str) -> str:
    return reason.split(" ", maxsplit=1)[0]


def collect(root: Path) -> dict[str, Any]:
    refs = root / "refs"
    _write_refs(refs)
    pol = _policy()
    rounds = []
    for t, rdir in enumerate(_multi_round(root)):
        if t == 2:
            manifest = json.loads((rdir / "manifest.json").read_text())
            manifest["declared_sha256"][REJECTED] = "0" * 64
            (rdir / "manifest.json").write_text(json.dumps(manifest))
        res = run(rdir, pol, reference_dir=refs, stage2_root=root / "run" / "_stage2")
        merged = trimmed_mean(
            [load_artifact(rdir / "updates" / f"{c}.safetensors")[0] for c in res.allowed()]
        )
        summary = json.loads((rdir / "round_result.json").read_text())
        rounds.append(
            {
                "clients": {
                    r.client_id: {
                        "verdict": r.verdict.value,
                        "stage": r.stage,
                        "reasons": [_code(x) for x in r.reasons],
                        "scores": dict(sorted(r.scores.items())),
                        "attribution": r.extra.get("attribution"),
                    }
                    for r in res.records
                },
                "round_result": {k: v for k, v in summary.items() if k not in TIMING},
                "merged_norm": {k: float(np.linalg.norm(v)) for k, v in sorted(merged.items())},
            }
        )
    return {
        "policies": {
            p.name: policy_hash(load_policy(p)) for p in sorted((REPO / "policies").glob("*.yaml"))
        },
        "rounds": rounds,
    }


def _differences(golden: Any, now: Any, where: str = "") -> list[str]:
    if isinstance(golden, dict) and isinstance(now, dict):
        out = [f"{where}/{k}: only on one side" for k in golden.keys() ^ now.keys()]
        for k in golden.keys() & now.keys():
            out += _differences(golden[k], now[k], f"{where}/{k}")
        return out
    if isinstance(golden, list) and isinstance(now, list) and len(golden) == len(now):
        return [
            d
            for i, (a, b) in enumerate(zip(golden, now, strict=True))
            for d in _differences(a, b, f"{where}/{i}")
        ]
    if isinstance(golden, float) and isinstance(now, float):
        same = now == pytest.approx(golden, rel=1e-6, abs=1e-9)
    else:
        same = golden == now
    return [] if same else [f"{where}: {golden!r} -> {now!r}"]


def test_verdicts_and_round_results_are_unchanged(tmp_path: Path) -> None:
    golden = json.loads(GOLDEN.read_text())
    now = json.loads(json.dumps(collect(tmp_path)))
    assert _differences(golden["rounds"], now["rounds"]) == []
    # a new policy file may be added; a shipped one never changes
    assert golden["policies"].items() <= now["policies"].items()


def test_golden_rounds_hold_every_verdict() -> None:
    golden = json.loads(GOLDEN.read_text())
    seen = {c["verdict"] for r in golden["rounds"] for c in r["clients"].values()}
    assert seen == {"ALLOW", "QUARANTINE", "BLOCK", "REJECT"}


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        GOLDEN.write_text(json.dumps(collect(Path(tmp)), indent=1) + "\n")
    print(f"wrote {GOLDEN}")
