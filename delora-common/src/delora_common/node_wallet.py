"""What a node signs to prove that a wallet is its own (ADR-025). No key and no chain in here: the
node and the server build the same message, one to sign it and one to recover the address."""

from __future__ import annotations

from typing import Any

#: The chains of the proposal. A stake with real value is out of scope.
STAKE_CHAINS = {31337: "Anvil", 421614: "Arbitrum Sepolia"}

_DOMAIN = [
    {"name": "name", "type": "string"},
    {"name": "version", "type": "string"},
    {"name": "chainId", "type": "uint256"},
    {"name": "verifyingContract", "type": "address"},
]


def wallet_message(
    chain_id: int, coordinator: str, run_id: str, node_id: str, address: str
) -> dict[str, Any]:
    """EIP-712 typed data. The chain and the contract are in it, so that a signature for a test
    says nothing on another chain."""
    return {
        "types": {
            "EIP712Domain": _DOMAIN,
            "NodeWallet": [
                {"name": "run", "type": "string"},
                {"name": "node", "type": "string"},
                {"name": "wallet", "type": "address"},
            ],
        },
        "primaryType": "NodeWallet",
        "domain": {
            "name": "DeLoRA-Shield",
            "version": "1",
            "chainId": chain_id,
            "verifyingContract": coordinator,
        },
        "message": {"run": run_id, "node": node_id, "wallet": address},
    }


def round_name_on_chain(run_id: str, round_id: str, policy_hash: str) -> str:
    """What a round is called on the chain (``modelVersion``). Unique, so it is found again there."""
    return f"{run_id}/{round_id}#{policy_hash[:12]}"


def report_message(
    chain_id: int, council: str, number: int, metrics_hash: str, nodes: list[str], uri: str
) -> dict[str, Any]:
    """What a validator signs (ADR-026): the same digest as ``ReportCouncil.reportDigest``."""
    return {
        "types": {
            "EIP712Domain": _DOMAIN,
            "Report": [
                {"name": "roundId", "type": "uint256"},
                {"name": "metricsHash", "type": "bytes32"},
                {"name": "maliciousNodes", "type": "address[]"},
                {"name": "aggregatedModelCID", "type": "string"},
            ],
        },
        "primaryType": "Report",
        "domain": {
            "name": "DeLoRA-Shield",
            "version": "1",
            "chainId": chain_id,
            "verifyingContract": council,
        },
        "message": {
            "roundId": number,
            "metricsHash": bytes.fromhex(metrics_hash.removeprefix("0x")),
            "maliciousNodes": nodes,
            "aggregatedModelCID": uri,
        },
    }
