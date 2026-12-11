import os
import sys
import numpy as np
import pytest
from web3 import Web3

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from delora_engine.crypto_commitment import (
    compute_canonical_payload_hash,
    compute_context_bound_commitment,
    SERIALIZATION_VERSION,
)


def test_canonical_payload_serialization_and_hash():
    """Verifies deterministic float32 little-endian serialization and hashing."""
    r, d = 4, 16
    q_a = np.ones((r, d), dtype=np.float32) * 0.5
    q_b = np.ones((d, r), dtype=np.float32) * 1.5
    v_a = np.ones((r, d), dtype=np.float32) * -0.25
    v_b = np.ones((d, r), dtype=np.float32) * 2.0

    p_hash, flat_vec = compute_canonical_payload_hash(q_a, q_b, v_a, v_b)

    assert isinstance(p_hash, bytes)
    assert len(p_hash) == 32
    assert flat_vec.dtype == np.float32
    # 4 matrices each of size 4*16 = 64 elements -> total 256
    assert flat_vec.shape == (256,)

    # Verify deterministic reproducibility
    p_hash2, flat_vec2 = compute_canonical_payload_hash(q_a, q_b, v_a, v_b)
    assert p_hash == p_hash2
    assert np.array_equal(flat_vec, flat_vec2)


def test_canonical_payload_rejects_nan_and_inf():
    """Verifies that non-finite values (NaN/Inf) are strictly rejected."""
    q_a = np.zeros((4, 16), dtype=np.float32)
    q_b = np.zeros((16, 4), dtype=np.float32)
    v_a = np.zeros((4, 16), dtype=np.float32)
    v_b = np.zeros((16, 4), dtype=np.float32)

    # Inject NaN
    q_a_nan = q_a.copy()
    q_a_nan[0, 0] = np.nan
    with pytest.raises(ValueError, match="non-finite"):
        compute_canonical_payload_hash(q_a_nan, q_b, v_a, v_b)

    # Inject Inf
    v_b_inf = v_b.copy()
    v_b_inf[0, 0] = np.inf
    with pytest.raises(ValueError, match="non-finite"):
        compute_canonical_payload_hash(q_a, q_b, v_a, v_b_inf)


def test_context_bound_commitment_solidity_parity():
    """
    Verifies bit-for-bit parity with Solidity:
    keccak256(abi.encodePacked(clientAddress, roundId, modelVersion, canonicalPayloadHash, salt))
    """
    client_addr = "0x0000000000000000000000000000000000001001"
    round_id = 1
    model_version = "TinyLlama-1.1B-v1"
    payload_hash = bytes(Web3.keccak(text="canonical_float32_lora_bytes"))
    salt = bytes(Web3.keccak(text="secret_salt_1"))

    commitment = compute_context_bound_commitment(
        client_address=client_addr,
        round_id=round_id,
        model_version=model_version,
        canonical_payload_hash=payload_hash,
        salt=salt,
    )

    # Precomputed via Solidity abi.encodePacked and cast keccak
    expected_hex = "9e1c33f070d81439cee063b1a6e2fdf1ff7226cf5f32132564442e899bcb3eb3"
    assert commitment.hex() == expected_hex


def test_context_bound_commitment_binds_client_and_round():
    """Verifies that differing client addresses or round IDs produce distinct commitments."""
    addr1 = "0x1111111111111111111111111111111111111111"
    addr2 = "0x2222222222222222222222222222222222222222"
    p_hash = bytes(32)
    salt = bytes(32)

    c1 = compute_context_bound_commitment(addr1, 1, "v1", p_hash, salt)
    c2 = compute_context_bound_commitment(addr2, 1, "v1", p_hash, salt)
    c3 = compute_context_bound_commitment(addr1, 2, "v1", p_hash, salt)

    assert c1 != c2
    assert c1 != c3


def test_context_bound_commitment_validation_errors():
    """Verifies that invalid salt length or payload hash length raises ValueError."""
    addr = "0x1111111111111111111111111111111111111111"
    valid_32 = bytes(32)

    with pytest.raises(ValueError, match="canonical_payload_hash must be exactly 32 bytes"):
        compute_context_bound_commitment(addr, 1, "v1", b"too_short", valid_32)

    with pytest.raises(ValueError, match="salt must be exactly 32 bytes"):
        compute_context_bound_commitment(addr, 1, "v1", valid_32, b"too_short")
