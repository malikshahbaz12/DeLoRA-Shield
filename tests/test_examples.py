"""The examples run as their pages say (P7-03)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def test_the_screen_example_runs_and_keeps_a_run_for_the_console(tmp_path: Path) -> None:
    done = subprocess.run(
        [sys.executable, "examples/screen_updates/run.py", "--keep", str(tmp_path / "run")],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
    )
    lines = done.stdout.splitlines()
    assert sum(x.startswith("round-0") for x in lines) == 5 and "with the firewall" in lines[-1]
    assert len(list((tmp_path / "run").glob("round-*/round_result.json"))) == 5


def test_its_page_shows_what_it_prints() -> None:
    """The numbers of the page are the ones of a run, and the run is the same on every computer up to the
    second decimal."""
    page = (REPO / "examples/screen_updates/README.md").read_text(encoding="utf-8")
    done = subprocess.run(
        [sys.executable, "examples/screen_updates/run.py"],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
    )
    shown = page.split("```text\n")[1].split("```")[0]
    words = [x.replace("-0.00", "+0.00") for x in shown.split()]
    assert words == [x.replace("-0.00", "+0.00") for x in done.stdout.split()]
