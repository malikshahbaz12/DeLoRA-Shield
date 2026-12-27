"""Password hashing and policy (I-33, ASVS 2.1 and 2.4).

Hashes are argon2id with argon2-cffi's defaults (RFC 9106 low-memory profile: t=3, m=64 MiB,
p=4). The policy is NIST SP 800-63B style: at least 12 characters, at most 128, not the username,
and not in the bundled list of breached passwords. There are no composition rules.
"""

from __future__ import annotations

import functools
import gzip
from importlib import resources

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from delora_api.cores import all_cores

MIN_LENGTH = 12
MAX_LENGTH = 128

_hasher = PasswordHasher()
#: verified against when the username does not exist, so both paths cost one argon2 verify
_DUMMY_HASH = _hasher.hash("delora-shield timing equaliser")


def hash_password(password: str) -> str:
    with all_cores():
        return _hasher.hash(password)


def verify_password(stored_hash: str | None, password: str) -> bool:
    """True when ``password`` matches; a missing hash still costs one verification."""
    try:
        with all_cores():
            return _hasher.verify(stored_hash or _DUMMY_HASH, password) and stored_hash is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(stored_hash: str) -> bool:
    return _hasher.check_needs_rehash(stored_hash)


@functools.cache
def _breached() -> frozenset[str]:
    data = resources.files("delora_api.auth").joinpath("breached_passwords.txt.gz").read_bytes()
    return frozenset(gzip.decompress(data).decode("utf-8").splitlines())


def breached_count() -> int:
    return len(_breached())


def policy_problems(password: str, username: str | None = None) -> list[str]:
    """Why ``password`` is not acceptable (empty when it is)."""
    problems = []
    if len(password) < MIN_LENGTH:
        problems.append(f"shorter than {MIN_LENGTH} characters")
    if len(password) > MAX_LENGTH:
        problems.append(f"longer than {MAX_LENGTH} characters")
    if username and password.lower() == username.lower():
        problems.append("the same as the username")
    if password.lower() in _breached():
        problems.append("found in a list of passwords from data breaches")
    return problems
