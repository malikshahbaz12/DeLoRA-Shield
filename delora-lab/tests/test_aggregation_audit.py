"""P2-09: the factor-averaging audit tool reads honest clients of labelled rounds."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from delora_common.artifacts import build_metadata, save_artifact
from delora_lab.aggregation_audit import main

L = "m.layer"


def _save(path: Path, A: list[list[float]], B: list[list[float]], cid: str, kind: Any) -> None:
    t = {
        f"{L}.lora_A.weight": np.asarray(A, dtype=np.float32),
        f"{L}.lora_B.weight": np.asarray(B, dtype=np.float32),
    }
    meta = build_metadata(
        t,
        client_id=cid,
        round_id="round-000",
        model_spec="distilbert",
        lora_r=1,
        lora_alpha=1.0,
        kind=kind,
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    save_artifact(path, t, meta)


def test_audit_uses_honest_clients_only(tmp_path: Path) -> None:
    rd = tmp_path / "exp" / "v" / "round-000"
    _save(rd / "global_in.safetensors", [[1.0]], [[0.0]], "coordinator", "global_adapter")
    # the hand example of test_product_p2_09 (error 1) plus an attacker that must be ignored
    _save(rd / "updates" / "c1.safetensors", [[1.0]], [[1.0]], "c1", "update_delta")
    _save(rd / "updates" / "c2.safetensors", [[-1.0]], [[3.0]], "c2", "update_delta")
    _save(rd / "updates" / "c3.safetensors", [[50.0]], [[50.0]], "c3", "update_delta")
    (rd.parent / "_labels").mkdir()
    labels = {"c1": "honest", "c2": "honest", "c3": "noise"}
    (rd.parent / "_labels" / "round-000.json").write_text(json.dumps({"labels": labels}))
    out = tmp_path / "audit" / "fa.json"
    main(["--runs-dir", str(tmp_path), "--experiments", "exp", "--out", str(out)])
    res = json.loads(out.read_text())["experiments"]["exp"]
    assert res["rounds"][0]["n_honest"] == 2
    assert res["rounds"][0]["rel_to_mean_product"] == pytest.approx(1.0)
    assert (out.parent / "manifest.json").exists()
