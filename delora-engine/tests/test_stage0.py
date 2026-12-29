"""I-10: every malformed submission is REJECTed with the right reason code."""

from __future__ import annotations

import json
import pickle
import struct
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from helpers import DIM, policy, redeclare, vec_to_tensors, write_round
from safetensors.numpy import save_file

from delora_common.artifacts import build_metadata, read_header, save_artifact
from delora_common.schemas import Verdict
from delora_engine.firewall.pipeline import run
from delora_engine.firewall.stage0_validate import validate_update


@pytest.fixture
def rdir(tmp_path: Path) -> Path:
    rng = np.random.default_rng(0)
    return write_round(tmp_path, rng.normal(size=(5, DIM)))


def _codes(rdir: Path, cid: str, pol=None) -> list[str]:  # type: ignore[no-untyped-def]
    m = json.loads((rdir / "manifest.json").read_text())
    path = next((rdir / "updates").glob(f"{cid}.*"))
    res = validate_update(
        path, round_id=rdir.name, policy=pol or policy(), declared_sha256=m["declared_sha256"]
    )
    return [r.split()[0] for r in res.reasons]


def test_clean_round_passes(rdir: Path) -> None:
    for i in range(5):
        assert _codes(rdir, f"client-{i:02d}") == []


def test_pickle_bin_rejected(rdir: Path) -> None:
    p = rdir / "updates" / "client-07.bin"
    p.write_bytes(pickle.dumps({"weights": [1, 2, 3]}))
    redeclare(rdir)
    assert _codes(rdir, "client-07") == ["S0-01:EXT_NOT_ALLOWED"]


def test_pickle_renamed_to_safetensors_fails_parse(rdir: Path) -> None:
    p = rdir / "updates" / "client-08.safetensors"
    p.write_bytes(pickle.dumps(object))
    redeclare(rdir)
    assert _codes(rdir, "client-08") == ["S0-03:PARSE_ERROR"]


def test_wrong_layer_names(rdir: Path) -> None:
    t = vec_to_tensors(np.ones(DIM))
    t = {k.replace("q_lin", "out_lin"): v for k, v in t.items()}
    meta = build_metadata(
        t,
        client_id="client-01",
        round_id="round-000",
        model_spec="distilbert-tiny",
        lora_r=8,
        lora_alpha=16,
    )
    save_artifact(rdir / "updates" / "client-01.safetensors", t, meta)
    redeclare(rdir)
    assert "S0-07:TENSOR_NAMES" in _codes(rdir, "client-01")


def test_wrong_shape(rdir: Path) -> None:
    t = vec_to_tensors(np.ones(DIM))
    k = next(iter(t))
    t[k] = np.ones((4, t[k].shape[1]), dtype=np.float32)
    meta = build_metadata(
        t,
        client_id="client-01",
        round_id="round-000",
        model_spec="distilbert-tiny",
        lora_r=8,
        lora_alpha=16,
    )
    save_artifact(rdir / "updates" / "client-01.safetensors", t, meta)
    redeclare(rdir)
    assert "S0-08:TENSOR_SHAPE" in _codes(rdir, "client-01")


def test_nan_rejected(rdir: Path) -> None:
    x = np.ones(DIM)
    x[3] = np.nan
    t = vec_to_tensors(x)
    meta = build_metadata(
        t,
        client_id="client-02",
        round_id="round-000",
        model_spec="distilbert-tiny",
        lora_r=8,
        lora_alpha=16,
    )
    save_artifact(rdir / "updates" / "client-02.safetensors", t, meta)
    redeclare(rdir)
    assert _codes(rdir, "client-02") == ["S0-11:NON_FINITE"]


def test_oversize_rejected(rdir: Path) -> None:
    pol = policy().model_copy(
        update={"stage0": policy().stage0.model_copy(update={"max_file_bytes": 100})}
    )
    assert _codes(rdir, "client-00", pol) == ["S0-02:FILE_TOO_LARGE"]


