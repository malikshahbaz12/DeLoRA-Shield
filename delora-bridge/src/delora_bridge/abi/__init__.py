"""The contracts' interfaces (written by ``make abi``) and the names of their errors.

The coordinator passes on the errors of the vault it calls, so an answer is looked up in the
errors of all contracts.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import cache
from importlib.resources import files
from typing import Any

from eth_abi.abi import decode
from eth_utils.crypto import keccak

TOKEN, COORDINATOR = "DeLoRAToken", "RoundCoordinator"
ENGINE, VAULT = "SlashingEngine", "StakingVault"
CONTRACTS = (TOKEN, COORDINATOR, ENGINE, VAULT)
#: the reporter of a deployment with validators (ADR-026); others have none
COUNCIL = "ReportCouncil"
#: the hash of every round's verdicts (ADR-028); contracts deployed before it have none
SEALS = "RoundSeals"


@cache
def interface(name: str) -> list[dict[str, Any]]:
    """The ABI of a contract. Shared between callers, who do not change it."""
    text = files(__package__).joinpath(f"{name}.json").read_text(encoding="utf-8")
    document: list[dict[str, Any]] = json.loads(text)
    return document


@dataclass(frozen=True)
class ContractError:
    """What a contract answered instead of doing it: ``WindowExpired`` or
    ``InsufficientStakeBalance(0, 100000000000000000000)``."""

    name: str
    args: tuple[Any, ...] = ()

    def __str__(self) -> str:
        return f"{self.name}({', '.join(map(str, self.args))})" if self.args else self.name


@cache
def _errors() -> dict[str, tuple[str, list[str]]]:
    """Selector -> (name, argument types)."""
    table: dict[str, tuple[str, list[str]]] = {}
    for contract in (*CONTRACTS, COUNCIL, SEALS):
        for item in interface(contract):
            if item["type"] == "error":
                types = [str(i["type"]) for i in item["inputs"]]
                selector = keccak(text=f"{item['name']}({','.join(types)})")[:4].hex()
                table[selector] = (str(item["name"]), types)
    return table


def decode_error(data: str) -> ContractError | None:
    """The error behind the bytes of a refused call; None when it is none of ours."""
    raw = data.removeprefix("0x")
    known = _errors().get(raw[:8].lower())
    if known is None:
        return None
    name, types = known
    try:
        return ContractError(name, tuple(decode(types, bytes.fromhex(raw[8:]))))
    except Exception:  # the name alone says enough
        return ContractError(name)
