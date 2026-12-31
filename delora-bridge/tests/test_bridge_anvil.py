"""P5-13: from the firewall's verdicts to the slash on a chain: Anvil, with the contracts that the
deploy script (P4-07) puts on it. The updates are generated (rehearsal.py: no policy in use can
Block today); the firewall, the bridge, the transactions and the contracts are the real ones.

Skipped where Foundry is missing. CI sets DELORA_TEST_NEEDS_ANVIL=1: then that is a failure.
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, NamedTuple

import pytest
from fake_chain import KEYS
from sqlalchemy import select
from web3.types import RPCEndpoint

from delora_api import settlement
from delora_api.db import Database
from delora_api.db.models import BridgeEvent, ChainRound, ChainStep
from delora_api.settings import Settings
from delora_bridge import rehearsal
from delora_bridge.bridge import Bridge
from delora_bridge.chain_client import ChainClient
from delora_bridge.cli import main
from delora_bridge.records import Records
from delora_bridge.settings import BridgeSettings, ConfigError
from delora_bridge.state_machine import Participant, ReportStatus, Settler, commitment
from delora_bridge.verdicts import RoundFacts, Rounds
from delora_common.policy import load_policy

REPO = Path(__file__).resolve().parents[2]
RING = rehearsal.ring_of(10, 4, 0)
OTHERS = [c for c in rehearsal.client_names(10) if c not in RING]


def _until(true: Callable[[], bool], what: str, seconds: float = 90.0, every: float = 0.05) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if true():
            return
        time.sleep(every)
    raise AssertionError(f"{what}: not within {seconds:.0f} s")


# ---------------------------------------------------------------- a chain with the contracts


class Foundry(NamedTuple):
    anvil: str
    forge: str


class Local(NamedTuple):
    url: str
    deployment_file: Path


@pytest.fixture(scope="module")
def foundry() -> Foundry:
    where = os.pathsep.join([os.environ.get("PATH", ""), str(Path.home() / ".foundry/bin")])
    anvil, forge = (shutil.which(name, path=where) for name in ("anvil", "forge"))
    if anvil is None or forge is None:
        if os.environ.get("DELORA_TEST_NEEDS_ANVIL"):
            pytest.fail("anvil and forge are missing, and DELORA_TEST_NEEDS_ANVIL is set")
        pytest.skip("needs anvil and forge (Foundry: https://getfoundry.sh)")
    return Foundry(anvil, forge)


@pytest.fixture(scope="module")
def deploy_env() -> dict[str, str]:
    """More settings for the deploy script. Another file overrides it to add validators."""
    return {}


@pytest.fixture(scope="module")
def local(
    foundry: Foundry, tmp_path_factory: pytest.TempPathFactory, deploy_env: dict[str, str]
) -> Iterator[Local]:
    """The contracts are deployed from a copy: the script writes their addresses into its own
    folder, where those of the developer's chain are."""
    copy = tmp_path_factory.mktemp("chain") / "contracts"
    shutil.copytree(
        REPO / "delora-contracts",
        copy,
        ignore=shutil.ignore_patterns("broadcast", "deployments", "*.log"),
    )
    (copy / "deployments").mkdir()
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    node = subprocess.Popen([foundry.anvil, "--port", str(port), "--silent"])
    try:
        _until(lambda: _answers(port), "Anvil answers", 20)
        done = subprocess.run(
            [
                *(foundry.forge, "script", "script/DeployLocal.s.sol"),
                *("--rpc-url", url, "--broadcast", "--offline"),
            ],
            cwd=copy,
            env={**os.environ, **deploy_env},
            check=False,
            capture_output=True,
            text=True,
            timeout=600,
        )
        assert done.returncode == 0, done.stderr[-3000:]
        yield Local(url, copy / "deployments" / "31337.json")
    finally:
        node.terminate()
        node.wait(timeout=20)


