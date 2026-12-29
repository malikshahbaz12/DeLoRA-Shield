"""A recorded round, shown in the console as another policy judged it (P7-06)."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
import yaml
from fastapi.testclient import TestClient

from delora_api.app import create_app
from delora_api.settings import Settings
from delora_common.hashing import sha256_file
from delora_common.policy import FirewallPolicy, load_policy
from delora_common.synthetic import SPEC_NAME, honest_rows, sybil_rows, unit, write_round
from delora_engine.firewall import pipeline
from delora_lab.replay import ReplayError, replay

REPO = Path(__file__).resolve().parents[1]
VARIANT = "backdoor-r0.4-a0.5-s3"


def _policy(tmp_path: Path, version: str, *, spectral: bool) -> FirewallPolicy:
    """The first rule of the project for generated updates, with its spectral check or without it."""
    text = yaml.safe_load((REPO / "policies/v1.yaml").read_text(encoding="utf-8"))
    text |= {"version": version, "model": SPEC_NAME}
    text["stage1"]["enabled"] = spectral
    path = tmp_path / f"{version}.yaml"
    path.write_text(yaml.safe_dump(text), encoding="utf-8")
    return load_policy(path)


@pytest.fixture
def runs(tmp_path: Path) -> Path:
    """A sweep judged by 0.2.0, and afterwards by 0.2.9 for another experiment, as the lab does it."""
    root = tmp_path / "runs"
    rng = np.random.default_rng(3)
    rows = np.concatenate([honest_rows(6, rng), sybil_rows(4, rng, unit(rng))])
    rdir = write_round(root / "sweep" / VARIANT, rows)
    manifest = json.loads((rdir / "manifest.json").read_text(encoding="utf-8"))
    (rdir / "manifest.json").write_text(json.dumps({**manifest, "simulated": True}))
    roles = {f"client-{i:02d}": "honest" if i < 6 else "backdoor" for i in range(10)}
    truth = {"round_id": "round-000", "labels": roles, "attack": {"name": "backdoor"}}
    (rdir.parent / "_labels").mkdir()
    (rdir.parent / "_labels/round-000.json").write_text(json.dumps(truth), encoding="utf-8")
    for policy, audit, primary in (
        (_policy(tmp_path, "0.2.0", spectral=True), root / "sweep/audit.jsonl", True),
        (_policy(tmp_path, "0.2.9", spectral=False), root / "later/audit.jsonl", False),
    ):
        audit.parent.mkdir(exist_ok=True)
        tag = f"{VARIANT}|v1@{policy.version}"
        pipeline.run(rdir, policy, audit_log=audit, run_tag=tag, primary=primary)
    return root


def _files(root: Path) -> dict[str, str]:
    return {str(p.relative_to(root)): sha256_file(p) for p in root.rglob("*") if p.is_file()}


def test_the_console_shows_the_round_as_the_other_policy_judged_it(runs: Path) -> None:
    before = _files(runs)
    made = replay(runs, f"sweep/{VARIANT}", "0.2.9")

    assert made == runs / "replay_policy_0.2.9" / VARIANT
    with TestClient(
        create_app(Settings(RUNS_DIR=runs, INDEX_TTL_S=0.0)), base_url="http://localhost"
    ) as api:
        ids = [e["id"] for e in api.get("/api/v1/experiments").json()["items"]]
        assert f"replay_policy_0_2_9--{VARIANT.replace('.', '_')}" in ids
        url = f"/api/v1/experiments/{next(i for i in ids if i.startswith('replay'))}"
        (shown,) = api.get(f"{url}/rounds").json()["items"]
        assert shown["policy_version"] == "0.2.9"
        assert shown["verdict_counts"]["ALLOW"] == 10
        lines = api.get(f"{url}/audit").json()["items"]
        assert len(lines) == 10 and all(line["current"] for line in lines)
        (monitor,) = api.get(f"{url.replace('experiments', 'runs')}/attacks").json()["rounds"]
        assert monitor["attackers"] == 4  # the simulator's answer comes along, as for the original
        original = api.get(f"/api/v1/experiments/sweep--{VARIANT.replace('.', '_')}/rounds").json()
        assert original["items"][0]["policy_version"] == "0.2.0"
        assert original["items"][0]["verdict_counts"]["QUARANTINE"] == 4
    after = _files(runs)
    assert {k: v for k, v in after.items() if not k.startswith("replay_")} == before


def test_a_second_time_changes_nothing(runs: Path) -> None:
    replay(runs, f"sweep/{VARIANT}", "0.2.9")
    once = _files(runs)
    replay(runs, f"sweep/{VARIANT}", "0.2.9")
    assert _files(runs) == once


def test_a_scoring_that_does_not_exist_is_refused_with_those_that_do(runs: Path) -> None:
    with pytest.raises(ReplayError, match=r"0\.9\.9.*0\.2\.0, 0\.2\.9"):
        replay(runs, f"sweep/{VARIANT}", "0.9.9")
    with pytest.raises(ReplayError, match="no rounds"):
        replay(runs, "sweep/other", "0.2.9")
    assert not list(runs.glob("replay_*"))


def test_a_scoring_without_its_lines_in_the_audit_log_is_refused(runs: Path) -> None:
    """Without them the console would show a round without its clients."""
    log = runs / "later/audit.jsonl"
    log.write_text("".join(log.read_text().splitlines(keepends=True)[:-1]), encoding="utf-8")
    with pytest.raises(ReplayError, match="audit"):
        replay(runs, f"sweep/{VARIANT}", "0.2.9")
    assert not list(runs.glob("replay_*"))


def test_it_says_where_it_comes_from(runs: Path) -> None:
    made = replay(runs, f"sweep/{VARIANT}", "0.2.9")
    note = json.loads((made / "replay.json").read_text(encoding="utf-8"))
    assert note == {
        "copied_from": f"sweep/{VARIANT}",
        "policy_version": "0.2.9",
        "note": "A copy of recorded rounds with a scoring that was recorded for them. "
        "Nothing was trained or judged again.",
    }


def test_another_scoring_by_the_same_policy_does_not_get_in_the_way(
    runs: Path, tmp_path: Path
) -> None:
    """The matrix (P7-01) judged the same rounds again and keeps its audit lines elsewhere."""
    pipeline.run(
        runs / "sweep" / VARIANT / "round-000",
        _policy(tmp_path, "0.2.9", spectral=False),
        audit_log=runs / "_matrix/audit.jsonl",
        run_tag=f"{VARIANT}|matrix",
        primary=False,
    )
    made = replay(runs, f"sweep/{VARIANT}", "0.2.9")
    shown = json.loads((made / "round-000/round_result.json").read_text(encoding="utf-8"))
    assert shown["run_tag"] == f"{VARIANT}|v1@0.2.9"
