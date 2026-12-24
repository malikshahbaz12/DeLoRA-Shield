"""A small ledger, written straight into the database as the bridge and its indexer write it, so
that the API's read model is tested without a chain (P5-07). The names and arguments of the events
are those of the contracts (delora-contracts/src); numbers are text, as in ``chain_events``."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
from typing import Any

from delora_api.db import (
    BridgeEvent,
    ChainAttachment,
    ChainBridge,
    ChainDeployment,
    ChainEvent,
    ChainRound,
    ChainStep,
    ChainWallet,
    Database,
    utcnow,
)

DLORA = 10**18
STAKE = 100 * DLORA
#: the chain's time of block 0
T0 = dt.datetime(2026, 12, 24, 12, 0, tzinfo=dt.UTC)
CONTRACTS = {
    name: f"0x{n:040x}"
    for n, name in enumerate(
        ("DeLoRAToken", "RoundCoordinator", "SlashingEngine", "StakingVault"), start=0xA1
    )
}
ROLES = {"operator": f"0x{0xB1:040x}", "reporter": f"0x{0xB2:040x}", "arbiter": f"0x{0xB3:040x}"}
#: a round of ten: two are Blocked, one Quarantined, one Rejected
VERDICTS = {f"client-{i:02d}": "ALLOW" for i in range(10)} | {
    "client-01": "BLOCK",
    "client-04": "BLOCK",
    "client-05": "QUARANTINE",
    "client-07": "REJECT",
}
BLOCKED = ["client-01", "client-04"]


def file_hash(client: str) -> str:
    return hashlib.sha256(client.encode()).hexdigest()


class Ledger:
    """One set of contracts. Every event has a block and a transaction of its own."""

    def __init__(self, db: Database, *, genesis: str = "aa", seen: dt.datetime | None = None):
        self.db, self.block, self.id = db, 0, f"31337-{genesis * 4}"
        self.wallets: dict[tuple[str, str], str] = {}
        with db.session() as s:
            s.add(
                ChainDeployment(
                    id=self.id,
                    chain_id=31337,
                    genesis_hash="0x" + genesis * 32,
                    contracts=CONTRACTS,
                    roles=ROLES,
                    parameters={
                        "minimum_stake_wei": str(STAKE),
                        "max_participants": 64,
                        "report_window_s": 3600,
                        "dispute_window_s": 1800,
                        "appeal_window_s": 7200,
                    },
                    last_seen_utc=seen or utcnow(),
                )
            )

    def bridge(self, *, age_s: float = 0.0, **values: Any) -> None:
        with self.db.session() as s:
            s.add(
                ChainBridge(
                    **{
                        "id": f"bridge-{self.id}",
                        "slot": "main",
                        "hostname": "test",
                        "pid": 1,
                        "deployment_id": self.id,
                        "state": "running",
                        "settings": {
                            "confirmations": 1,
                            "fast_forward": True,
                            "auto_attach": "off",
                            "store": "local",
                        },
                        "block_number": self.block,
                        "clock_offset_s": 61.5,
                        "heartbeat_utc": utcnow() - dt.timedelta(seconds=age_s),
                        **values,
                    }
                )
            )

    def attach(self, run: str, source: str = "cli", **values: Any) -> None:
        with self.db.session() as s:
            s.add(ChainAttachment(deployment_id=self.id, run_id=run, source=source, **values))

    def tell(self, type_: str, run: str | None, round_id: str | None, payload: Any) -> None:
        with self.db.session() as s:
            s.add(BridgeEvent(type=type_, experiment=run, round=round_id, payload=payload))

    def step(self, run: str, round_id: str, step: str, client: str = "", **values: Any) -> None:
        with self.db.session() as s:
            s.add(
                ChainStep(
                    **{
                        "deployment_id": self.id,
                        "run_id": run,
                        "round_id": round_id,
                        "step": step,
                        "client_id": client,
                        "status": "confirmed",
                        "tx_hash": f"0x{self.block:064x}",
                        "gas_used": 21_000,
                        **values,
                    }
                )
            )

    def event(self, contract: str, name: str, number: int | None = None, **args: Any) -> str:
        """Returns the hash of its transaction."""
        self.block += 1
        tx = f"0x{self.block:064x}"
        if number is not None:
            args = {"roundId": str(number), **args}
        with self.db.session() as s:
            s.add(
                ChainEvent(
                    deployment_id=self.id,
                    chain_id=31337,
                    block_number=self.block,
                    block_hash=f"0x{self.block + 10**6:064x}",
                    block_time_utc=T0 + dt.timedelta(seconds=self.block),
                    tx_hash=tx,
                    log_index=0,
                    contract=contract,
                    name=name,
                    args=args,
                    chain_round_id=number,
                )
            )
        return tx

    def enrol(self, run: str, clients: list[str]) -> None:
        """A wallet and the minimum stake for each client."""
        for client in clients:
            address = f"0x{0xC000 + len(self.wallets):040x}"
            self.wallets[run, client] = address
            with self.db.session() as s:
                s.add(
                    ChainWallet(
                        deployment_id=self.id, run_id=run, client_id=client, address=address
                    )
                )
            self.event(
                "StakingVault",
                "StakeDeposited",
                node=address,
                amount=str(STAKE),
                newBalance=str(STAKE),
            )

    def round(self, run: str, round_id: str, number: int | None, **values: Any) -> str:
        """The bridge's row of a round. Returns the hash of its verdict table."""
        table = json.dumps(
            {
                "clients": [
                    {"client_id": c, "verdict": v, "file_sha256": file_hash(c)}
                    for c, v in VERDICTS.items()
                ]
            }
        )
        table_hash = "0x" + hashlib.sha256(table.encode()).hexdigest()
        with self.db.session() as s:
            s.add(
                ChainRound(
                    **{
                        "deployment_id": self.id,
                        "run_id": run,
                        "round_id": round_id,
                        "model_version": f"{run}/{round_id}",
                        "chain_round_id": number,
                        "status": "open",
                        "phase": "commit",
                        "verdict_table": table,
                        "table_hash": table_hash,
                        "commit_deadline_utc": T0 + dt.timedelta(hours=1),
                        **values,
                    }
                )
            )
        return table_hash

    def commit(self, run: str, number: int, clients: list[str]) -> None:
        for c in clients:
            self.event(
                "RoundCoordinator",
                "CommitmentRecorded",
                number,
                client=self.wallets[run, c],
                commitmentHash="0x" + "0" * 64,
            )

    def reveal(self, run: str, number: int, clients: list[str]) -> None:
        for c in clients:
            self.event(
                "RoundCoordinator",
                "UpdateRevealed",
                number,
                client=self.wallets[run, c],
                payloadHash=f"0x{file_hash(c)}",
                artifactURI=f"sha256:{file_hash(c)}",
            )

    def report(self, run: str, number: int, clients: list[str], table_hash: str) -> None:
        self.event(
            "SlashingEngine",
            "AnomalyReportProposed",
            number,
            reporter=ROLES["reporter"],
            metricsHash=table_hash,
            disputeDeadline="1798113600",
            maliciousNodes=[self.wallets[run, c] for c in clients],
        )

    def slash(self, run: str, number: int, lost: list[str], gained: list[str]) -> dict[str, int]:
        """Half is burned, the rest shared out; what the division leaves over is burned too."""
        each = len(lost) * STAKE // 2 // len(gained)
        amounts = {"confiscated": len(lost) * STAKE, "redistributed": each * len(gained)}
        amounts["burned"] = amounts["confiscated"] - amounts["redistributed"]
        text = {k: str(v) for k, v in amounts.items()}
        for c in lost:
            self.event(
                "StakingVault",
                "StakeSlashed",
                number,
                attacker=self.wallets[run, c],
                confiscated=str(STAKE),
            )
        for c in gained:
            self.event(
                "StakingVault",
                "RewardCredited",
                number,
                node=self.wallets[run, c],
                amount=str(each),
            )
        self.event("StakingVault", "SlashSettled", number, **text)
        return amounts


def slashed_round(ledger: Ledger, run: str = "synth", number: int = 1) -> dict[str, int]:
    """A whole round of ten: one client never shows its update, two are Blocked and lose their
    stake to the seven others. Returns the amounts in wei."""
    everybody = list(VERDICTS)
    shown = [c for c in everybody if c != "client-07"]
    ledger.enrol(run, everybody)
    table_hash = ledger.round(run, "round-000", number)
    ledger.commit(run, number, everybody)
    ledger.reveal(run, number, shown)
    ledger.event(
        "RoundCoordinator", "MissingRevealMarked", number, client=ledger.wallets[run, "client-07"]
    )
    ledger.report(run, number, BLOCKED, table_hash)
    amounts = ledger.slash(run, number, BLOCKED, [c for c in shown if c not in BLOCKED])
    with ledger.db.session() as s:
        row = s.query(ChainRound).filter_by(deployment_id=ledger.id, chain_round_id=number).one()
        row.status, row.phase, row.outcome = "settled", "finalized", "slashed"
        row.report_hash, row.report_status = table_hash, "executed"
        row.burned, row.redistributed = str(amounts["burned"]), str(amounts["redistributed"])
        row.settled_utc = utcnow()
    return amounts
