"""The local chain (deploy/docker/chain.sh) keeps itself in a file: written when something happened, not
all the time (F65), never half, and with everything in it after the chain was killed.

Skipped where Foundry is missing. CI sets DELORA_TEST_NEEDS_ANVIL=1: then that is a failure.
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import socket
import subprocess
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
PATH = os.pathsep.join([str(Path.home() / ".foundry/bin"), os.environ.get("PATH", "")])
SOMEBODY = "0x70997970C51812dc3A010C7d01b50e0d17dc79C8"  # an account of every Anvil chain


class LocalChain:
    def __init__(self, folder: Path) -> None:
        self.contracts = folder / "contracts"
        shutil.copytree(
            REPO / "delora-contracts",
            self.contracts,
            ignore=shutil.ignore_patterns("deployments", "broadcast", "test"),
        )
        (self.contracts / "deployments").mkdir()
        self.file = folder / "chain" / "anvil.json"
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.env = os.environ | {
            "PATH": PATH,
            "DELORA_CHAIN_DIR": str(self.file.parent),
            "DELORA_CHAIN_HOST": "127.0.0.1",
            "DELORA_CHAIN_PORT": str(self.port),
        }
        self.running: subprocess.Popen[bytes] | None = None

    def start(self) -> None:
        self.running = subprocess.Popen(
            ["sh", str(REPO / "deploy/docker/chain.sh")],
            cwd=self.contracts,
            env=self.env,
            stdout=subprocess.DEVNULL,
            start_new_session=True,
        )
        ready = ["sh", str(REPO / "deploy/docker/chain.sh"), "--check"]
        until(
            lambda: subprocess.run(ready, check=False, env=self.env).returncode == 0,
            "the contracts",
            90,
        )

    def end(self, how: signal.Signals) -> None:
        assert self.running is not None
        if how is signal.SIGKILL:  # as a power cut: every program of it at once
            os.killpg(self.running.pid, how)
        else:
            self.running.send_signal(how)
        self.running.wait(30)
        self.running = None

    def cast(self, *words: str) -> str:
        url = f"http://127.0.0.1:{self.port}"
        done = subprocess.run(
            ["cast", *words, "--rpc-url", url],
            env=self.env,
            capture_output=True,
            text=True,
            check=True,
        )
        return done.stdout.strip()

    def pay(self) -> None:
        self.cast("rpc", "eth_sendTransaction", json.dumps({"from": SOMEBODY, "to": SOMEBODY}))

    def written(self) -> tuple[int, int]:
        found = self.file.stat()
        return found.st_ino, found.st_mtime_ns

    def block_in_the_file(self) -> int:
        return int(json.loads(self.file.read_text("utf-8"))["block"]["number"], 16)


def until(true: Callable[[], bool], what: str, seconds: float) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if true():
            return
        time.sleep(0.2)
    raise AssertionError(f"{what}: not within {seconds:.0f} s")


@pytest.fixture
def chain(tmp_path: Path) -> Iterator[LocalChain]:
    if any(shutil.which(name, path=PATH) is None for name in ("anvil", "cast", "forge")):
        if os.environ.get("DELORA_TEST_NEEDS_ANVIL"):
            pytest.fail("Foundry is missing, and DELORA_TEST_NEEDS_ANVIL is set")
        pytest.skip("Foundry is not installed")
    it = LocalChain(tmp_path)
    yield it
    if it.running is not None:
        os.killpg(it.running.pid, signal.SIGKILL)
        it.running.wait(30)


def test_the_chain_is_written_when_something_happened_and_is_whole_after_a_kill(
    chain: LocalChain,
) -> None:
    chain.start()
    now = int(chain.cast("block-number"))
    until(lambda: chain.file.exists() and chain.block_in_the_file() == now, "the first file", 15)

    quiet = chain.written()
    time.sleep(12)  # more than two rounds of the 5 seconds
    assert chain.written() == quiet, "nothing happened, and yet the whole file was written again"

    chain.pay()
    until(lambda: chain.written() != quiet, "a new file after a transaction", 15)
    assert chain.written()[0] != quiet[0], (
        "written over the old file: a power cut leaves half of it"
    )
    until(lambda: chain.block_in_the_file() == now + 1, "the block in the file", 5)

    chain.end(signal.SIGKILL)
    chain.start()
    assert int(chain.cast("block-number")) == now + 1

    chain.pay()  # a clean stop does not wait for the 5 seconds
    chain.end(signal.SIGTERM)
    assert chain.block_in_the_file() == now + 2
    assert not list(chain.file.parent.glob("*.new*"))
