"""P1-12: the lab-PC scripts. The fast tests pack a real runner output with pack_bundle.sh and
import it; the slow test runs the whole --cpu-smoke flow on llama-tiny and AG News
(run_experiment.sh -> pack_bundle.sh -> delora-admin import-run)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import zipfile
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


#: stands in for Python in the queue's own folder: a run ends with the class references of two
#: global models, and a third one is not complete yet
STAND_IN = """#!/bin/sh
case "$*" in
*torch*) echo cpu ;;
*zipfile*|*json.load*) exec REAL_PYTHON "$@" ;;
*in-the-cache*) cat > /dev/null; [ "$HF_HUB_OFFLINE" = 1 ] && [ -n "$ALL_IS_HERE" ] ;;
*delora_lab.federated*)
  echo "offline=${HF_HUB_OFFLINE:-no}"
  echo '{}' > "${4%.config.yaml}/manifest.json"
  for g in one two; do mkdir -p "runs/_shared/reference/tiny-$g"; echo "$g" > "runs/_shared/reference/tiny-$g/info.json"; done
  mkdir -p runs/_shared/reference/tiny-unfinished ;;
*delora_lab.bundle*) exec REAL_PYTHON -c 'import sys, zipfile
with zipfile.ZipFile(sys.argv[1], "w") as z: z.writestr("one/manifest.json", "{}")' "$5" ;;
*) cat > /dev/null ;;
esac
""".replace("REAL_PYTHON", f"'{sys.executable}'")
#: says what it was told, and starts nothing
SYSTEMD_RUN = """#!/bin/sh
echo "$@" > "$(dirname "$0")/told"
"""


class _Queue:
    """A small project with a queue's own folder beside it."""

    def __init__(self, tmp: Path) -> None:
        self.repo, self.work, self.tools = tmp / "repo", tmp / "work", tmp / "bin"
        shutil.copytree(LAB, self.repo / "scripts" / "lab_pc")
        (self.repo / ".gitignore").write_text(".venv\nruns\n")
        (self.repo / "one.yaml").write_text("name: one\n")
        for args in (["init", "-q"], ["add", "."], ["commit", "-qm", "x"]):
            self._git(*args)
        self.pin = self._git("rev-parse", "HEAD")
        self._git("worktree", "add", "-q", "--detach", str(self.work))
        for stub, text in (
            (self.work / ".venv" / "bin" / "python", STAND_IN),
            (self.tools / "uv", "#!/bin/sh\n"),
            (self.tools / "systemd-run", SYSTEMD_RUN),
        ):
            stub.parent.mkdir(parents=True, exist_ok=True)
            stub.write_text(text)
            stub.chmod(0o755)
        self.zips = self.work / "runs" / "one.zip", self.repo / "runs" / "_incoming" / "one.zip"
        self.log = self.work / "runs" / "_logs" / "queue.log"

    def _git(self, *args: str) -> str:
        who = ["-c", "user.name=t", "-c", "user.email=t@example.org"]
        cmd = ["git", "-C", str(self.repo), *who, *args]
        return subprocess.run(cmd, check=True, capture_output=True, text=True).stdout.strip()

    def start(self, *flags: str, **told: str) -> subprocess.CompletedProcess[str]:
        env = {k: v for k, v in os.environ.items() if k != "HF_HUB_OFFLINE"}
        env |= {"PATH": f"{self.tools}:{env['PATH']}", "DELORA_QUEUE_INHIBITED": "1", **told}
        cmd = [str(self.repo / "scripts/lab_pc/run_queue.sh"), *flags, self.pin, "one.yaml"]
        return subprocess.run(cmd, check=False, env=env, capture_output=True, text=True, timeout=60)

    def trainings(self) -> int:
        return (self.work / "runs/one/logs/run.txt").read_text().count("offline=")

    def busy(self) -> subprocess.Popen[bytes]:
        """Another queue at work in the same folder: the caller ends it."""
        self.log.parent.mkdir(parents=True, exist_ok=True)
        lock = str(self.log.with_name("queue.flock"))
        other = subprocess.Popen(
            ["flock", "-F", lock, "sh", "-c", "echo held; exec sleep 60"], stdout=subprocess.PIPE
        )
        assert other.stdout is not None and other.stdout.readline() == b"held\n"
        return other


