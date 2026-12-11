import struct
from typing import Dict, Tuple
import numpy as np
from web3 import Web3


SERIALIZATION_VERSION = "DELORA_CANON_V1"


def compute_canonical_payload_hash(
    q_proj_a: np.ndarray,
    q_proj_b: np.ndarray,
    v_proj_a: np.ndarray,
    v_proj_b: np.ndarray,
) -> Tuple[bytes, np.ndarray]:
    """
    Improvement 1 (Python Side): Enforces deterministic tensor ordering (q_proj, v_proj),
    shapes, float32 dtype, and Little-Endian ('<f4') byte serialization so Python and
    Solidity never experience hash mismatches.
    Returns:
      - 32-byte canonicalPayloadHash (bytes)
      - flattened canonical 1D float32 vector
    """
    tensors: Dict[str, np.ndarray] = {
        "q_proj.A": np.asarray(q_proj_a, dtype="<f4"),
        "q_proj.B": np.asarray(q_proj_b, dtype="<f4"),
        "v_proj.A": np.asarray(v_proj_a, dtype="<f4"),
        "v_proj.B": np.asarray(v_proj_b, dtype="<f4"),
    }

    byte_chunks = [SERIALIZATION_VERSION.encode("utf-8")]
    flat_parts = []

    # Lexicographical sort by canonical key name
    for key in sorted(tensors.keys()):
        arr = np.ascontiguousarray(tensors[key], dtype="<f4")
        if arr.ndim != 2 or not np.all(np.isfinite(arr)):
            raise ValueError(f"Invalid or non-finite tensor for key {key}")
        header = f"|{key}:{arr.shape[0]}x{arr.shape[1]}:f32le|".encode("utf-8")
        byte_chunks.append(header)
        byte_chunks.append(arr.tobytes(order="C"))
        flat_parts.append(arr.ravel())

    raw_payload = b"".join(byte_chunks)
    payload_hash = bytes(Web3.keccak(raw_payload))
    flat_vector = np.concatenate(flat_parts).astype(np.float32)
    return payload_hash, flat_vector


def compute_context_bound_commitment(
    client_address: str,
    round_id: int,
    model_version: str,
    canonical_payload_hash: bytes,
    salt: bytes,
) -> bytes:
    """
    Computes the exact equivalent of Solidity's:
    keccak256(abi.encodePacked(clientAddress, roundId, modelVersion, canonicalPayloadHash, salt))
    """
    if len(canonical_payload_hash) != 32:
        raise ValueError("canonical_payload_hash must be exactly 32 bytes.")
    if len(salt) != 32:
        raise ValueError("salt must be exactly 32 bytes.")

    checksum_addr = Web3.to_checksum_address(client_address)
    return bytes(
        Web3.solidity_keccak(
            ["address", "uint256", "string", "bytes32", "bytes32"],
            [checksum_addr, int(round_id), str(model_version), canonical_payload_hash, salt],
        )
    )
