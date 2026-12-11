"""
DeLoRA-Shield Tier 3: Deterministic Canonical Serialization & Keccak-256 Hasher
File: delora-engine/serialization.py

Enforces:
1. Strict layer order for self-attention projection weights:
   [q_proj.lora_A, q_proj.lora_B, v_proj.lora_A, v_proj.lora_B]
2. IEEE 754 Little-Endian Float32 encoding (<f4)
3. Cryptographic parity with Solidity abi.encodePacked and keccak256
"""

from typing import Dict, Any, Union
import numpy as np
from eth_abi.packed import encode_packed
from eth_utils import keccak
from web3 import Web3


CANONICAL_LAYER_ORDER = [
    "q_proj.lora_A.weight",
    "q_proj.lora_B.weight",
    "v_proj.lora_A.weight",
    "v_proj.lora_B.weight",
]


def canonicalize_adapter_tensors(tensors: Dict[str, np.ndarray]) -> np.ndarray:
    """
    Flattens and concatenates LoRA adapter tensors in deterministic lexicographical order,
    extracting exclusively self-attention projection layers (q_proj and v_proj)
    as Float32 Little-Endian (<f4) 1D vector.
    """
    # Filter for self-attention projection layers only
    filtered_keys = sorted([k for k in tensors.keys() if "q_proj" in k or "v_proj" in k])
    if not filtered_keys:
        raise ValueError("No q_proj or v_proj adapter tensors found in payload")

    flat_components = []
    for k in filtered_keys:
        arr = tensors[k]
        # Force Little-Endian Float32
        arr_f32 = np.ascontiguousarray(arr, dtype="<f4").flatten()
        flat_components.append(arr_f32)

    canonical_vector = np.concatenate(flat_components)
    return canonical_vector


def compute_payload_hash(vector: np.ndarray) -> str:
    """
    Computes 32-byte Keccak-256 hash over canonical Float32 Little-Endian byte buffer.
    Returns 0x-prefixed hex string.
    """
    byte_stream = np.ascontiguousarray(vector, dtype="<f4").tobytes()
    hash_bytes = keccak(byte_stream)
    return "0x" + hash_bytes.hex()


def compute_commitment_hash(
    client_address: str,
    round_id: int,
    model_version: str,
    payload_hash: Union[str, bytes],
    salt: Union[str, bytes],
) -> str:
    """
    Computes deterministic on-chain commitment hash matching Solidity:
        keccak256(abi.encodePacked(address, uint256, string, bytes32, bytes32))

    Args:
        client_address: 0x-prefixed Ethereum address
        round_id: Round sequence number
        model_version: Model identifier string
        payload_hash: 32-byte hash of canonical update payload
        salt: 32-byte randomness salt

    Returns:
        0x-prefixed 32-byte hex commitment hash
    """
    checksum_addr = Web3.to_checksum_address(client_address)

    # Format bytes32 inputs
    if isinstance(payload_hash, str):
        if payload_hash.startswith("0x"):
            p_bytes = bytes.fromhex(payload_hash[2:])
        else:
            p_bytes = bytes.fromhex(payload_hash)
    else:
        p_bytes = bytes(payload_hash)

    if isinstance(salt, str):
        if salt.startswith("0x"):
            s_bytes = bytes.fromhex(salt[2:])
        else:
            s_bytes = salt.encode("utf-8")
            s_bytes = s_bytes.ljust(32, b"\x00")[:32]
    else:
        s_bytes = bytes(salt).ljust(32, b"\x00")[:32]

    # Packed encoding matching Solidity abi.encodePacked
    packed_bytes = encode_packed(
        ["address", "uint256", "string", "bytes32", "bytes32"],
        [checksum_addr, round_id, model_version, p_bytes, s_bytes],
    )
    commit_bytes = keccak(packed_bytes)
    return "0x" + commit_bytes.hex()


def compute_reveal_hash(
    ipfs_cid: str,
    salt: Union[str, bytes],
    client_address: str,
    round_id: int,
) -> str:
    """
    Computes reveal commitment hash matching RoundCoordinator.sol:
        keccak256(abi.encodePacked(string ipfsCID, bytes32 salt, address participant, uint256 roundId))
    """
    checksum_addr = Web3.to_checksum_address(client_address)
    if isinstance(salt, str):
        if salt.startswith("0x"):
            s_bytes = bytes.fromhex(salt[2:])
        else:
            s_bytes = salt.encode("utf-8").ljust(32, b"\x00")[:32]
    else:
        s_bytes = bytes(salt).ljust(32, b"\x00")[:32]

    packed_bytes = encode_packed(
        ["string", "bytes32", "address", "uint256"],
        [ipfs_cid, s_bytes, checksum_addr, round_id],
    )
    return "0x" + keccak(packed_bytes).hex()