def _queue(tmp_path: Path, **told: str) -> tuple[Path, Path]:
    """Run the queue once, with the stand-in; the project and the queue's own folder."""
    q = _Queue(tmp_path)
    kept = q.repo / "runs" / "_shared" / "reference"
    (kept / "tiny-two").mkdir(parents=True)
    (kept / "tiny-two" / "info.json").write_text("mine\n")
    r = q.start(**told)
    assert r.returncode == 0, r.stdout + r.stderr
    assert all(zipfile.is_zipfile(z) for z in q.zips)
    return q.repo, q.work


def test_the_queue_brings_the_class_references_back(tmp_path: Path) -> None:
    """The fit of Stage 2 needs them (hand-over P3-05), and a bundle does not hold them."""
    repo, _ = _queue(tmp_path)
    kept = repo / "runs" / "_shared" / "reference"
    assert sorted(p.name for p in kept.iterdir()) == ["tiny-one", "tiny-two"]
    assert (kept / "tiny-one" / "info.json").read_text() == "one\n"
    assert (kept / "tiny-two" / "info.json").read_text() == "mine\n", "what is there stays"


@pytest.mark.parametrize(("here", "offline"), [("yes", "1"), ("", "no")])
def test_a_run_goes_online_only_for_what_is_missing(
    tmp_path: Path, here: str, offline: str
) -> None:
    """The library waits for Hugging Face without a time limit. One lost answer in the night would
    stop a queue of hours, and nothing would say so."""
    _, work = _queue(tmp_path, ALL_IS_HERE=here)
    log = (work / "runs" / "one" / "logs" / "run.txt").read_text()
    assert f"offline={offline}\n" in log


def test_a_power_cut_does_not_close_the_queue(tmp_path: Path) -> None:
    """It left the mark of "a queue is at work" behind, and every later start ended at once."""
    q = _Queue(tmp_path)
    q.log.with_name("queue.lock").mkdir(parents=True)
    q.log.with_name("queue.flock").touch()
    r = q.start()
    assert r.returncode == 0, r.stdout + r.stderr
    assert zipfile.is_zipfile(q.zips[1])


def test_a_zip_that_was_cut_off_is_made_again(tmp_path: Path) -> None:
    q = _Queue(tmp_path)
    assert q.start().returncode == 0
    for z in q.zips:
        z.write_bytes(z.read_bytes()[:40])
    r = q.start()
    assert r.returncode == 0, r.stdout + r.stderr
    assert all(zipfile.is_zipfile(z) for z in q.zips)
    # one good copy is enough
    q.zips[1].write_bytes(b"half")
    assert q.start().returncode == 0
    assert all(zipfile.is_zipfile(z) for z in q.zips)
    assert q.trainings() == 1


def test_a_run_that_only_lacks_its_zip_is_not_started_again(tmp_path: Path) -> None:
    """That would put the seconds of the second start in the place of the measured time."""
    q = _Queue(tmp_path)
    assert q.start().returncode == 0
    for z in q.zips:
        z.unlink()
    assert q.start().returncode == 0
    assert all(zipfile.is_zipfile(z) for z in q.zips)
    assert q.trainings() == 1
    # half a manifest is none: the run goes on from its last finished round
    (q.work / "runs/one/manifest.json").write_text('{"kind": ')
    for z in q.zips:
        z.unlink()
    assert q.start().returncode == 0
    assert q.trainings() == 2


def test_what_keeps_a_queue_from_starting_is_said_at_once(tmp_path: Path) -> None:
    """Not only in the log of a service that nobody looks at before the morning."""
    q = _Queue(tmp_path)
    other = q.busy()
    try:
        for flags in ((), ("--detach",)):
            r = q.start(*flags)
            assert r.returncode != 0 and "another queue is at work" in r.stderr, r.stdout
        assert not (q.tools / "told").exists()
    finally:
        other.kill()
        other.wait()
    r = q.start("--detach")
    assert r.returncode == 0, r.stdout + r.stderr
    assert q.pin in (q.tools / "told").read_text()
    assert f"tail -f '{q.log}'" in r.stdout, "the journal loses lines of short programs"
    assert not q.zips[1].exists()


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
