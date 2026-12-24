"""P5-02: a finished round read from its files. The verdict table is the evidence behind a report, so
it must come out the same every time, and only a Blocked client may be reported (ADR-020 A3)."""

from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

import pytest
from eth_utils.crypto import keccak

from delora_api.settings import Settings
from delora_bridge import rehearsal
from delora_bridge.state_machine import commitment
from delora_bridge.verdicts import NotReadableError, Rounds, merged_model, table_hash
from delora_common.hashing import canonical_json

RING = rehearsal.ring_of(10, 4, 0)


@pytest.fixture
def folder(api: Settings, run: str) -> Path:
    return api.runs_root() / "lab" / "rehearsal"


def _audit(folder: Path, change: dict[str, dict[str, object]], round_id: str = "round-002") -> None:
    """Change fields of clients' lines in the audit log, as somebody who has the files could."""
    file = folder / "audit.jsonl"
    lines = [json.loads(line) for line in file.read_text().splitlines()]
    for rec in lines:
        if rec["round_id"] == round_id:
            rec.update(change.get(rec["client_id"], {}))
    file.write_text("".join(json.dumps(rec) + "\n" for rec in lines))


# ---------------------------------------------------------------- the table


def test_the_evidence_is_the_same_every_time(api: Settings, run: str) -> None:
    first, again = (Rounds(api).facts(run, "round-002") for _ in range(2))
    assert first == again
    assert first.table_hash == "0x" + keccak(text=first.table).hex()
    document = json.loads(first.table)
    assert canonical_json(document) == first.table  # one way to write it
    assert (document["run_id"], document["round_id"]) == (run, "round-002")
    assert [c["client_id"] for c in document["clients"]] == rehearsal.client_names(10)
    assert document["policy_hash"] == first.policy_hash


def test_the_evidence_holds_no_ground_truth(api: Settings, run: str) -> None:
    """The bridge knows no more than the firewall did: labels are for the lab (rule R4)."""
    table = Rounds(api).facts(run, "round-002").table
    for word in ("label", "honest", rehearsal.RING):
        assert word not in table


def test_another_audit_log_gives_another_hash(api: Settings, run: str, folder: Path) -> None:
    before = Rounds(api).facts(run, "round-002")
    _audit(folder, {"client-02": {"evidence_hash": "00" * 32}})
    after = Rounds(api).facts(run, "round-002")
    assert after.table_hash != before.table_hash and table_hash(before.table) == before.table_hash


def test_a_round_whose_files_disagree_is_not_settled(api: Settings, run: str, folder: Path) -> None:
    _audit(folder, {"client-02": {"verdict": "BLOCK"}})
    with pytest.raises(NotReadableError, match="disagree"):
        Rounds(api).facts(run, "round-002")


# ---------------------------------------------------------------- who is reported


def test_only_blocked_clients_are_reported(api: Settings, run: str) -> None:
    """The ring is Quarantined twice before it is Blocked. Quarantine costs no stake."""
    rounds = Rounds(api)
    first, second, third = (rounds.facts(run, f"round-00{i}") for i in range(3))
    assert {c.client_id for c in first.clients if c.verdict == "QUARANTINE"} == set(RING)
    assert first.blocked == [] and second.blocked == []
    assert third.blocked == RING


def test_only_the_file_that_was_judged_may_be_revealed(api: Settings, run: str) -> None:
    facts = Rounds(api).facts(run, "round-001")
    other = {c.client_id: c for c in facts.clients if not c.revealable}
    assert list(other) == ["client-00"]
    client = other["client-00"]
    assert client.verdict == "REJECT" and client.takes_part  # it commits to what it declared
    assert client.declared_sha256 != client.read_sha256


def test_a_round_has_a_name_of_its_own(api: Settings, run: str) -> None:
    rounds = Rounds(api)
    names = {rounds.facts(run, r).model_version for r in rounds.finished(run)}
    assert len(names) == 3
    assert all(n.startswith(f"{run}/round-00") and "#" in n for n in names)


# ---------------------------------------------------------------- which rounds


def test_rounds_are_settled_in_order_up_to_the_first_without_verdicts(
    api: Settings, run: str, folder: Path
) -> None:
    assert Rounds(api).finished(run) == ["round-000", "round-001", "round-002"]
    (folder / "round-001" / "round_result.json").unlink()
    assert Rounds(api).finished(run) == ["round-000"]
    assert Rounds(api).finished("lab--unknown") == []


def test_a_generated_run_is_not_a_live_one(api: Settings, run: str, folder: Path) -> None:
    rounds = Rounds(api)
    assert rounds.runs() == [run] and rounds.exists(run) and not rounds.is_live(run)
    file = folder / "round-000" / "manifest.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), "live": True}))
    assert Rounds(api).is_live(run)


def test_the_clients_are_known_before_the_first_verdicts(
    api: Settings, run: str, folder: Path
) -> None:
    (folder / "round-000" / "round_result.json").unlink()
    assert Rounds(api).clients(run) == rehearsal.client_names(10)


def test_the_bridge_waits_for_the_merged_model(run: str, folder: Path) -> None:
    round_ = folder / "round-000"
    merged = round_ / "global_out.safetensors"
    assert merged_model(round_) == (True, merged)
    merged.unlink()
    assert merged_model(round_) == (True, None)  # the merge is on record, and made no model
    (round_ / "lab_aggregate.json").unlink()
    assert merged_model(round_) == (False, None)  # the run may still be at it
    old = time.time() - 60
    os.utime(round_ / "round_result.json", (old, old))
    assert merged_model(round_) == (True, None)  # a run that merges nothing


# ---------------------------------------------------------------- what a client commits to


def test_a_commitment_is_what_the_contract_computes() -> None:
    """The value was asked from ``RoundCoordinator.computeExpectedCommitment`` on Anvil once;
    test_bridge_anvil.py asks the contract again."""
    made = commitment(
        7,
        "0x70997970C51812dc3A010C7d01b50e0d17dc79C8",
        31337,
        hashlib.sha256(b"update").digest(),
        hashlib.sha256(b"salt").digest(),
    )
    assert made.hex() == "f46aa36bf544535e943ab0eb869b533cb9871148f0f6f1cf70df35fca90e392f"
