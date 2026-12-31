"""Every command says what it does when it is asked, and does nothing else then (Q-10). Every make
target expands, every script parses (Phase 0).

The research targets take minutes to hours, so they are not run here: their evidence is the run
folder and manifest behind each number of docs/results/RESULTS.md.
"""

from __future__ import annotations

import json
import os
import re
import runpy
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

REPO = Path(__file__).resolve().parents[1]
SURFACE = json.loads((REPO / "tests" / "baseline" / "surface.json").read_text())
MODULES = [c for c in SURFACE["cli"] if c.startswith("delora_") and " " not in c]
#: written by `make p3-05-stage2-fit` once the Stage 2 development runs exist (ADR-019)
NOT_YET = {"policies/stage2.yaml"}


def _commands() -> list[str]:
    """Every Python file of the repository that can be started, but for the tests and old code."""
    listed = subprocess.run(
        ["git", "ls-files", "*.py"], cwd=REPO, check=True, capture_output=True, text=True
    ).stdout.split("\n")
    return [
        f
        for f in listed
        if f
        and "tests" not in Path(f).parts
        and not f.startswith("legacy/")
        and '__name__ == "__main__"' in (REPO / f).read_text(encoding="utf-8")
    ]


COMMANDS = _commands()
#: started by the image of the API, never by a person: it runs the words it is given
NOT_A_COMMAND = {"deploy/docker/api-entrypoint.sh", "scripts/lab_pc/common.sh"}
SCRIPTS = sorted(
    {
        p.relative_to(REPO).as_posix()
        for d in ("scripts", "deploy")
        for p in (REPO / d).rglob("*.sh")
    }
    - NOT_A_COMMAND
)


#: the name that a script has where it is installed
CALLED = {"deploy/docker/chain.sh": "delora-chain"}


class ActedError(Exception):
    """The command wanted to do something, although it was only asked what it does."""


class Watch:
    """Stops a command that writes a file here or opens a port (an audit hook stays for good)."""

    here: Path | None = None

    def __call__(self, event: str, args: tuple[Any, ...]) -> None:
        if self.here is None:
            return
        if event == "socket.bind":
            raise ActedError(f"opens a port: {args[1]}")
        if event == "open" and isinstance(args[0], str | os.PathLike):
            _, mode, flags = args
            writes = any(c in mode for c in "wax+") if mode else flags & (os.O_WRONLY | os.O_RDWR)
            path = (self.here / os.fspath(args[0])).resolve()
            ours = path.is_relative_to(REPO) or path.is_relative_to(self.here)
            if writes and ours and "__pycache__" not in path.parts:
                raise ActedError(f"writes {path}")


WATCH = Watch()
sys.addaudithook(WATCH)


@pytest.fixture
def start(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[..., Any]]:
    """Runs a command in an empty folder and returns its exit code."""

    def run(file: str, *args: str) -> Any:
        monkeypatch.setattr(sys, "argv", [file, *args])
        parts = Path(file).with_suffix("").parts
        with pytest.raises(SystemExit) as stop:
            if "src" in parts:
                module = ".".join(parts[parts.index("src") + 1 :]).removesuffix(".__main__")
                for name in (module, f"{module}.__main__"):
                    if name in sys.modules and "." in name:
                        monkeypatch.delitem(sys.modules, name)
                runpy.run_module(module, run_name="__main__")
            else:
                # as Python does for a file: what lies beside it can be imported
                monkeypatch.syspath_prepend(str((REPO / file).parent))
                runpy.run_path(str(REPO / file), run_name="__main__")
        return stop.value.code

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(WATCH, "here", tmp_path)
    yield run
    monkeypatch.setattr(WATCH, "here", None)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("command", COMMANDS)
def test_every_command_has_help(
    command: str, start: Callable[..., Any], capsys: pytest.CaptureFixture[str]
) -> None:
    assert start(command, "--help") in (0, None)
    said = capsys.readouterr().out
    assert "usage:" in said
    assert len(said.splitlines()) > 3, f"it does not say what it does: {said}"


@pytest.mark.parametrize("command", COMMANDS)
def test_a_typing_mistake_starts_nothing(
    command: str, start: Callable[..., Any], capsys: pytest.CaptureFixture[str]
) -> None:
    assert start(command, "--no-such-option") == 2
    assert "usage:" in capsys.readouterr().err


@pytest.mark.parametrize("words", [["serv"], ["db"], ["db", "upgrad"], ["db", "downgrade"]])
def test_a_typing_mistake_does_not_start_a_server(
    words: list[str], start: Callable[..., Any], capsys: pytest.CaptureFixture[str]
) -> None:
    assert start("delora-api/src/delora_api/__main__.py", *words) == 2
    assert "usage: python -m delora_api" in capsys.readouterr().err


@pytest.mark.parametrize("script", SCRIPTS)
@pytest.mark.parametrize("word, code", [("--help", 0), ("-h", 0), ("--no-such-option", 2)])
def test_a_shell_script_says_what_it_does(
    script: str, word: str, code: int, tmp_path: Path
) -> None:
    """In a copy that holds nothing but the scripts, with commands that only say they were called."""
    for folder in ("scripts", "deploy"):
        shutil.copytree(REPO / folder, tmp_path / folder, ignore=shutil.ignore_patterns(".env"))
    tools = tmp_path / "bin"
    tools.mkdir()
    for name in (
        "docker",
        "uv",
        "git",
        "curl",
        "anvil",
        "forge",
        "cast",
        "nvidia-smi",
        "systemd-run",
    ):
        tool = tools / name
        tool.write_text(f"#!/bin/sh\necho {name} was called >&2\nexit 99\n")
        tool.chmod(0o755)
    before = sorted(p for p in tmp_path.rglob("*"))
    r = subprocess.run(
        [str(tmp_path / script), word],
        cwd=tmp_path,
        env={"PATH": f"{tools}:/usr/bin:/bin", "HOME": str(tmp_path)},
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    assert "was called" not in r.stderr, r.stderr
    assert sorted(p for p in tmp_path.rglob("*")) == before
    assert r.returncode == code, r.stderr
    if code == 0:
        name = CALLED.get(script, Path(script).name)
        assert name in r.stdout and "#" not in r.stdout.split()[0]
    else:
        assert word in r.stderr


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
