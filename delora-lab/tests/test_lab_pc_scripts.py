"""P1-12: the lab-PC scripts. The fast tests pack a real runner output with pack_bundle.sh and
import it; the slow test runs the whole --cpu-smoke flow on llama-tiny and AG News
(run_experiment.sh -> pack_bundle.sh -> delora-admin import-run)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from delora_api.ops.import_run import import_bundle
from delora_api.settings import Settings

REPO = Path(__file__).resolve().parents[2]
LAB = REPO / "scripts" / "lab_pc"
SCRIPTS = sorted(LAB.glob("*.sh"))


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "HF_HUB_OFFLINE": "1", "HF_DATASETS_OFFLINE": "1"}
    return subprocess.run(
        args, check=False, cwd=REPO, env=env, capture_output=True, text=True, timeout=900
    )


def _import(bundle: Path, runs: Path) -> str:
    res = import_bundle(bundle, Settings(RUNS_DIR=runs, POLICIES_DIR=REPO / "policies"))
    assert not res.unchanged
    return res.run


@pytest.mark.parametrize("script", SCRIPTS, ids=lambda p: p.name)
def test_scripts_are_posix_sh(script: Path) -> None:
    assert script.read_text().startswith("#!/bin/sh\n")
    assert _run("sh", "-n", str(script)).returncode == 0


def test_usage_errors_are_clear(tmp_path: Path) -> None:
    r = _run(str(LAB / "run_experiment.sh"))
    assert r.returncode != 0 and "usage: run_experiment.sh" in r.stderr
    r = _run(str(LAB / "pack_bundle.sh"), str(tmp_path))
    assert r.returncode != 0 and "no manifest.json" in r.stderr
    r = _run(str(LAB / "setup.sh"))
    assert r.returncode != 0 and "usage: setup.sh" in r.stderr


def _make(folder: Path, torch: str, target: str) -> subprocess.CompletedProcess[str]:
    """Run a make target in an environment with this build of torch; "uv" says what it is told."""
    (folder / f".venv/lib/python3.11/site-packages/torch-{torch}.dist-info").mkdir(parents=True)
    shutil.copy(REPO / "Makefile", folder)
    uv = folder / "uv"
    uv.write_text('#!/bin/sh\necho "uv $1 UV_NO_SYNC=${UV_NO_SYNC:-}"\n')
    uv.chmod(0o755)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("UV_", "MAKE"))}
    cmd = ["make", "--silent", f"UV={uv}", target]
    return subprocess.run(cmd, check=False, cwd=folder, env=env, capture_output=True, text=True)


def test_make_does_not_take_the_gpu_away(tmp_path: Path) -> None:
    """setup.sh installs the CUDA build of torch, the lock knows the CPU build only: a sync before
    `make dev` would put that back, also under a training that is running."""
    assert _make(tmp_path / "gpu", "2.15.0+cu126", "api").stdout == "uv run UV_NO_SYNC=1\n"
    assert _make(tmp_path / "cpu", "2.15.0+cpu", "api").stdout == "uv run UV_NO_SYNC=\n"


def test_make_setup_leaves_a_gpu_environment_alone(tmp_path: Path) -> None:
    r = _make(tmp_path / "gpu", "2.15.0+cu126", "setup")
    assert r.returncode != 0 and r.stdout == ""
    assert "scripts/lab_pc/setup.sh" in r.stderr
    assert _make(tmp_path / "cpu", "2.15.0+cpu", "setup").stdout.startswith("uv sync")


def test_pack_bundle_output_imports_cleanly(tmp_path: Path) -> None:
    """A run written by the P1-07 runner, packed by the shell script, imported by P1-09."""
    from test_federated import _cfg, _policy, _setup  # same package: tests/

    from delora_lab.federated import run_federated, write_outputs

    cfg = _cfg(tmp_path / "made", rounds=1)
    s = _setup(cfg)
    rows = run_federated(cfg, _policy(), setup_factory=lambda: s, cuda_available=False)
    write_outputs(cfg, _policy(), rows, config_file="test", wall=1.0)
    run_dir = tmp_path / "made" / "fed"
    (run_dir / "logs").mkdir()
    (run_dir / "logs" / "run.txt").write_text("log\n")
    r = _run(str(LAB / "pack_bundle.sh"), str(run_dir), "--cpu-smoke")
    assert r.returncode == 0, r.stdout + r.stderr
    printed = json.loads(next(ln for ln in r.stdout.splitlines() if ln.startswith("{")))
    assert Path(printed["bundle"]) == run_dir.with_suffix(".zip") and len(printed["sha256"]) == 64
    assert _import(Path(printed["bundle"]), tmp_path / "runs") == "fed"
    assert (tmp_path / "runs" / "fed" / "round-000" / "round_result.json").exists()


@pytest.mark.slow
def test_cpu_smoke_flow_end_to_end(tmp_path: Path) -> None:
    out = tmp_path / "runs" / "p1_smoke"
    cfg = "experiments/configs/smoke_llama_tiny.yaml"
    r = _run(str(LAB / "run_experiment.sh"), cfg, str(out), "--cpu-smoke")
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    assert (out / "manifest.json").exists() and (out / "logs" / "run.txt").exists()
    state = json.loads((out / "federated_state.json").read_text())
    assert [x["round"] for x in state["rounds"]] == [0, 1]
    again = _run(str(LAB / "run_experiment.sh"), cfg, str(out), "--cpu-smoke")  # resume: no-op
    assert again.returncode == 0
    assert json.loads((out / "federated_state.json").read_text()) == state
    r = _run(str(LAB / "pack_bundle.sh"), str(out), "--cpu-smoke")
    assert r.returncode == 0, r.stdout + r.stderr
    assert _import(out.with_suffix(".zip"), tmp_path / "imported") == "p1_smoke"
    r = _run(
        str(LAB / "run_experiment.sh"),
        "experiments/configs/m1_baseline.yaml",
        str(tmp_path / "x"),
        "--cpu-smoke",
    )
    assert r.returncode != 0 and "only test models" in (r.stdout + r.stderr)


@pytest.mark.slow
def test_measure_step_cpu_smoke(tmp_path: Path) -> None:
    r = _run(
        ".venv/bin/python", str(LAB / "measure_step.py"), "--cpu-smoke", "--out", str(tmp_path)
    )
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    m = json.loads((tmp_path / "measure.json").read_text())
    assert m["stage0"]["passed"] and m["steps_measured"] == 3 and m["adapter_bytes"] > 0
    assert m["seconds_per_step"]["mean"] > 0 and (tmp_path / "manifest.json").exists()
