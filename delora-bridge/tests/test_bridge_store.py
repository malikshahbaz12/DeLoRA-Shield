"""P5-16: files on IPFS with Pinata. The answers are those of Pinata's documentation
(https://docs.pinata.cloud/api-reference/endpoint/upload-a-file); no test sends anything."""

from __future__ import annotations

import hashlib
import io
from pathlib import Path
from typing import Any

import pytest
import requests
from sqlalchemy import select

from delora_api.db import Database
from delora_api.db.models import ChainFile
from delora_bridge import store as store_module
from delora_bridge.settings import BridgeSettings, ConfigError
from delora_bridge.store import (
    PINATA_UPLOAD,
    Library,
    LocalStore,
    PinataStore,
    StoreError,
    make_store,
    raw_cid,
)

KEY = "a.pinata.key"


class Pinata:
    """Stands in for ``requests.Session``: gives the answers it was told and keeps what was asked."""

    def __init__(self, cid: str | None = None, status: int = 200, content: bytes = b"") -> None:
        self.cid, self.status, self.content = cid, status, content
        self.asked: list[tuple[str, dict[str, Any]]] = []

    def post(self, url: str, **kw: Any) -> Any:
        self.asked.append((url, kw))
        data = kw["files"]["file"][1]
        return _Answer(
            self.status,
            {
                "data": {
                    "id": "0195f815-5c5e-716d-9240-d3ae380e2002",
                    "name": kw["data"]["name"],
                    "cid": self.cid or raw_cid(hashlib.sha256(data).hexdigest()),
                    "size": len(data),
                    "mime_type": "application/octet-stream",
                    "network": "public",
                    "created_at": "2026-12-24T17:56:39.561Z",
                }
            },
        )

    def get(self, url: str, **kw: Any) -> Any:
        self.asked.append((url, kw))
        return _Answer(self.status, content=self.content)


class _Answer:
    def __init__(self, status: int, body: Any = None, content: bytes = b"") -> None:
        self.status_code, self._body, self._content = status, body, content

    def json(self) -> Any:
        return self._body

    def iter_content(self, size: int) -> Any:
        return (self._content[i : i + size] for i in range(0, len(self._content), size))

    def __enter__(self) -> _Answer:
        return self

    def __exit__(self, *_: object) -> None:
        return None


@pytest.fixture
def adapter(run: str, api: Any) -> tuple[Path, str]:
    """A real update of the generated run, and its hash."""
    file = api.runs_root() / "lab/rehearsal/round-000/updates/client-00.safetensors"
    return file, hashlib.sha256(file.read_bytes()).hexdigest()


def _store(session: Pinata, gateway: str = "https://gateway.pinata.cloud/") -> PinataStore:
    return PinataStore(KEY, gateway, session)  # type: ignore[arg-type]


# ---------------------------------------------------------------- publishing


def test_an_update_is_uploaded_under_its_hash_and_nothing_else(adapter: tuple[Path, str]) -> None:
    file, sha = adapter
    pinata = Pinata()
    assert _store(pinata).publish(file, sha) == f"ipfs://{raw_cid(sha)}"
    ((url, sent),) = pinata.asked
    assert url == PINATA_UPLOAD
    assert sent["headers"] == {"Authorization": f"Bearer {KEY}"}
    assert sent["data"] == {"network": "public", "name": f"{sha}.safetensors", "cid_version": "v1"}
    name, data, _kind = sent["files"]["file"]
    assert name == f"{sha}.safetensors" and data == file.read_bytes()
    assert "client-00" not in str(sent["data"]) + name  # nobody is named (NFR-2)


def test_the_address_of_a_small_file_is_its_hash() -> None:
    """The address of the empty file, which every IPFS program gives."""
    empty = hashlib.sha256(b"").hexdigest()
    assert raw_cid(empty) == "bafkreihdwdcefgh4dqkjv67uzcmw7ojee6xedzdetojuzjevtenxquvyku"


def test_another_file_than_the_judged_one_is_not_published(adapter: tuple[Path, str]) -> None:
    file, _ = adapter
    pinata = Pinata()
    with pytest.raises(StoreError, match="no longer the file that was judged"):
        _store(pinata).publish(file, "00" * 32)
    assert pinata.asked == []


def test_only_adapters_are_published(tmp_path: Path) -> None:
    pinata = Pinata()
    data = tmp_path / "training.csv"
    data.write_text("a private sentence")
    renamed = tmp_path / "renamed.safetensors"
    renamed.write_text("a private sentence")
    for file in (data, renamed):
        with pytest.raises(StoreError):
            _store(pinata).publish(file, hashlib.sha256(file.read_bytes()).hexdigest())
    assert pinata.asked == []


