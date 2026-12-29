"""T3.12 (N-12, N-13): how a model was made, from the open-source model to the new adapter.

Every run is written by the real firewall (``synth.py``) or the real Studio round; only the files
around it (adapters, the record of the merge) are put there in the format each kind of run uses.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient

from delora_api.app import create_app
from delora_api.settings import Settings
from delora_api.studio import rounds as studio_rounds
from delora_common.artifacts import TensorDict, build_metadata, load_artifact, save_artifact
from delora_common.policy import load_policy

sys.path.insert(0, str(Path(__file__).parent))
import synth
from test_studio_i28 import ring_roster

REPO = Path(__file__).parents[2]
V1 = "/api/v1"
SOURCES = {
    "model": {
        "name": "distilbert",
        "hf_id": "distilbert-base-uncased",
        "revision": "12040accade4e8a0f71eabdb258fecc2e7e948be",
        "weights_sha256": "5e3f1108e3cb34ee048634875d8482665b65ac713291a7e32396fb18f6ff0063",
    },
    "dataset": {
        "hf_id": "fancyzhx/ag_news",
        "revision": "eb185aade064a813bc0b7f42de02595523103ca4",
    },
}


def _client(runs: Path) -> TestClient:
    return TestClient(
        create_app(Settings(RUNS_DIR=runs, POLICIES_DIR=REPO / "policies", INDEX_TTL_S=0.0))
    )


def _adapter(seed: int) -> TensorDict:
    rng = np.random.default_rng(seed)
    return {k: rng.normal(size=s).astype(np.float32) for k, s in sorted(synth.SHAPES.items())}


def _save(rdir: Path, name: str, tensors: TensorDict) -> str:
    meta = build_metadata(
        tensors,
        client_id="coordinator",
        round_id=rdir.name,
        model_spec=synth.SPEC_NAME,
        lora_r=8,
        lora_alpha=16,
        kind="global_adapter",
    )
    save_artifact(rdir / name, tensors, meta)
    return meta.content_sha256


def _patch(rdir: Path, **extra: Any) -> dict[str, Any]:
    path = rdir / "manifest.json"
    manifest = {**json.loads(path.read_text()), **extra}
    path.write_text(json.dumps(manifest))
    return manifest


def _verdicts(rdir: Path) -> dict[str, str]:
    """client -> verdict, from the audit log the firewall wrote."""
    lines = (rdir.parent / "audit.jsonl").read_text().splitlines()
    records = [json.loads(line) for line in lines]
    return {r["client_id"]: r["verdict"] for r in records if r["round_id"] == rdir.name}


def _federated(runs: Path, n: int = 2) -> list[Path]:
    """A run trained from the command line: each round merges what the firewall allowed."""
    dirs, state = [], []
    for i in range(n):
        rdir = synth.write_round(runs / "fed", f"round-00{i}", seed=i, simulated=True)
        _save(rdir, "global_in.safetensors", _adapter(100 + i))
        _save(rdir, "global_out.safetensors", _adapter(101 + i))
        ids = json.loads((rdir / "manifest.json").read_text())["client_ids"]
        _patch(
            rdir,
            federated=True,
            sources=SOURCES,
            model_spec="distilbert",
            n_samples={c: 100 + j for j, c in enumerate(ids)},
            timing_s={"clients_total": 30.0, **{f"client:{c}": 3.0 for c in ids}},
            config={
                "model": "distilbert",
                "data": {"dataset": "fancyzhx/ag_news"},
                "lora": {"r": 8, "alpha": 16.0},
                "simulation": {"aggregator": "trimmed_mean", "trimmed_beta": 0.2},
            },
        )
        allowed = sorted(c for c, v in _verdicts(rdir).items() if v == "ALLOW")
        row = {"round": i, "round_id": rdir.name, "cta": 0.88 + i / 100, "asr": 0.03}
        state.append({"round": i, "global_out_sha256": "0" * 64, "allowed": allowed, "row": row})
        dirs.append(rdir)
    initial = {"cta": 0.87, "asr": 0.02}
    doc = {"rounds": state, "initial": initial}
    (runs / "fed" / "federated_state.json").write_text(json.dumps(doc))
    return dirs


def _lineage(runs: Path, exp: str, rnd: str) -> dict[str, Any]:
    r = _client(runs).get(f"{V1}/experiments/{exp}/rounds/{rnd}/lineage")
    assert r.status_code == 200, r.text
    body: dict[str, Any] = r.json()
    return body


def test_from_the_open_source_model_to_the_new_one(tmp_path: Path) -> None:
    _, last = _federated(tmp_path)
    body = _lineage(tmp_path, "fed", "round-001")
    assert body["model"] == SOURCES["model"] and body["dataset"] == SOURCES["dataset"]
    assert (body["lora_r"], body["lora_alpha"], body["generator"]) == (8, 16.0, None)
    assert (body["start_cta"], body["start_asr"]) == (0.87, 0.02)
    verdicts = _verdicts(last)
    manifest = json.loads((last / "manifest.json").read_text())
    assert {n["client_id"]: n["verdict"] for n in body["nodes"]} == verdicts
    for n in body["nodes"]:
        cid = n["client_id"]
        assert n["merged"] is (verdicts[cid] == "ALLOW")
        assert n["update_sha256"] == manifest["declared_sha256"][cid]
        assert n["n_samples"] == manifest["n_samples"][cid] and n["train_seconds"] == 3.0
        assert (n["reasons"] == []) is n["merged"]
    first, second = body["steps"]
    allowed = sum(v == "ALLOW" for v in verdicts.values())
    assert second["merge"] == "allowed" and second["method"] == "trimmed_mean"
    assert (second["nodes"], second["merged"]) == (10, allowed) and 0 < allowed < 10
    assert (second["cta"], second["asr"]) == (0.89, 0.03)
    _, start = load_artifact(last / "global_in.safetensors")
    assert second["started_from"] == {
        "artifact": "global_in.safetensors",
        "content_sha256": start.content_sha256,
        "intact": True,
    }
    # the second round starts from the very adapter that the first one made
    assert second["started_from"]["content_sha256"] == first["made"]["content_sha256"]
    assert (first["continues"], second["continues"]) == (None, True)


def test_a_round_that_starts_from_something_else_says_so(tmp_path: Path) -> None:
    _, last = _federated(tmp_path)
    _save(last, "global_in.safetensors", _adapter(7))
    assert _lineage(tmp_path, "fed", "round-000")["steps"][1]["continues"] is False


def test_an_adapter_changed_after_it_was_saved_is_not_intact(tmp_path: Path) -> None:
    first, _ = _federated(tmp_path)
    path = first / "global_out.safetensors"
    data = bytearray(path.read_bytes())
    data[-1] ^= 0xFF  # one byte of one number
    path.write_bytes(data)
    step = _lineage(tmp_path, "fed", "round-000")["steps"][0]
    assert step["made"]["intact"] is False and step["started_from"]["intact"] is True


def test_the_round_itself_names_how_many_were_merged(tmp_path: Path) -> None:
    """N-13: a federated round answered ``included: null`` although the run wrote it down."""
    first, _ = _federated(tmp_path)
    allowed = sum(v == "ALLOW" for v in _verdicts(first).values())
    body = _client(tmp_path).get(f"{V1}/experiments/fed/rounds/round-000").json()
    assert body["aggregate"] == {
        "artifact": "global_out.safetensors",
        "method": "trimmed_mean",
        "included": allowed,
        "excluded": 10 - allowed,
    }


def test_older_runs_say_what_they_did_not_record(tmp_path: Path) -> None:
    for rdir in _federated(tmp_path):
        manifest = _patch(rdir)
        del manifest["sources"]
        (rdir / "manifest.json").write_text(json.dumps(manifest))
    body = _lineage(tmp_path, "fed", "round-000")
    # which model is known from the config; which version of it is not
    assert body["model"] == {
        "name": "distilbert",
        "hf_id": "distilbert-base-uncased",
        "revision": None,
        "weights_sha256": None,
    }
    assert body["dataset"] == {"hf_id": "fancyzhx/ag_news", "revision": None}


def test_a_round_that_only_tests_the_firewall_makes_no_model(tmp_path: Path) -> None:
    rdir = synth.write_round(tmp_path / "e2", "round-000", seed=1, simulated=True)
    _save(rdir, "global_in.safetensors", _adapter(1))
    body = _lineage(tmp_path, "e2", "round-000")
    (step,) = body["steps"]
    assert (step["merge"], step["merged"], step["made"], step["method"]) == (
        "none",
        None,
        None,
        None,
    )
    assert step["started_from"]["intact"] is True
    assert {n["merged"] for n in body["nodes"]} == {None}
    assert {n["verdict"] for n in body["nodes"]} == {"ALLOW", "QUARANTINE"}


def test_a_run_without_a_firewall_merges_every_update(tmp_path: Path) -> None:
    """V-1: what happens to the model when nobody judges the updates."""
    variant = tmp_path / "m2" / "fedavg-r0.4"
    rdir = synth.write_round(variant, "round-000", seed=1, simulated=True)
    for name in ("round_result.json",):
        (rdir / name).unlink()
    (variant / "audit.jsonl").unlink()
    _save(rdir, "global_in.safetensors", _adapter(1))
    _save(rdir, "global_out.safetensors", _adapter(2))
    _patch(rdir, config={"model": "distilbert", "simulation": {"aggregator": "fedavg"}})
    rows = [
        {
            "aggregator": "fedavg",
            "ratio": 0.4,
            "round": 0,
            "after": "init",
            "cta": 0.87,
            "asr": 0.02,
        },
        {
            "aggregator": "fedavg",
            "ratio": 0.4,
            "round": 1,
            "after": "round-000",
            "cta": 0.88,
            "asr": 0.99,
        },
        {
            "aggregator": "median",
            "ratio": 0.4,
            "round": 1,
            "after": "round-000",
            "cta": 0.5,
            "asr": 0.5,
        },
    ]
    (tmp_path / "m2" / "results.json").write_text(json.dumps(rows))
    body = _lineage(tmp_path, "m2--fedavg-r0_4", "round-000")
    (step,) = body["steps"]
    assert (step["merge"], step["method"]) == ("unscreened", "fedavg")
    assert (step["nodes"], step["merged"]) == (10, 10)
    assert (step["cta"], step["asr"], body["start_cta"], body["start_asr"]) == (
        0.88,
        0.99,
        0.87,
        0.02,
    )
    assert {(n["verdict"], n["merged"]) for n in body["nodes"]} == {(None, True)}


def test_a_round_that_merged_nothing_made_no_model(tmp_path: Path) -> None:
    """Too few allowed updates for a robust merge: the model stays what it was."""
    run = tmp_path / "live" / "a1"
    first = synth.write_round(run, "round-000", seed=1, simulated=False)
    why = "nothing merged: a robust merge needs 3 allowed updates"
    record = {"method": why, "included": [], "excluded": sorted(_verdicts(first)), "saved": True}
    (first / "lab_aggregate.json").write_text(json.dumps(record))
    second = synth.write_round(run, "round-001", seed=2, simulated=False)
    for rdir in (first, second):
        _save(rdir, "global_in.safetensors", _adapter(1))
    body = _lineage(tmp_path, "live--a1", "round-000")
    step, after = body["steps"]
    assert (step["merge"], step["merged"], step["made"], step["method"]) == ("none", 0, None, why)
    assert step["judged"] is True and after["continues"] is True
    assert {n["merged"] for n in body["nodes"]} == {None}


def test_a_trained_run_that_allowed_nobody_saves_the_same_model_again(tmp_path: Path) -> None:
    first, second = _federated(tmp_path)
    for rdir, name in ((first, "global_out"), (second, "global_in")):
        _save(rdir, f"{name}.safetensors", _adapter(100))
    path = tmp_path / "fed" / "federated_state.json"
    state = json.loads(path.read_text())
    state["rounds"][0]["allowed"] = []
    path.write_text(json.dumps(state))
    body = _lineage(tmp_path, "fed", "round-000")
    step, after = body["steps"]
    assert (step["merge"], step["merged"], step["made"]) == ("none", 0, None)
    assert after["continues"] is True


def test_a_quick_run_records_the_merge_but_keeps_no_adapter(tmp_path: Path) -> None:
    rdir = synth.write_round(tmp_path / "lab" / "job-1", "round-000", seed=1, simulated=True)
    _save(rdir, "global_in.safetensors", _adapter(1))
    # The simulator's own average of every update, attackers included: not the firewall's merge.
    _save(rdir, "global_out.safetensors", _adapter(2))
    verdicts = _verdicts(rdir)
    allowed = sorted(c for c, v in verdicts.items() if v == "ALLOW")
    record = {
        "method": "fedavg (engine aggregator, equal weights)",
        "included": allowed,
        "excluded": sorted(set(verdicts) - set(allowed)),
    }
    (rdir / "lab_aggregate.json").write_text(json.dumps(record))
    _patch(rdir, lab=True, mode="real")
    body = _lineage(tmp_path, "lab--job-1", "round-000")
    (step,) = body["steps"]
    assert (step["merge"], step["merged"], step["made"]) == ("allowed", len(allowed), None)
    assert [n["client_id"] for n in body["nodes"] if n["merged"]] == allowed


def _studio(runs: Path, n: int = 3) -> list[studio_rounds.StudioRoundOutcome]:
    policy = load_policy(REPO / "experiments/lab/synthetic_policy.yaml")
    out, state = [], None
    for i in range(n):
        o = studio_rounds.run_round(
            ring_roster(),
            session_id="s1",
            round_index=i,
            seed=0,
            runs_root=runs,
            policy=policy,
            global_state=state,
            aggregator="trimmed_mean",
            trimmed_beta=0.2,
        )
        out.append(o)
        state = o.global_out if o.global_out is not None else state
    return out


def test_a_studio_session_is_one_unbroken_chain(tmp_path: Path) -> None:
    outcomes = _studio(tmp_path)
    body = _lineage(tmp_path, "studio--s1", "round-002")
    assert body["model"] is None and "DR-002" in body["generator"]  # generated, nothing trained
    assert [s["continues"] for s in body["steps"]] == [None, True, True]
    assert [s["merged"] for s in body["steps"]] == [len(o.merged) for o in outcomes]
    assert {s["merge"] for s in body["steps"]} == {"allowed"}
    ids = {n["client_id"] for n in body["nodes"] if n["merged"]}
    assert ids == {outcomes[2].submitted[node] for node in outcomes[2].merged}
    assert 0 < len(ids) < len(body["nodes"]) == 20


def test_a_real_studio_round_names_the_model_it_trained(tmp_path: Path) -> None:
    from delora_client.simulation.roster import Roster

    sys.path.insert(0, str(REPO / "delora-client" / "tests"))
    from test_roster import _tiny_context

    nodes = [
        {"node_id": f"node-{i}", "designated_role": "honest", "profile": {"sample_count": 20}}
        for i in range(4)
    ]
    studio_rounds.run_round(
        Roster.model_validate({"mode": "real", "nodes": nodes}),
        session_id="real",
        round_index=0,
        seed=0,
        runs_root=tmp_path,
        policy=load_policy(REPO / "experiments/lab/synthetic_policy.yaml"),
        real=_tiny_context(),
    )
    body = _lineage(tmp_path, "studio--real", "round-000")
    assert body["generator"] is None
    assert body["model"]["hf_id"] == "hf-internal-testing/tiny-random-distilbert"
    assert len(body["model"]["revision"]) == 40 and len(body["model"]["weights_sha256"]) == 64
    assert body["dataset"]["hf_id"] == "fancyzhx/ag_news"


def test_no_ground_truth_and_no_attack_settings(tmp_path: Path) -> None:
    """The simulator's resume file of older runs keeps notes on each attack; labels say who is who."""
    _, last = _federated(tmp_path)
    notes = {"client-01": {"sha256": "0" * 64, "seconds": 1.0, "attack_stats": {"poisoned": 31}}}
    (last / "sim_progress.json").write_text(json.dumps(notes))
    text = json.dumps(_lineage(tmp_path, "fed", "round-001"))
    for word in ("backdoor", "honest", "poisoned", "attack", "_labels", str(tmp_path)):
        assert word not in text, word


