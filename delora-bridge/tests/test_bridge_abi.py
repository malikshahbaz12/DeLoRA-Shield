"""P5-01: the contracts' interfaces that the bridge ships are those of the contracts, and a refusal
is read back with its name."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from eth_abi.abi import encode
from eth_utils.crypto import keccak

from delora_bridge import abi
from delora_bridge.chain_client import WATCHED
from delora_bridge.sender import TOO_EARLY, TOO_LATE

REPO = Path(__file__).resolve().parents[2]


def _selector(signature: str) -> bytes:
    return bytes(keccak(text=signature)[:4])


@pytest.mark.skipif(
    not (REPO / "delora-contracts/out/StakingVault.sol").is_dir(),
    reason="the contracts are not compiled here (make contracts-test); CI's contracts job checks it",
)
def test_the_interfaces_are_those_of_the_compiled_contracts() -> None:
    done = subprocess.run(
        [sys.executable, "scripts/export_abi.py", "--check"],
        cwd=REPO,
        check=False,
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stderr


def test_every_error_the_bridge_tells_apart_is_one_of_the_contracts() -> None:
    """A renamed error would turn "come back later" into a failure."""
    known = {i["name"] for c in abi.CONTRACTS for i in abi.interface(c) if i["type"] == "error"}
    assert known >= TOO_EARLY | TOO_LATE and not TOO_EARLY & TOO_LATE


def test_a_refusal_has_its_name_and_its_numbers() -> None:
    data = _selector("InsufficientStakeBalance(uint256,uint256)") + encode(
        ["uint256", "uint256"], [0, 100]
    )
    error = abi.decode_error("0x" + data.hex())
    assert error is not None and str(error) == "InsufficientStakeBalance(0, 100)"
    plain = abi.decode_error("0x" + _selector("WindowExpired()").hex())
    assert plain is not None and str(plain) == "WindowExpired"
    twice = _selector("AlreadySealed(uint256)") + encode(["uint256"], [7])
    assert str(abi.decode_error("0x" + twice.hex())) == "AlreadySealed(7)"


def test_a_refusal_that_cannot_be_read_keeps_what_is_known() -> None:
    cut = _selector("StakeInCooldown(uint256)").hex() + "00"
    error = abi.decode_error(cut)
    assert error is not None and (error.name, error.args) == ("StakeInCooldown", ())
    assert abi.decode_error("0xdeadbeef") is None and abi.decode_error("") is None


def test_the_events_the_console_reads_are_in_the_interfaces() -> None:
    names = {i["name"] for c in WATCHED for i in abi.interface(c) if i["type"] == "event"}
    assert names >= {
        "RoundSealed",
        "RoundCreated",
        "CommitmentRecorded",
        "UpdateRevealed",
        "MissingRevealMarked",
        "AnomalyReportProposed",
        "AnomalyReportAppealed",
        "AppealResolved",
        "ReportCancelled",
        "StakeDeposited",
        "StakeSlashed",
        "RewardCredited",
        "SlashSettled",
        "SlashingFinalized",
        "RoundFinalized",
    }
