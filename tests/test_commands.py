"""Every command line answers ``--help``, every make target expands, every script parses (Phase 0).

The research targets take minutes to hours, so they are not run here: their evidence is the run
folder and manifest behind each number of docs/results/RESULTS.md.
"""

from __future__ import annotations

import json
import re
import runpy
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SURFACE = json.loads((REPO / "tests" / "baseline" / "surface.json").read_text())
MODULES = [c for c in SURFACE["cli"] if c.startswith("delora_") and " " not in c]
#: written by `make p3-05-stage2-fit` once the Stage 2 development runs exist (ADR-019)
NOT_YET = {"policies/stage2.yaml"}


@pytest.mark.parametrize("module", MODULES)
def test_help(module: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:  # type: ignore[type-arg]
    monkeypatch.setattr(sys, "argv", [module, "--help"])
    monkeypatch.delitem(sys.modules, module, raising=False)
    with pytest.raises(SystemExit) as stop:
        runpy.run_module(module, run_name="__main__")
    assert stop.value.code in (0, None)
    assert "usage:" in capsys.readouterr().out


@pytest.mark.skipif(shutil.which("make") is None, reason="make is not installed")
def test_make_targets_expand() -> None:
    for target in SURFACE["make_targets"]:
        r = subprocess.run(
            ["make", "-n", target], check=False, cwd=REPO, capture_output=True, text=True
        )
        assert r.returncode == 0, f"{target}: {r.stderr}"


def test_make_targets_name_real_files_and_modules() -> None:
    text = (REPO / "Makefile").read_text()
    for name in set(re.findall(r"(?:experiments|policies|scripts)/[\w./-]+\.(?:yaml|sh|py)", text)):
        assert (REPO / name).exists() or name in NOT_YET, name
    for module in set(re.findall(r"-m (delora_\w+(?:\.\w+)*)", text)):
        assert module in MODULES or module in ("delora_api", "delora_bridge"), module


@pytest.mark.parametrize("script", sorted(p.name for p in REPO.glob("scripts/**/*.sh")))
def test_shell_scripts_parse(script: str) -> None:
    (path,) = REPO.glob(f"scripts/**/{script}")
    subprocess.run(["bash", "-n", str(path)], check=True)
