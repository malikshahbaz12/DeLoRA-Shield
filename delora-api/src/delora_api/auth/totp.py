"""The second factor at sign-in (ADR-027): time-based codes of an authenticator app (RFC 6238).

The app and the server share a secret; every 30 seconds it gives another six digits. A code is
taken for its own half minute and the one before and after it, for clocks that differ, and only
once: whoever looks over a shoulder cannot use it again. Recovery codes, each good for one
sign-in, are kept as hashes only.

The secret has to be readable for the server, unlike a password. It is stored masked with a key
that is made from ``DELORA_SECRET_KEY``, so a copy of the database alone does not give it away.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import time
from urllib.parse import quote

STEP_S = 30
DIGITS = 6
WINDOW = 1
SECRET_BYTES = 20
RECOVERY_CODES = 10
ISSUER = "DeLoRA-Shield"
#: letters and digits that are not mistaken for each other
_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"


def new_secret() -> bytes:
    return secrets.token_bytes(SECRET_BYTES)


def shown(secret: bytes) -> str:
    """The secret as authenticator apps take it."""
    return base64.b32encode(secret).decode()


def uri(secret: bytes, username: str) -> str:
    label = quote(f"{ISSUER}:{username}", safe="")
    return (
        f"otpauth://totp/{label}?secret={shown(secret)}&issuer={quote(ISSUER)}"
        f"&algorithm=SHA1&digits={DIGITS}&period={STEP_S}"
    )


def code_at(secret: bytes, step: int) -> str:
    digest = hmac.new(secret, step.to_bytes(8, "big"), hashlib.sha1).digest()
    at = digest[-1] & 0x0F
    number = int.from_bytes(digest[at : at + 4], "big") & 0x7FFFFFFF
    return str(number % 10**DIGITS).zfill(DIGITS)


def accepted_step(
    secret: bytes, code: str, last_step: int | None, now: float | None = None
) -> int | None:
    """The time step a code belongs to, or None when it is wrong, too old or used already."""
    step = int((time.time() if now is None else now) // STEP_S)
    found = None
    for s in range(step - WINDOW, step + WINDOW + 1):
        same = hmac.compare_digest(code_at(secret, s).encode(), code.encode())
        if same and (last_step is None or s > last_step):
            found = s
    return found


# ---------------------------------------------------------------- at rest


def _mask(key: bytes, user_id: str, nonce: bytes) -> bytes:
    label = b"delora/totp/1|" + user_id.encode() + b"|" + nonce
    return hmac.new(key, label, hashlib.sha256).digest()[:SECRET_BYTES]


def seal(secret: bytes, key: bytes, user_id: str) -> str:
    nonce = secrets.token_bytes(16)
    masked = bytes(a ^ b for a, b in zip(secret, _mask(key, user_id, nonce), strict=True))
    return (nonce + masked).hex()


def unseal(sealed: str, key: bytes, user_id: str) -> bytes:
    raw = bytes.fromhex(sealed)
    nonce, masked = raw[:16], raw[16:]
    return bytes(a ^ b for a, b in zip(masked, _mask(key, user_id, nonce), strict=True))


# ---------------------------------------------------------------- recovery codes


def tidy(code: str) -> str:
    """What was typed, without the spaces and dashes that only help to read it."""
    return "".join(code.split()).replace("-", "").lower()


def new_recovery_codes() -> list[str]:
    def one() -> str:
        text = "".join(secrets.choice(_ALPHABET) for _ in range(12))
        return "-".join((text[:4], text[4:8], text[8:]))

    return [one() for _ in range(RECOVERY_CODES)]


def recovery_hash(code: str, key: bytes, user_id: str) -> str:
    """59 random bits need no slow hash; the server's key keeps a stolen table useless."""
    label = f"delora/recovery/1|{user_id}|{tidy(code)}".encode()
    return hmac.new(key, label, hashlib.sha256).hexdigest()