def _answers(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


@pytest.fixture
def chain(local: Local, monkeypatch: pytest.MonkeyPatch) -> ChainClient:
    """The settings that the bridge and the commands read, and our own look at the chain."""
    monkeypatch.setenv("DELORA_BRIDGE_RPC_URL", local.url)
    monkeypatch.setenv("DELORA_BRIDGE_DEPLOYMENT_FILE", str(local.deployment_file))
    monkeypatch.setenv("DELORA_BRIDGE_FAST_FORWARD", "1")
    monkeypatch.setenv("DELORA_BRIDGE_POLL_S", "0.1")
    client = ChainClient(BridgeSettings())
    client.connect()
    return client


# ---------------------------------------------------------------- runs and bridges


def _make(name: str, rounds: int = 3) -> str:
    """A run of its own for each test: wallets belong to a run, and a slashed one is out for good."""
    policy = load_policy(rehearsal.POLICY)
    run = rehearsal.make_run(Settings().runs_root(), policy, name=name, rounds=rounds)
    assert main(["attach", "--run", run]) == 0
    return run


@contextmanager
def _running(**settings: Any) -> Iterator[Bridge]:
    """The bridge itself, in this process."""
    bridge = Bridge(BridgeSettings(**settings), Settings())
    failed: list[BaseException] = []

    def work() -> None:
        try:
            bridge.run()
        except BaseException as exc:
            failed.append(exc)

    thread = threading.Thread(target=work)
    thread.start()
    try:
        yield bridge
    finally:
        bridge.request_stop()
        thread.join(timeout=60)
    assert not thread.is_alive() and failed == []


class Look:
    """What the database and the chain say about a run."""

    def __init__(self, chain: ChainClient, run: str) -> None:
        assert chain.deployment is not None
        self.chain, self.run = chain, run
        self.db = Database(Settings().DATABASE_URL)
        self.records = Records(self.db, chain.deployment)

    def round(self, round_id: str) -> ChainRound:
        row = self.records.round(self.run, round_id)
        assert row is not None
        return row

    def stands(self, round_id: str, status: str) -> bool:
        row = self.records.round(self.run, round_id)
        return row is not None and row.status == status

    def wait_settled(self, rounds: int) -> list[ChainRound]:
        def done() -> bool:
            rows = self.records.rounds(self.run)
            assert all(r.status != "failed" for r in rows), [r.error for r in rows]
            return [r.status for r in rows] == ["settled"] * rounds

        _until(done, f"{rounds} rounds are settled")
        return self.records.rounds(self.run)

    def wait_report(self, round_id: str, status: str) -> int:
        """The round's number on the chain, once its report has this status."""

        def there() -> bool:
            row = self.records.round(self.run, round_id)
            return row is not None and row.report_status == status

        _until(there, f"the report is {status}")
        number = self.round(round_id).chain_round_id
        assert number is not None
        return number

    def address(self, client: str) -> str:
        return KEYS.client(self.run, client).address

    def staked(self, client: str) -> int:
        return int(self.chain.call(self.chain.vault.stakedBalances(self.address(client))))

    def report(self, number: int) -> Any:
        return self.chain.call(self.chain.engine.getReport(number))

    def seal(self, row: ChainRound) -> str:
        return "0x" + bytes(self.chain.call(self.chain.seals.sealOf(row.chain_round_id))).hex()

    def count_steps(self, step: str) -> int:
        with self.db.session() as s:
            query = select(ChainStep).where(ChainStep.run_id == self.run, ChainStep.step == step)
            return len(s.scalars(query).all())

    def events(self, type_: str) -> list[dict[str, Any]]:
        with self.db.session() as s:
            rows = s.scalars(select(BridgeEvent).where(BridgeEvent.type == type_))
            return [r.payload for r in rows if r.experiment == self.run]


# ---------------------------------------------------------------- the way to the slash


def test_from_the_verdicts_to_the_slash(chain: ChainClient) -> None:
    """Ten clients, four of them a ring. They are Quarantined twice, which costs nothing, and
    Blocked in the third round, which costs them their stake."""
    burn_address = chain.call(chain.vault.BURN_ADDRESS())
    gone = int(chain.call(chain.token.balanceOf(burn_address)))
    look = Look(chain, _make("slash"))
    with _running():
        rows = look.wait_settled(3)
    assert [r.outcome for r in rows] == ["clean", "clean", "slashed"]
    numbers = [r.chain_round_id for r in rows]
    assert None not in numbers and numbers == sorted(numbers)  # type: ignore[type-var]

    # one report, on the Blocked clients only, with the hash of the evidence
    for row in rows[:2]:
        assert ReportStatus(look.report(row.chain_round_id or 0)[2]) is ReportStatus.NONE
    last = rows[2]
    report = look.report(last.chain_round_id or 0)
    facts = Rounds(Settings()).facts(look.run, "round-002")
    assert facts.blocked == RING
    assert ReportStatus(report[2]) is ReportStatus.EXECUTED
    assert "0x" + bytes(report[0]).hex() == facts.table_hash == last.table_hash
    assert set(report[5]) == {look.address(c) for c in RING}

    # the balances: what the ring lost is half burned, half shared out, and nothing is missing
    stake = 100 * 10**18
    burned, redistributed = int(last.burned or 0), int(last.redistributed or 0)
    assert burned + redistributed == 4 * stake and 0 <= burned - redistributed < 2 * len(OTHERS)
    assert {c: look.staked(c) for c in RING} == dict.fromkeys(RING, 0)
    share = redistributed // len(OTHERS)
    assert {c: look.staked(c) for c in OTHERS} == dict.fromkeys(OTHERS, stake + share)
    # burned means sent to an address nobody has the key of; the supply itself stays as minted
    assert int(chain.call(chain.token.balanceOf(burn_address))) == gone + burned
    for c in RING:
        assert chain.call(chain.vault.isSlashedAndBlacklisted(look.address(c)))

    # client-00 sent another file than it had committed to in the second round
    status = chain.call(
        chain.coordinator.getParticipantStatus(rows[1].chain_round_id, look.address("client-00"))
    )
    assert Participant(status) is Participant.EXPIRED_UNREVEALED

    # the console reads the same from the database (IF-API-25, IF-API-21)
    detail = settlement.round_detail(look.db, look.run, "round-002")
    assert (detail.committed, detail.revealed, detail.reported, detail.slashed) == (10, 10, 4, 4)
    assert [c.client_id for c in detail.client_rows if c.state == "slashed"] == RING
    assert detail.evidence.reported_hash == detail.evidence.table_hash
    # every round has its seal, also the two in which nobody was reported (ADR-028)
    for row in rows:
        shown = settlement.round_detail(look.db, look.run, row.round_id).evidence
        assert shown.sealed_hash == shown.table_hash == look.seal(row)
    on_run = settlement.run_stake(look.db, look.run)
    assert on_run is not None and on_run.lost == dict.fromkeys(RING, "100")
    assert [e["attackers"] for e in look.events("chain.slash.executed")] == [4]


def test_the_evidence_can_be_checked_by_anybody_who_has_the_files(
    chain: ChainClient, capsys: pytest.CaptureFixture[str]
) -> None:
    look = Look(chain, _make("verify"))
    with _running():
        look.wait_settled(3)
    capsys.readouterr()
    assert main(["verify", "--run", look.run, "--round", "round-002"]) == 0
    assert "FAILED" not in capsys.readouterr().out

    file = Settings().runs_root() / "lab" / "verify" / "audit.jsonl"
    lines = [json.loads(line) for line in file.read_text().splitlines()]
    for rec in lines:
        if (rec["round_id"], rec["client_id"]) == ("round-002", RING[0]):
            rec["scores"]["combined"] = 0.0  # somebody makes the evidence look better
    file.write_text("".join(json.dumps(rec) + "\n" for rec in lines))
    assert main(["verify", "--run", look.run, "--round", "round-002"]) == 1
    assert "FAILED" in capsys.readouterr().out


def test_a_rewritten_round_no_longer_fits_its_seal(
    chain: ChainClient, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nobody was Blocked in this round, so no report holds its hash. Whoever runs the server can
    change the files and the database together; only the chain still knows (ADR-028)."""
    look = Look(chain, _make("rewritten", rounds=1))
    with _running():
        (row,) = look.wait_settled(1)
    verify = ["verify", "--run", look.run, "--round", "round-000"]
    assert main(verify) == 0
    assert "ok      the sealed hash is the table's" in capsys.readouterr().out

    file = Settings().runs_root() / "lab" / "rewritten" / "audit.jsonl"
    lines = [json.loads(line) for line in file.read_text().splitlines()]
    lines[0]["scores"]["combined"] = 0.0
    file.write_text("".join(json.dumps(rec) + "\n" for rec in lines))
    forged = Rounds(Settings()).facts(look.run, "round-000")
    assert forged.table_hash != row.table_hash
    look.records.update_round(row.id, verdict_table=forged.table, table_hash=forged.table_hash)
    assert main(verify) == 1
    failed = [ln for ln in capsys.readouterr().out.splitlines() if ln.startswith("FAILED")]
    assert failed == ["FAILED  the sealed hash is the table's"]


def test_verdicts_that_were_changed_after_their_seal_slash_nobody(
    chain: ChainClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The bridge was stopped behind the seal, and somebody changed the database meanwhile."""
    look, seal, changed = Look(chain, _make("changed")), Settler._seal, list[str]()

    def then_changed(self: Settler, row: ChainRound, number: int) -> bool:
        done = seal(self, row, number)
        if done and row.round_id == "round-002" and not changed:
            changed.append(row.table_hash)
            self.records.update_round(row.id, table_hash="0x" + "ab" * 32)
            return False
        return done

    monkeypatch.setattr(Settler, "_seal", then_changed)
    with _running():
        _until(lambda: look.stands("round-002", "failed"), "the round is stopped")
    row = look.round("round-002")
    assert row.error == "the verdicts of this round were changed after they were sealed"
    assert (look.seal(row), row.report_status) == (changed[0], None)
    assert {look.staked(c) for c in RING} != {0}


def test_a_round_that_the_chain_took_back_is_opened_again(
    chain: ChainClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A small reorganisation: the block with the opening is gone when the seal would be next."""
    look, start, taken = Look(chain, _make("back", rounds=1)), Settler._start, list[int]()
    ask = chain.w3.provider.make_request

    def then_back(self: Settler, row: ChainRound, facts: RoundFacts) -> int | None:
        if taken:
            return start(self, row, facts)
        before = ask(RPCEndpoint("evm_snapshot"), [])["result"]
        number = start(self, row, facts)
        if number is not None:
            assert ask(RPCEndpoint("evm_revert"), [before])["result"] is True
            taken.append(number)
        return number

    monkeypatch.setattr(Settler, "_start", then_back)
    with _running():
        (row,) = look.wait_settled(1)
    assert taken and (row.outcome, look.seal(row)) == ("clean", row.table_hash)


def test_a_settled_round_whose_end_the_chain_forgot_is_settled_again_and_blocks_nobody(
    chain: ChainClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A local chain that was killed goes on from its file, which is some seconds old (F66). What it
    forgot belongs to a round that was done already. Unless it is sent again, the operator's
    transactions have a gap in their numbers, and no later one is ever mined."""
    look, seal, before = Look(chain, _make("forgot", rounds=1)), Settler._seal, list[str]()
    ask = chain.w3.provider.make_request

    def remember(self: Settler, row: ChainRound, number: int) -> bool:
        there = seal(self, row, number)
        if there and not before:
            before.append(ask(RPCEndpoint("evm_snapshot"), [])["result"])
        return there

    monkeypatch.setattr(Settler, "_seal", remember)
    with _running():
        look.wait_settled(1)
        assert ask(RPCEndpoint("evm_revert"), before)["result"] is True
        later = Look(chain, _make("later", rounds=1))
        (new,) = later.wait_settled(1)
        (row,) = look.wait_settled(1)
    for one, its in ((look, row), (later, new)):
        assert (its.outcome, its.phase, one.seal(its)) == ("clean", "finalized", its.table_hash)
        detail = settlement.round_detail(one.db, one.run, "round-000")
        assert (detail.committed, detail.revealed) == (10, 10)


def _deployed(
    local: Local, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, seals: str | None
) -> dict[str, str]:
    """The file of the deployment with another address for the seals, or none."""
    document = json.loads(local.deployment_file.read_text())
    contracts: dict[str, str] = document["contracts"]
    del contracts["RoundSeals"]
    if seals is not None:
        contracts["RoundSeals"] = contracts.get(seals, seals)
    file = tmp_path / "deployment.json"
    file.write_text(json.dumps(document))
    monkeypatch.setenv("DELORA_BRIDGE_DEPLOYMENT_FILE", str(file))
    return contracts


def test_contracts_from_before_the_seals_work_as_they_did(
    chain: ChainClient,
    local: Local,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _deployed(local, tmp_path, monkeypatch, None)
    look = Look(chain, _make("before", rounds=1))
    with _running():
        (row,) = look.wait_settled(1)
    assert (row.outcome, look.count_steps("seal")) == ("clean", 0)
    detail = settlement.round_detail(look.db, look.run, "round-000")
    assert detail.evidence.sealed_hash is None
    capsys.readouterr()
    assert main(["verify", "--run", look.run, "--round", "round-000"]) == 0
    assert "sealed" not in capsys.readouterr().out


@pytest.mark.parametrize(
    ("named", "says"),
    [("DeLoRAToken", "is no RoundSeals contract"), (f"0x{0xDEAD:040x}", "there is no RoundSeals")],
)
def test_a_wrong_address_of_the_seals_is_said_at_the_start(
    chain: ChainClient,
    local: Local,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    named: str,
    says: str,
) -> None:
    assert chain.deployment is not None and "RoundSeals" in chain.deployment.contracts
    _deployed(local, tmp_path, monkeypatch, named)
    with pytest.raises(ConfigError, match=says):
        ChainClient(BridgeSettings()).connect()


# ---------------------------------------------------------------- never twice


def test_a_second_pass_sends_nothing_also_when_the_database_is_lost(
    chain: ChainClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    look = Look(chain, _make("again"))
    with _running():
        look.wait_settled(3)
    head = chain.head()  # Anvil makes a block only when a transaction comes
    with _running():
        time.sleep(2.0)
    assert chain.head() == head
    assert len(look.events("chain.slash.executed")) == 1

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'new.db'}")
    assert main(["attach", "--run", look.run]) == 0
    anew = Look(chain, look.run)
    with _running():
        rows = anew.wait_settled(3)
    assert chain.head() == head
    assert [r.outcome for r in rows] == ["clean", "clean", "slashed"]
    assert [r.chain_round_id for r in rows] == [
        r.chain_round_id for r in look.records.rounds(look.run)
    ]
    assert main(["retry", "--run", look.run]) == 0  # nothing is parked, and nothing changes
    assert anew.records.rounds(look.run)[-1].status == "settled"
    assert main(["detach", "--run", look.run]) == 0
    assert main(["retry", "--run", look.run]) == 1


def test_a_bridge_killed_between_the_commitments_sends_none_twice(chain: ChainClient) -> None:
    look = Look(chain, _make("killed", rounds=1))
    program = subprocess.Popen(
        [sys.executable, "-m", "delora_bridge", "run"], stderr=subprocess.DEVNULL
    )
    try:
        _until(
            lambda: look.count_steps("commit") >= 4,
            "some clients have committed",
            every=0.005,
        )
    finally:
        program.kill()  # no goodbye: as if the power had gone
        program.wait()
    with _running():
        (row,) = look.wait_settled(1)
    assert row.outcome == "clean"
    # approve, deposit, commit, reveal: four transactions of every wallet, and not one more
    used = {c: chain.mined_nonce(look.address(c)) for c in rehearsal.client_names(10)}
    assert used == dict.fromkeys(rehearsal.client_names(10), 4)
    detail = settlement.round_detail(look.db, look.run, "round-000")
    assert (detail.committed, detail.revealed) == (10, 10)


# ---------------------------------------------------------------- appeals


@pytest.mark.parametrize(
    ("decision", "outcome", "left"),
    [("--uphold", "cancelled", 100 * 10**18), ("--reject", "slashed", 0)],
)
def test_the_arbiter_decides_an_appeal_by_command(
    chain: ChainClient, decision: str, outcome: str, left: int
) -> None:
    look = Look(chain, _make(f"appeal{decision}"))
    with _running(FAST_FORWARD_HOLD_S=10):  # the report stays open this long, in real seconds
        number = str(look.wait_report("round-002", "proposed"))
        reason = ["--reason", "My data are unusual, not poisoned."]
        assert main(["appeal", "--round", number, "--client", RING[0], *reason]) == 0
        # somebody who was not reported has nothing to object to
        assert main(["appeal", "--round", number, "--client", OTHERS[0], *reason]) == 1
        look.wait_report("round-002", "appealed")
        assert main(["resolve-appeal", "--round", number, decision]) == 0
        rows = look.wait_settled(3)
    assert rows[2].outcome == outcome
    assert {look.staked(c) for c in RING} == {left}
    detail = settlement.round_detail(look.db, look.run, "round-002")
    assert [c.client_id for c in detail.client_rows if c.appealed] == [RING[0]]


# ---------------------------------------------------------------- what a client commits to


def test_the_contract_computes_the_same_commitment(chain: ChainClient) -> None:
    client, payload, salt = KEYS.client("run", "client").address, b"\x01" * 32, b"\x02" * 32
    asked = chain.call(chain.coordinator.computeExpectedCommitment(client, 7, payload, salt))
    assert bytes(asked) == commitment(7, client, 31337, payload, salt)
