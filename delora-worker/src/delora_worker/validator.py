"""A validator: judges a round again on its own computer before anybody is reported (ADR-026).

    export DELORA_WALLET_PASSPHRASE_FILE=~/.delora-validator/passphrase
    export DELORA_VALIDATOR_KEY_FILE=~/.delora-validator/server-key
    .venv/bin/python -m delora_client.wallet new --file ~/.delora-validator/validator.json
    .venv/bin/python -m delora_worker.validator --server https://… --wallet ~/.delora-validator/validator.json \
        --rpc URL --coordinator 0x… --policy policies/stage2.yaml

It signs a report only when all of this holds:

- the round on the chain is the one that is named, and it was opened with a policy that the
  validator's owner has given with ``--policy``;
- every file was revealed on the chain by its sender, except those that the firewall refuses;
- the firewall installed here gives every client the verdict of the server's table;
- the accused addresses are exactly those that revealed a file which is Blocked here.

Otherwise it says no, with the reason. It needs no ETH: it only signs, the bridge pays. What it
cannot check is said in ADR-026: the class references and the address of the merged model come from
the server.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import tempfile
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from eth_account.messages import encode_typed_data
from eth_utils.address import to_checksum_address
from eth_utils.crypto import keccak

from delora_client import wallet as purse
from delora_client.node import NodeError, Server
from delora_common.logging_utils import get_logger
from delora_common.node_wallet import report_message, round_name_on_chain
from delora_common.policy import FirewallPolicy, load_policy, policy_hash
from delora_engine.firewall import pipeline

log = get_logger("validator")

KEY_ENV = "DELORA_VALIDATOR_KEY"
#: Two processors round differently in the last digits; a real difference is far larger.
TOLERANCE = 1e-3
#: ``RoundCoordinator.ParticipantStatus.Revealed``
REVEALED = 2
#: The only paths a server may name: nothing it says can leave the work folder.
SAFE = re.compile(
    r"round-\d{3,6}/(global_in\.safetensors|(updates|reference)/[A-Za-z0-9][A-Za-z0-9._-]*\.safetensors)"
)
ROUND = re.compile(r"round-\d{3,6}")

COUNCIL_ABI: list[dict[str, Any]] = [
    purse._f("isValidator", "address", "bool", view=True),
    purse._f("threshold", "", "uint256", view=True),
    purse._f("engine", "", "address", view=True),
]
ENGINE_ABI = [purse._f("authorizedReporter", "", "address", view=True)]
ROUNDS_ABI = [
    purse._f("getRoundParticipants", "uint256", "address[]", view=True),
    purse._f("submissions", "uint256,address", "bytes32,bytes32,uint8", view=True),
]


class DisagreesError(RuntimeError):
    """The report is not right, or cannot be checked; the message is sent as the reason."""


class ValidationServer(Server):
    api = "/api/v1/validation"

    def cases(self) -> list[dict[str, Any]]:
        with self._open("GET", "/cases") as r:
            found: list[dict[str, Any]] = json.loads(r.read())["items"]
        return found

    def vote(self, case: int, body: dict[str, Any]) -> None:
        data = json.dumps(body).encode()
        with self._open(
            "PUT", f"/cases/{case}/vote", data, **{"Content-Type": "application/json"}
        ) as r:
            r.read()


class Validator:
    def __init__(
        self,
        server: ValidationServer,
        wallet: purse.Wallet,
        policies: list[FirewallPolicy],
        work: Path,
    ) -> None:
        self.server, self.wallet, self.work = server, wallet, work
        self.policies = {policy_hash(p): p for p in policies}
        eth = wallet.w3.eth
        engine = eth.contract(address=wallet.engine.address, abi=ENGINE_ABI)
        self.rounds = eth.contract(address=wallet.coordinator.address, abi=ROUNDS_ABI)
        self.council = str(wallet._ask(engine.functions.authorizedReporter().call))
        council = eth.contract(address=self.council, abi=COUNCIL_ABI)
        try:
            known = bool(council.functions.isValidator(wallet.address).call())
        except Exception:  # a plain address answers nothing
            raise purse.WalletError(
                f"the engine's reporter {self.council} is no council of validators"
            ) from None
        if not known:
            raise purse.WalletError(f"{wallet.address} is not a validator of {self.council}")

    # ------------------------------------------------------------- one case
    def look(self) -> int:
        """Vote on everything that waits. Returns how many votes were cast."""
        n = 0
        for case in self.server.cases():
            where = {"run": case["run_id"], "round": case["round_id"]}
            try:
                self.check(case)
            except DisagreesError as no:
                self.server.vote(case["id"], {"agrees": False, "note": str(no)[:1000]})
                log.warning("refused to sign", extra={**where, "reason": str(no)})
            else:
                self.server.vote(case["id"], {"agrees": True, "signature": self.sign(case)})
                log.info("signed", extra=where)
            n += 1
        return n

    def sign(self, case: dict[str, Any]) -> str:
        message = report_message(
            self.wallet.chain_id,
            self.council,
            int(case["number"]),
            case["metrics_hash"],
            case["nodes"],
            case["uri"],
        )
        signed = self.wallet.account.sign_message(encode_typed_data(full_message=message))
        return "0x" + bytes(signed.signature).hex()

    def check(self, case: dict[str, Any]) -> None:
        """Returns when the report is right; ``DisagreesError`` otherwise."""
        run, last, number = str(case["run_id"]), str(case["round_id"]), int(case["number"])
        if case["chain_id"] != self.wallet.chain_id or case["council"] != self.council:
            raise DisagreesError("the case is for another chain or council")
        if "0x" + bytes(keccak(text=case["table"])).hex() != case["metrics_hash"]:
            raise DisagreesError("the hash is not that of the verdict table")
        table = json.loads(case["table"])
        if (table["run_id"], table["round_id"]) != (run, last):
            raise DisagreesError("the verdict table belongs to another round")
        policy = self.policies.get(table["policy_hash"])
        if policy is None:
            raise DisagreesError(
                f"policy {table['policy_hash'][:12]} is not one this validator accepts"
            )
        rounds = sorted(case["rounds"], key=lambda r: str(r["round_id"]))
        names = [str(r["round_id"]) for r in rounds]
        if not names or names[-1] != last or not all(ROUND.fullmatch(n) for n in names):
            raise DisagreesError("the files of the round were not given")
        if rounds[-1]["number"] != number:
            raise DisagreesError("the round has another number on the chain")
        if policy.stage2 is None:
            rounds = rounds[-1:]  # without a memory the earlier rounds do not matter
        elif names != [f"round-{i:03d}" for i in range(len(names))]:
            raise DisagreesError("rounds are missing, and Stage 2 remembers all of them")

        self.work.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=self.work) as tmp:
            for r in rounds:
                blocked, records = self._judge(run, r, policy, Path(tmp))
        self._compare(table, records)
        accused = [to_checksum_address(a) for a in case["nodes"]]
        if len(set(accused)) != len(accused) or set(accused) != blocked:
            raise DisagreesError(
                f"{len(accused)} addresses are accused; Blocked here are {len(blocked)}, and they"
                " are not the same"
            )

    def _judge(
        self, run: str, r: dict[str, Any], policy: FirewallPolicy, tmp: Path
    ) -> tuple[set[str], dict[str, Any]]:
        """(addresses that revealed a file which is Blocked here, verdict records by client)"""
        round_id, number = str(r["round_id"]), int(r["number"])
        name = round_name_on_chain(run, round_id, policy_hash(policy))
        if number < 1 or self.wallet.round(number).name != name:
            raise DisagreesError(f"{round_id} was not opened on the chain with this policy")
        revealed = dict(self._revealed(number))
        folder = tmp / round_id
        for sub in ("updates", "reference"):
            (folder / sub).mkdir(parents=True)
        for f in r["files"]:
            path = str(f["path"])
            if not SAFE.fullmatch(path) or not path.startswith(f"{round_id}/"):
                raise DisagreesError("the server named a file that has no place in a round")
            self.server.download(f"cases/{r['case']}/files/{path}", f, tmp / path)
        # only what the firewall needs: the hashes that the clients declared
        (folder / "manifest.json").write_text(json.dumps({"declared_sha256": r["declared"]}))
        try:
            result = pipeline.run(
                folder,
                policy,
                audit_log=tmp / "audit.jsonl",
                stage2_root=tmp / "_stage2" if policy.stage2 is not None else None,
            )
        except (FileNotFoundError, ValueError) as err:  # what was given is not a whole round
            raise DisagreesError(
                f"{round_id} cannot be judged from the files given ({type(err).__name__})"
            ) from None
        records = {v.client_id: v for v in result.records}
        shown = set(revealed.values())
        blocked_files = set()
        for client, v in records.items():
            sha = str((v.extra or {}).get("file_sha256"))
            if sha not in shown and v.verdict != "REJECT":
                raise DisagreesError(f"{round_id}: nobody revealed the file of {client}")
            if v.verdict == "BLOCK":
                blocked_files.add(sha)
        allowed = {
            str((v.extra or {}).get("file_sha256"))
            for v in records.values()
            if v.verdict != "BLOCK"
        }
        if blocked_files & allowed:
            raise DisagreesError(f"{round_id}: one file has two verdicts")
        return {a for a, sha in revealed.items() if sha in blocked_files}, records

    def _revealed(self, number: int) -> Iterator[tuple[str, str]]:
        """Address -> sha256 of the file it revealed, from the contract itself."""
        ask = self.wallet._ask
        for a in ask(self.rounds.functions.getRoundParticipants(number).call):
            _, payload, status = ask(self.rounds.functions.submissions(number, a).call)
            if status == REVEALED:
                yield to_checksum_address(a), bytes(payload).hex()

    @staticmethod
    def _compare(table: dict[str, Any], records: dict[str, Any]) -> None:
        told = {c["client_id"]: c for c in table["clients"]}
        if len(told) != len(table["clients"]) or told.keys() != records.keys():
            raise DisagreesError("the verdict table names other clients than the files")
        for client, mine in records.items():
            theirs = told[client]
            if theirs["verdict"] != mine.verdict:
                raise DisagreesError(
                    f"{client} is {mine.verdict} here and {theirs['verdict']} in the table"
                )
            if theirs["file_sha256"] != (mine.extra or {}).get("file_sha256"):
                raise DisagreesError(f"{client}: the table is about another file")
            scores = theirs["scores"]
            if scores.keys() != mine.scores.keys() or not all(
                math.isclose(scores[k], v, rel_tol=TOLERANCE, abs_tol=TOLERANCE)
                for k, v in mine.scores.items()
            ):
                raise DisagreesError(f"{client} has other scores here than in the table")


def _server_key() -> str:
    direct, file = os.environ.get(KEY_ENV), os.environ.get(f"{KEY_ENV}_FILE")
    if direct:
        return direct
    if not file:
        raise purse.WalletError(f"set {KEY_ENV}_FILE (or {KEY_ENV})")
    try:
        return Path(file).expanduser().read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError) as err:
        raise purse.WalletError(f"{KEY_ENV}_FILE cannot be read: {type(err).__name__}") from None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="python -m delora_worker.validator",
        description="Judges rounds again and signs the reports that are right (test chains only).",
    )
    ap.add_argument("--server", required=True, help="address of the DeLoRA-Shield server")
    ap.add_argument("--ca-file", help="certificate of the server's own authority")
    ap.add_argument("--wallet", type=Path, required=True, help="the validator's key file")
    ap.add_argument("--rpc", help=f"JSON-RPC address of the chain (or {purse.RPC_ENV})")
    ap.add_argument("--coordinator", required=True, help="address of the RoundCoordinator")
    ap.add_argument(
        "--policy", type=Path, action="append", required=True, help="a policy you accept"
    )
    ap.add_argument("--work-dir", type=Path, default=Path("validator-work"))
    ap.add_argument("--poll", type=float, default=10.0, help="seconds between two looks")
    ap.add_argument("--once", action="store_true", help="look once and stop")
    args = ap.parse_args(argv)
    try:
        url = args.rpc or os.environ.get(purse.RPC_ENV, "")
        if not url:
            raise purse.WalletError(f"give the chain's address with --rpc or {purse.RPC_ENV}")
        account = purse.open_key(args.wallet, purse.passphrase())
        me = Validator(
            ValidationServer(args.server, _server_key(), args.ca_file),
            purse.Wallet(account, url, args.coordinator),
            [load_policy(p) for p in args.policy],
            args.work_dir,
        )
        log.info("validator started", extra={"address": me.wallet.address, "council": me.council})
        while True:
            try:
                me.look()
            except (OSError, purse.WalletError) as err:  # an outage is waited out, not voted on
                if args.once:
                    raise
                log.warning("waiting", extra={"reason": str(err)[:300]})
            if args.once:
                return 0
            time.sleep(args.poll)
    except KeyboardInterrupt:
        return 0
    except (purse.WalletError, NodeError, OSError) as err:
        sys.stderr.write(f"validator: {err}\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