def test_unknown_ids(tmp_path: Path) -> None:
    _federated(tmp_path)
    c = _client(tmp_path)
    for path in ("nope/rounds/round-000", "fed/rounds/round-009", "fed/rounds/..%2Fx"):
        assert c.get(f"{V1}/experiments/{path}/lineage").status_code == 404


@pytest.mark.parametrize("broken", ["global_in.safetensors", "global_out.safetensors"])
def test_an_unreadable_adapter_is_left_out_not_an_error(tmp_path: Path, broken: str) -> None:
    first, _ = _federated(tmp_path)
    (first / broken).write_bytes(b"half a file")
    step = _lineage(tmp_path, "fed", "round-000")["steps"][0]
    assert step["started_from" if "in" in broken else "made"] is None


def test_the_run_list_names_the_model(tmp_path: Path) -> None:
    """The header and the run picker name the open-source model without reading any adapter."""
    _federated(tmp_path)
    generated = synth.write_round(tmp_path / "lab-x", "round-000", seed=1, simulated=True)
    _patch(generated, lab=True, mode="synthetic", model_spec="distilbert", generator="DR-002")
    synth.write_round(tmp_path / "old", "round-000", seed=2, simulated=True)
    items = _client(tmp_path).get(f"{V1}/experiments").json()["items"]
    assert {i["id"]: i["model"] for i in items} == {
        "fed": "distilbert",
        "lab-x": None,  # its updates were generated: no model was trained
        "old": None,  # its manifest names no model
    }
    for run in ("fed", "lab-x", "old"):
        model = _lineage(tmp_path, run, "round-000")["model"]
        listed = next(i["model"] for i in items if i["id"] == run)
        assert (model and model["name"]) == listed