@pytest.mark.parametrize(
    ("pinata", "why"),
    [
        (Pinata(status=401), "HTTP 401"),
        (Pinata(cid="not-an-address"), "no valid address"),
        (Pinata(cid=raw_cid("ab" * 32)), "another file"),
    ],
)
def test_a_wrong_answer_is_refused(adapter: tuple[Path, str], pinata: Pinata, why: str) -> None:
    with pytest.raises(StoreError, match=why) as refused:
        _store(pinata).publish(*adapter)
    assert KEY not in str(refused.value)


# ---------------------------------------------------------------- fetching


def test_a_file_is_taken_back_only_with_the_hash_that_was_committed() -> None:
    sha = hashlib.sha256(b"an update").hexdigest()
    uri = f"ipfs://{raw_cid(sha)}"
    honest = Pinata(content=b"an update")
    assert _store(honest).fetch(uri, sha) == b"an update"
    assert honest.asked[0][0] == f"https://gateway.pinata.cloud/ipfs/{raw_cid(sha)}"
    assert "headers" not in honest.asked[0][1]  # the gateway does not get the key
    with pytest.raises(StoreError, match="does not have the hash"):
        _store(Pinata(content=b"another one")).fetch(uri, sha)


def test_a_file_without_an_end_is_not_read(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(store_module, "MAX_BYTES", 10)
    sha = hashlib.sha256(b"x" * 11).hexdigest()
    with pytest.raises(StoreError, match="larger than"):
        _store(Pinata(content=b"x" * 11)).fetch(f"ipfs://{raw_cid(sha)}", sha)


@pytest.mark.parametrize("uri", ["sha256:12", "ipfs://../../etc/passwd", "https://example.com/x"])
def test_only_addresses_on_ipfs_are_asked_for(uri: str) -> None:
    pinata = Pinata()
    with pytest.raises(StoreError, match="not an address on IPFS"):
        _store(pinata).fetch(uri, "00" * 32)
    assert pinata.asked == []


# ---------------------------------------------------------------- the library


def test_a_file_is_uploaded_once(db: Database, adapter: tuple[Path, str]) -> None:
    pinata = Pinata()
    first = Library(db, _store(pinata)).address(*adapter)
    assert Library(db, _store(pinata)).address(*adapter) == first and len(pinata.asked) == 1
    with db.session() as s:
        (row,) = s.scalars(select(ChainFile))
    assert (row.uri, row.store, row.size_bytes) == (first, "pinata", adapter[0].stat().st_size)


def test_a_failed_upload_costs_no_client_its_reveal(
    db: Database, adapter: tuple[Path, str], logged: io.StringIO
) -> None:
    """The hash alone is the address then, and the file is tried again another time."""
    file, sha = adapter
    down = Pinata(status=503)
    assert Library(db, _store(down)).address(file, sha) == f"sha256:{sha}"
    assert "file not published" in logged.getvalue() and KEY not in logged.getvalue()
    assert Library(db, _store(Pinata())).address(file, sha) == f"ipfs://{raw_cid(sha)}"


def test_a_silent_pinata_is_a_failed_upload(db: Database, adapter: tuple[Path, str]) -> None:
    pinata = Pinata()

    def silent(*_: Any, **__: Any) -> Any:
        raise requests.ConnectionError(f"with the key {KEY} in it")

    pinata.post = silent  # type: ignore[method-assign]
    assert Library(db, _store(pinata)).address(*adapter) == f"sha256:{adapter[1]}"
    with pytest.raises(StoreError) as refused:
        _store(pinata).publish(*adapter)
    assert KEY not in str(refused.value)


def test_the_local_store_publishes_nothing(db: Database, adapter: tuple[Path, str]) -> None:
    store = make_store(BridgeSettings())
    assert isinstance(store, LocalStore)
    assert Library(db, store).address(*adapter) == f"sha256:{adapter[1]}"
    with db.session() as s:
        assert s.scalars(select(ChainFile)).all() == []
    with pytest.raises(StoreError, match="was not published"):
        store.fetch("sha256:12", "12")


def test_pinata_needs_its_key() -> None:
    with pytest.raises(ConfigError, match="PINATA_JWT"):
        make_store(BridgeSettings(STORE="pinata"))
    assert isinstance(make_store(BridgeSettings(STORE="pinata", PINATA_JWT=KEY)), PinataStore)
