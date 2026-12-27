"""P7-03: ``delora_client.screen.screen`` gives the engine's own verdicts to any training loop."""

from __future__ import annotations

import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest

from delora_client.screen import screen
from delora_common.artifacts import TensorDict, build_metadata, save_artifact
from delora_common.policy import load_policy
from delora_common.schemas import Verdict
from delora_common.synthetic import DIM, SPEC_NAME, vec_to_tensors, write_named_round
from delora_engine.firewall import pipeline

LAB = Path(__file__).resolve().parents[2] / "experiments" / "lab"
RULE_V1 = LAB / "synthetic_policy.yaml"
WITH_STAGE_2 = LAB / "rehearsal_policy.yaml"  # rule v2 with class references, and Stage 2
CLASSES = np.linalg.qr(np.random.default_rng(100).normal(size=(DIM, 5)))[0].T
NAMES = [f"node-{i:02d}" for i in range(10)]
RING = ["node-02", "node-05", "node-06", "node-09"]


def rows(round_no: int = 0) -> dict[str, np.ndarray]:
    """Ten updates as in the bridge's rehearsal: the client's class, noise, and one more direction that
    the four of the ring share."""
    noise = np.random.default_rng([3, round_no]).normal(size=(10, DIM)) / np.sqrt(DIM)
    return {
        n: CLASSES[i % 4] + noise[i] + (0.8 * CLASSES[4] if n in RING else 0)
        for i, n in enumerate(NAMES)
    }


def updates(round_no: int = 0) -> dict[str, TensorDict]:
    return {n: vec_to_tensors(x) for n, x in rows(round_no).items()}


@pytest.fixture
def references(tmp_path: Path) -> Path:
    folder = tmp_path / "reference"
    folder.mkdir()
    for c in range(4):
        t = vec_to_tensors(CLASSES[c])
        meta = build_metadata(
            t,
            client_id="coordinator",
            round_id=f"class-{c}",
            model_spec=SPEC_NAME,
            lora_r=8,
            lora_alpha=16,
            kind="coordinator_reference",
        )
        save_artifact(folder / f"class-{c}-s0.safetensors", t, meta)
    return folder


def test_the_verdicts_are_those_of_the_pipeline(tmp_path: Path, references: Path) -> None:
    """Nothing is decided in the wrapper: the same updates in a round folder of the lab give the same
    records, down to the hashes."""
    policy = load_policy(WITH_STAGE_2)
    lab = tmp_path / "lab"
    for r in range(3):
        folder = write_named_round(lab, rows(r), round_id=f"round-{r:03d}")
        want = pipeline.run(folder, policy, reference_dir=references, stage2_root=lab / "_stage2")
        got = screen(
            updates(r),
            policy,
            references,
            tmp_path / "own",
            n_samples=dict.fromkeys(NAMES, 10),
        )
        assert [_plain(x) for x in got.records] == [_plain(x) for x in want.records]
        assert sorted(got.allowed) == want.allowed()


def _plain(record: object) -> dict[str, object]:
    d = record.model_dump(mode="json")  # type: ignore[attr-defined]
    d["extra"].pop("stage1_seconds", None)  # a time, not a verdict
    return dict(d)


def test_only_what_is_allowed_comes_back_and_a_ring_is_blocked_in_its_third_round(
    tmp_path: Path, references: Path
) -> None:
    seen = []
    for r in range(3):
        sent = updates(r)
        records, allowed = screen(sent, WITH_STAGE_2, references, tmp_path / "run")
        assert [x.client_id for x in records] == NAMES
        assert sorted(allowed) == [n for n in NAMES if n not in RING]
        assert all(allowed[n] is sent[n] for n in allowed)  # the caller's own, not a copy
        seen.append({x.verdict for x in records if x.client_id in RING})
    assert seen == [{Verdict.QUARANTINE}, {Verdict.QUARANTINE}, {Verdict.BLOCK}]