def test_hash_mismatch_rejected(rdir: Path) -> None:
    m = json.loads((rdir / "manifest.json").read_text())
    m["declared_sha256"]["client-03"] = "0" * 64
    (rdir / "manifest.json").write_text(json.dumps(m))
    assert _codes(rdir, "client-03") == ["S0-10:HASH_MISMATCH"]


def test_missing_metadata_and_id_mismatch(rdir: Path) -> None:
    save_file(
        {k: v for k, v in vec_to_tensors(np.ones(DIM)).items()},
        str(rdir / "updates" / "client-04.safetensors"),
    )
    t = vec_to_tensors(np.ones(DIM))
    meta = build_metadata(
        t,
        client_id="client-99",
        round_id="round-000",
        model_spec="distilbert-tiny",
        lora_r=8,
        lora_alpha=16,
    )
    save_artifact(rdir / "updates" / "client-03.safetensors", t, meta)
    redeclare(rdir)
    assert _codes(rdir, "client-04") == ["S0-04:METADATA_INVALID"]
    assert _codes(rdir, "client-03") == ["S0-05:ID_MISMATCH"]


def test_wrong_dtype(rdir: Path) -> None:
    t = {k: v.astype(np.float64) for k, v in vec_to_tensors(np.ones(DIM)).items()}
    meta = build_metadata(
        t,
        client_id="client-01",
        round_id="round-000",
        model_spec="distilbert-tiny",
        lora_r=8,
        lora_alpha=16,
    )
    save_artifact(rdir / "updates" / "client-01.safetensors", t, meta)  # type: ignore[arg-type]
    redeclare(rdir)
    assert _codes(rdir, "client-01") == ["S0-09:DTYPE_NOT_ALLOWED"]


def test_pipeline_rejects_and_logs(rdir: Path) -> None:
    (rdir / "updates" / "client-07.bin").write_bytes(pickle.dumps([1]))
    redeclare(rdir)
    res = run(rdir, policy())
    by = {r.client_id: r for r in res.records}
    assert by["client-07"].verdict == Verdict.REJECT
    assert by["client-07"].reasons[0].startswith("S0-01")
    assert all(by[f"client-0{i}"].verdict == Verdict.ALLOW for i in range(5))
    lines = (rdir.parent / "audit.jsonl").read_text().splitlines()
    assert len(lines) == 6
    rec = json.loads(lines[0])
    assert {"policy_version", "policy_hash", "evidence_hash", "timestamp", "verdict"} <= set(rec)


@pytest.mark.parametrize(
    "header",
    [
        b"[" * 50_000,
        b'{"a": ' + b"1" * 5000 + b"}",
        {"__metadata__": 5},
        {"another": 5},
        {"first": {"dtype": "F32", "shape": None}},
        {"first": {"dtype": "F" * 10_000, "shape": [1]}},
    ],
    ids=["nested", "long number", "metadata", "entry", "shape", "type"],
)
def test_a_hostile_header_is_rejected_and_does_not_stop_the_round(
    rdir: Path, header: bytes | dict[str, Any]
) -> None:
    """One node could stop the judging of everybody's updates with a file that no program writes."""
    p = rdir / "updates" / "client-02.safetensors"
    raw = p.read_bytes()
    (n,) = struct.unpack("<Q", raw[:8])
    if isinstance(header, dict):
        full = read_header(p)
        first = next(k for k in full if k != "__metadata__")
        header = json.dumps(
            {**full, **{first if k == "first" else k: v for k, v in header.items()}}
        ).encode()
    p.write_bytes(struct.pack("<Q", len(header)) + header + raw[8 + n :])
    redeclare(rdir)
    by = {r.client_id: r for r in run(rdir, policy()).records}
    assert by["client-02"].verdict == Verdict.REJECT
    assert by["client-02"].reasons[0].startswith("S0-03:PARSE_ERROR ")
    assert len(by["client-02"].reasons[0]) < 500
    assert {c for c, r in by.items() if r.verdict == Verdict.ALLOW} == {
        f"client-0{i}" for i in (0, 1, 3, 4)
    }
