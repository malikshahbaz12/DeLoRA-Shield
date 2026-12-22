"""I-28: a Studio round is a normal run, and designated roles never reach the engine.

Scope lock 6 is checked three ways: the firewall is called with the round folder and policy
only; every file the round produces (updates, manifests, audit log, round results, aggregate)
is free of roles, profiles and ring ids; the run is indexed like any other run.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import pytest

from delora_api.index import scan
from delora_api.studio import rounds
from delora_client.simulation.roster import Roster
from delora_common.policy import load_policy

POLICY = load_policy(Path("experiments/lab/synthetic_policy.yaml"))
SECRET_RING = "ring-qx-4471"
ROLE_WORDS = ("malicious", "honest", "designated_role", "sleeper", "start_round", "ring_id")


def ring_roster(n: int = 20, ring: int = 8) -> Roster:
    nodes: list[dict[str, Any]] = [
        {"node_id": f"node-{i:02d}", "designated_role": "honest"} for i in range(n - ring)
    ]
    nodes += [
        {
            "node_id": f"node-{i:02d}",
            "designated_role": "malicious",
            "profile": {"attack": "backdoor", "ring_id": SECRET_RING, "start_round": 1},
        }
        for i in range(n - ring, n)
    ]
    return Roster.model_validate({"nodes": nodes})


def test_engine_gets_only_the_round_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
    real_run = rounds.pipeline.run

    def spy(*args: Any, **kw: Any) -> Any:
        seen.append((args, kw))
        return real_run(*args, **kw)

    monkeypatch.setattr(rounds.pipeline, "run", spy)
    rounds.run_round(
        ring_roster(), session_id="s1", round_index=0, seed=0, runs_root=tmp_path, policy=POLICY
    )
    (args, kw) = seen[0]
    assert isinstance(args[0], Path) and args[1] is POLICY
    assert set(kw) == {"reference_dir", "primary", "stage2_root"} and kw["reference_dir"] is None
    assert kw["stage2_root"] is None  # the policy has no Stage 2 block


def test_no_role_in_any_file_the_round_produces(tmp_path: Path) -> None:
    ro = ring_roster()
    g = None
    for r in range(3):
        g = rounds.run_round(
            ro,
            session_id="s1",
            round_index=r,
            seed=0,
            runs_root=tmp_path,
            policy=POLICY,
            global_state=g,
        ).global_out
    files = [p for p in tmp_path.rglob("*") if p.is_file()]
    names = {p.name for p in files}
    assert "audit.jsonl" in names or any(n.endswith(".jsonl") for n in names), names
    assert not any("_labels" in p.parts for p in files)
    for p in files:
        text = p.read_bytes().decode("latin-1")
        for word in (*ROLE_WORDS, SECRET_RING, "backdoor"):
            assert word not in text, f"{word!r} in {p.relative_to(tmp_path)}"


def test_a_studio_round_is_a_normal_indexed_run(tmp_path: Path) -> None:
    out = rounds.run_round(
        ring_roster(), session_id="s1", round_index=0, seed=0, runs_root=tmp_path, policy=POLICY
    )
    idx = scan(tmp_path)
    assert out.experiment_id == "studio--s1" and out.experiment_id in idx
    assert idx[out.experiment_id].rounds == ("round-000",)
    import json

    m = json.loads((out.round_dir / "manifest.json").read_text())
    assert m["lab"] is True and m["studio"] is True and m["simulated"] is True
    assert m["studio_session"] == "s1"
    assert set(out.verdicts) == {f"node-{i:02d}" for i in range(20)}
    assert sum(out.summary().values()) == 20
    assert set(out.merged) <= set(out.verdicts)


def test_twenty_node_synthetic_round_under_three_seconds(tmp_path: Path) -> None:
    """Acceptance (I-28): simulate, firewall and aggregate one 20-node round in under 3 s."""
    t0 = time.perf_counter()
    out = rounds.run_round(
        ring_roster(), session_id="s1", round_index=0, seed=0, runs_root=tmp_path, policy=POLICY
    )
    assert time.perf_counter() - t0 < 3.0
    assert out.timing_ms["total"] < 3000


def test_rounds_chain_the_global_adapter(tmp_path: Path) -> None:
    ro = ring_roster()
    a = rounds.run_round(
        ro, session_id="s", round_index=0, seed=0, runs_root=tmp_path, policy=POLICY
    )
    assert a.global_out is not None
    b = rounds.run_round(
        ro,
        session_id="s",
        round_index=1,
        seed=0,
        runs_root=tmp_path,
        policy=POLICY,
        global_state=a.global_out,
    )
    from delora_common.artifacts import load_artifact

    g_in, _ = load_artifact(b.round_dir / "global_in.safetensors")
    assert all((g_in[k] == a.global_out[k]).all() for k in g_in)
