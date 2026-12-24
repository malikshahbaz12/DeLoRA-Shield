"""Where a revealed update or a merged adapter can be fetched (P5-16, FR-11).

* ``local`` (default): nowhere. The address is ``sha256:<hash>``; the file stays in RUNS_DIR.
* ``pinata``: the file is put on public IPFS with Pinata, which the proposal names, and the address
  is ``ipfs://<CID>``. Only adapters go there, never training data (NFR-2), under a name that is
  their hash: no client and no run is named.

Either way the committed hash is what counts. A file that is read back must have it.
"""

from __future__ import annotations

import base64
import re
from pathlib import Path
from typing import Protocol

import requests
from sqlalchemy.exc import IntegrityError

from delora_api.db import Database
from delora_api.db.models import ChainFile
from delora_bridge.settings import BridgeSettings, read_secret
from delora_common.artifacts import read_metadata
from delora_common.hashing import sha256_bytes
from delora_common.logging_utils import get_logger

log = get_logger("bridge.store")

#: https://docs.pinata.cloud/api-reference/endpoint/upload-a-file
PINATA_UPLOAD = "https://uploads.pinata.cloud/v3/files"
TIMEOUT_S = 60.0
#: An adapter has a few MB. More is a mistake, and a free account holds 1 GB in all.
MAX_BYTES = 100 * 1024**2
_CID = re.compile(r"b[a-z2-7]{58,}|Qm[1-9A-HJ-NP-Za-km-z]{44}")


class StoreError(RuntimeError):
    """A file could not be published or fetched. The message never holds the key."""


class Store(Protocol):
    name: str

    def publish(self, file: Path, sha256: str) -> str:
        """Make the file available and return its address."""

    def fetch(self, uri: str, sha256: str) -> bytes:
        """The file behind an address, only if it has the hash."""


def local_address(sha256: str) -> str:
    return f"sha256:{sha256}"


def raw_cid(sha256: str) -> str:
    """The IPFS address of a file that fits into one block (256 KiB): it is the file's hash."""
    multihash = bytes([0x01, 0x55, 0x12, 0x20]) + bytes.fromhex(sha256)
    return "b" + base64.b32encode(multihash).decode().lower().rstrip("=")


class LocalStore:
    name = "local"

    def publish(self, file: Path, sha256: str) -> str:
        return local_address(sha256)

    def fetch(self, uri: str, sha256: str) -> bytes:
        raise StoreError("the file was not published; it is in the run's folder only")


class PinataStore:
    name = "pinata"

    def __init__(self, key: str, gateway: str, session: requests.Session | None = None) -> None:
        self._key = key
        self.gateway = gateway.rstrip("/")
        self.session = session or requests.Session()

    def publish(self, file: Path, sha256: str) -> str:
        if file.suffix != ".safetensors":
            raise StoreError(f"{file.name}: only adapters are published")
        try:
            if file.stat().st_size > MAX_BYTES:
                raise StoreError(f"{file.name} is larger than {MAX_BYTES // 1024**2} MB")
            read_metadata(file)  # an adapter of ours, not another file with that ending
            data = file.read_bytes()
        except (OSError, ValueError) as exc:
            raise StoreError(f"{file.name} is not an adapter ({type(exc).__name__})") from None
        if sha256_bytes(data) != sha256:
            raise StoreError(f"{file.name} is no longer the file that was judged")
        name = f"{sha256}.safetensors"
        try:
            answer = self.session.post(
                PINATA_UPLOAD,
                headers={"Authorization": f"Bearer {self._key}"},
                data={"network": "public", "name": name, "cid_version": "v1"},
                files={"file": (name, data, "application/octet-stream")},
                timeout=TIMEOUT_S,
            )
        except requests.RequestException as exc:
            raise StoreError(f"Pinata does not answer ({type(exc).__name__})") from None
        if answer.status_code != 200:
            raise StoreError(f"Pinata refused the file (HTTP {answer.status_code})")
        try:
            cid = str(answer.json()["data"]["cid"])
        except (ValueError, KeyError, TypeError):
            raise StoreError("Pinata's answer holds no address") from None
        if not _CID.fullmatch(cid):
            raise StoreError("Pinata's answer holds no valid address")
        if cid.startswith("bafkrei") and cid != raw_cid(sha256):
            raise StoreError("Pinata stored another file than the one that was sent")
        return f"ipfs://{cid}"

    def fetch(self, uri: str, sha256: str) -> bytes:
        cid = uri.removeprefix("ipfs://")
        if not _CID.fullmatch(cid):
            raise StoreError(f"{uri} is not an address on IPFS")
        try:
            with self.session.get(
                f"{self.gateway}/ipfs/{cid}", timeout=TIMEOUT_S, stream=True
            ) as answer:
                if answer.status_code != 200:
                    raise StoreError(f"the gateway has no {uri} (HTTP {answer.status_code})")
                data = b""
                for part in answer.iter_content(1024**2):
                    data += part
                    if len(data) > MAX_BYTES:
                        raise StoreError(f"{uri} is larger than {MAX_BYTES // 1024**2} MB")
        except requests.RequestException as exc:
            raise StoreError(f"the gateway does not answer ({type(exc).__name__})") from None
        if sha256_bytes(data) != sha256:
            raise StoreError(f"{uri} does not have the hash that was committed")
        return data


def make_store(s: BridgeSettings) -> Store:
    if s.STORE == "local":
        return LocalStore()
    return PinataStore(read_secret(s.PINATA_JWT, s.PINATA_JWT_FILE, "PINATA_JWT"), s.PINATA_GATEWAY)


class Library:
    """The store with a memory (``chain_files``): a file is uploaded once."""

    def __init__(self, db: Database, store: Store) -> None:
        self.db = db
        self.store = store

    def address(self, file: Path, sha256: str) -> str:
        """The address of a file for the chain. A failed upload must not cost a client its reveal,
        so then the hash alone is the address."""
        with self.db.session() as s:
            known = s.get(ChainFile, (sha256, self.store.name))
        if known is not None:
            return known.uri
        try:
            uri = self.store.publish(file, sha256)
        except StoreError as exc:
            log.warning("file not published", extra={"sha256": sha256, "error": str(exc)})
            return local_address(sha256)
        if self.store.name != "local":
            try:
                with self.db.session() as s:
                    s.add(
                        ChainFile(
                            sha256=sha256,
                            store=self.store.name,
                            uri=uri,
                            size_bytes=file.stat().st_size,
                        )
                    )
            except IntegrityError:
                pass  # another process wrote the same line
        return uri