def test_an_update_that_is_not_one_is_rejected_and_the_others_are_judged(tmp_path: Path) -> None:
    sent = updates()
    first = next(iter(sent["node-00"]))
    sent["node-00"][first][0, 0] = np.nan
    del sent["node-01"][first]
    sent["node-03"] = {k: v.astype(np.float64) for k, v in sent["node-03"].items()}
    records, allowed = screen(sent, RULE_V1)
    bad = {x.client_id for x in records if x.verdict == Verdict.REJECT}
    assert bad == {"node-00", "node-01", "node-03"}
    assert not bad & set(allowed) and len(records) == 10
    assert all(x.reasons for x in records if x.client_id in bad)


def test_the_history_is_a_run_that_the_console_can_open(tmp_path: Path, references: Path) -> None:
    run = tmp_path / "runs" / "mine"
    for r in range(2):
        screen(updates(r), WITH_STAGE_2, references, run, simulated=True)
    assert [p.name for p in sorted(run.glob("round-*"))] == ["round-000", "round-001"]
    assert len((run / "audit.jsonl").read_text().splitlines()) == 20
    result = json.loads((run / "round-001" / "round_result.json").read_text())
    assert (result["n_clients"], result["simulated"]) == (10, True)
    manifest = json.loads((run / "round-001" / "manifest.json").read_text())
    assert manifest["client_ids"] == NAMES and manifest["created_utc"].endswith("Z")
    with pytest.raises(FileExistsError, match="round-001"):  # a judged round is never judged again
        screen(updates(1), WITH_STAGE_2, references, run, round_id="round-001")


def test_a_round_that_was_cut_off_is_judged_again(tmp_path: Path, references: Path) -> None:
    run = tmp_path / "run"
    for r in range(2):
        screen(updates(r), WITH_STAGE_2, references, run)
    (run / "round-001" / "round_result.json").unlink()  # the engine writes it last
    records, _ = screen(updates(1), WITH_STAGE_2, references, run)
    assert {x.round_id for x in records} == {"round-001"}
    assert [p.name for p in sorted(run.iterdir())] == [
        "_stage2",
        "audit.jsonl",
        "round-000",
        "round-001",
    ]


def test_a_round_of_somebody_else_is_never_touched(tmp_path: Path) -> None:
    """A folder without verdicts can be a training that is under way."""
    folder = tmp_path / "run" / "round-000"
    write_named_round(folder.parent, rows(), round_id="round-000")
    before = {p: p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}
    with pytest.raises(FileExistsError, match="was not made by screen"):
        screen(updates(1), RULE_V1, None, folder.parent)
    assert {p: p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()} == before


def test_without_a_history_nothing_stays_behind(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    assert screen(updates(), RULE_V1).records
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    ("ask", "words"),
    [
        (lambda run: screen(updates(), WITH_STAGE_2, None, run), "class references"),
        (lambda _: screen(updates(), WITH_STAGE_2, "nowhere"), "history"),
        (lambda run: screen(updates(), WITH_STAGE_2, "nowhere", run), "nowhere"),
        (lambda run: screen({}, RULE_V1, None, run), "at least one update"),
        (lambda run: screen({"../x": {}}, RULE_V1, None, run), "client id"),
        (lambda run: screen(updates(), RULE_V1, None, run, round_id="last"), "round id"),
        (
            lambda run: screen(updates(), LAB / "llama_tiny_attribution.yaml", LAB, run),
            "global_adapter",
        ),
    ],
)
def test_what_is_missing_is_said_before_anything_is_written(
    tmp_path: Path, ask: Callable[[Path], object], words: str
) -> None:
    run = tmp_path / "run"
    with pytest.raises((ValueError, FileNotFoundError), match=words):
        ask(run)
    assert not list(run.glob("round-*")) and not (run / "audit.jsonl").exists()


def test_a_node_does_not_need_the_engine(monkeypatch: pytest.MonkeyPatch) -> None:
    """ADR-011: the package of the clients does not depend on the firewall."""
    code = "import sys, delora_client.screen; print(any(m.startswith('delora_engine') for m in sys.modules))"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "False"
    monkeypatch.setitem(sys.modules, "delora_engine.firewall", None)
    with pytest.raises(ImportError, match="delora-engine"):
        screen(updates(), RULE_V1)
