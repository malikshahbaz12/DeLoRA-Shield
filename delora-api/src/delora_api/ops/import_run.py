"""Import a run produced on another machine (P1-09, ADR-018 decision 6, ADR-004).

A GPU host (the lab PC or Colab) packs a finished run folder with ``scripts/lab_pc/pack_bundle.sh``
into a zip. ``delora-admin import-run BUNDLE.zip`` puts it under RUNS_DIR so the console shows it
as a **replay** of a completed run, never as a live one.

Bundle layout (exactly one top-level folder, named after the run)::

    <run>/bundle.json          {"schema": 1, "run": "<run>", "created_utc": ..., "host": {...},
                                "files": {"<relative path>": "<sha256>", ...}}
    <run>/manifest.json        the run manifest (delora_lab.federated)
    <run>/round-NNN/...        round folders as the simulator and firewall write them
    <run>/_labels/...          ground truth, read only by evaluation code (ADR-006)

Checks, all before anything appears in RUNS_DIR:

* every member: a relative path without ``..``, backslashes, drive letters or empty segments,
  inside the single top folder; a regular file or directory (symbolic links, hard links,
  devices and FIFOs are refused by their mode bits); an extension in :data:`ALLOWED_SUFFIXES`;
* limits on member count, bytes per file, total bytes and compression ratio (zip bombs), with
  the bytes really written counted again during extraction;
* ``bundle.json`` lists exactly the other members, each with a sha256 that matches;
* every ``.safetensors`` file has a well-formed header (no pickles: ADR-004);
* ``manifest.json`` and every round ``manifest.json`` parse as JSON objects.

Extraction goes to a hidden staging folder inside RUNS_DIR and is moved into place with one
rename. The run folder gets ``import.json`` (``source: imported`` and the bundle hash). Importing
the same bundle again changes nothing; a different bundle for an existing run name is refused, and
so is a name that would get the id of another run (``run-r0.2`` beside ``run-r0_2``).
"""

from __future__ import annotations

import hashlib
import io
import json
import shutil
import stat
import struct
import time
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import IO, Any, BinaryIO

from delora_api.index import ROUND_RE, RUN_NAME_RE, run_id, scan
from delora_api.settings import Settings

ALLOWED_SUFFIXES = frozenset({".json", ".jsonl", ".csv", ".md", ".txt", ".png", ".safetensors"})
BUNDLE_FILE = "bundle.json"
IMPORT_FILE = "import.json"
MAX_RATIO = 200  # uncompressed / compressed, checked for members above RATIO_MIN_BYTES
RATIO_MIN_BYTES = 1024**2
SAFETENSORS_DTYPES = frozenset(
    {"F64", "F32", "F16", "BF16", "I64", "I32", "I16", "I8", "U8", "BOOL"}
)
_CHUNK = 1024**2


def utc_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class BundleError(Exception):
    """The bundle is refused; the message says why. Nothing was written to RUNS_DIR."""


@dataclass(frozen=True)
class ImportResult:
    run: str
    path: Path
    files: int
    bytes: int
    bundle_sha256: str
    unchanged: bool


def _sha256(fh: BinaryIO) -> str:
    h = hashlib.sha256()
    for chunk in iter(lambda: fh.read(_CHUNK), b""):
        h.update(chunk)
    return h.hexdigest()


def _member_kind(info: zipfile.ZipInfo) -> str:
    """'dir', 'file' or the refused kind, from the Unix mode in external_attr."""
    mode = info.external_attr >> 16
    if stat.S_IFMT(mode) == 0:  # no file-type bits (Windows tools, plain permissions): the name
        return "dir" if info.is_dir() else "file"
    if stat.S_ISDIR(mode):
        return "dir"
    if stat.S_ISREG(mode):
        return "file"
    if stat.S_ISLNK(mode):
        return "symbolic link"
    return "special file"


def _safe_parts(name: str) -> tuple[str, ...]:
    if "\\" in name or name.startswith("/") or ":" in name.split("/", 1)[0]:
        raise BundleError(f"unsafe path in bundle: {name[:200]!r}")
    parts = PurePosixPath(name).parts
    if not parts or any(p in ("", ".", "..") for p in parts):
        raise BundleError(f"unsafe path in bundle: {name[:200]!r}")
    return parts


def check_safetensors(data: bytes | BinaryIO, size: int) -> None:
    """Refuse anything that is not a plain safetensors file (header JSON + raw tensor bytes)."""
    fh: BinaryIO = io.BytesIO(data) if isinstance(data, bytes) else data
    head = fh.read(8)
    if len(head) != 8:
        raise BundleError("safetensors file too short")
    (n,) = struct.unpack("<Q", head)
    if n < 2 or n > 100 * 1024**2 or 8 + n > size:
        raise BundleError("safetensors header length is out of range")
    try:
        header = json.loads(fh.read(n).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BundleError("safetensors header is not JSON") from exc
    if not isinstance(header, dict):
        raise BundleError("safetensors header is not an object")
    data_len = size - 8 - n
    for key, t in header.items():
        if key == "__metadata__":
            if not isinstance(t, dict) or not all(isinstance(v, str) for v in t.values()):
                raise BundleError("safetensors metadata must map strings to strings")
            continue
        if not isinstance(t, dict) or t.get("dtype") not in SAFETENSORS_DTYPES:
            raise BundleError(f"safetensors tensor {str(key)[:80]!r} has an unsupported dtype")
        off = t.get("data_offsets")
        if (
            not isinstance(off, list)
            or len(off) != 2
            or not all(isinstance(o, int) for o in off)
            or not 0 <= off[0] <= off[1] <= data_len
        ):
            raise BundleError(f"safetensors tensor {str(key)[:80]!r} has bad offsets")


def _validate(zf: zipfile.ZipFile, settings: Settings) -> tuple[str, dict[str, zipfile.ZipInfo]]:
    """Check names, kinds, sizes and the bundle listing; return (run, {relpath: info})."""
    infos = zf.infolist()
    if len(infos) > settings.IMPORT_MAX_FILES:
        raise BundleError(
            f"bundle has {len(infos)} members; the limit is {settings.IMPORT_MAX_FILES}"
        )
    tops: set[str] = set()
    files: dict[str, zipfile.ZipInfo] = {}
    total = 0
    for info in infos:
        parts = _safe_parts(info.filename)
        tops.add(parts[0])
        kind = _member_kind(info)
        if kind == "dir":
            continue
        if kind != "file":
            raise BundleError(f"{kind} in bundle: {info.filename[:200]!r}")
        if len(parts) < 2:
            raise BundleError(f"file outside the run folder: {info.filename[:200]!r}")
        rel = "/".join(parts[1:])
        if PurePosixPath(rel).suffix.lower() not in ALLOWED_SUFFIXES:
            raise BundleError(f"file type not allowed: {rel[:200]!r}")
        if rel in files:
            raise BundleError(f"duplicate member: {rel[:200]!r}")
        if info.file_size > settings.IMPORT_MAX_FILE_BYTES:
            raise BundleError(
                f"{rel[:200]!r} is larger than {settings.IMPORT_MAX_FILE_BYTES} bytes"
            )
        if info.file_size > RATIO_MIN_BYTES and info.file_size > MAX_RATIO * max(
            info.compress_size, 1
        ):
            raise BundleError(f"{rel[:200]!r} has a suspicious compression ratio")
        total += info.file_size
        files[rel] = info
    if total > settings.IMPORT_MAX_BYTES:
        raise BundleError(
            f"bundle expands to {total} bytes; the limit is {settings.IMPORT_MAX_BYTES}"
        )
    if len(tops) != 1:
        raise BundleError("a bundle must hold exactly one top-level run folder")
    run = tops.pop()
    if not RUN_NAME_RE.fullmatch(run):
        raise BundleError(
            f"run folder name {run[:80]!r} is not allowed: use at most 64 letters, digits,"
            " '.', '_' and '-'"
        )
    if BUNDLE_FILE not in files:
        raise BundleError(f"{run}/{BUNDLE_FILE} is missing")
    return run, files


def _listing(zf: zipfile.ZipFile, run: str, files: dict[str, zipfile.ZipInfo]) -> dict[str, Any]:
    try:
        meta = json.loads(zf.read(files[BUNDLE_FILE]).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BundleError(f"{BUNDLE_FILE} is not JSON") from exc
    if not isinstance(meta, dict) or meta.get("schema") != 1 or meta.get("run") != run:
        raise BundleError(f"{BUNDLE_FILE} must have schema 1 and run {run!r}")
    listed = meta.get("files")
    if not isinstance(listed, dict):
        raise BundleError(f"{BUNDLE_FILE} has no files map")
    present = set(files) - {BUNDLE_FILE}
    if set(listed) != present:
        missing = sorted(set(listed) - present)[:3]
        extra = sorted(present - set(listed))[:3]
        raise BundleError(
            f"{BUNDLE_FILE} does not match the bundle (missing {missing}, unlisted {extra})"
        )
    if "manifest.json" not in present:
        raise BundleError(f"{run}/manifest.json is missing")
    if not any(ROUND_RE.match(p.split("/", 1)[0]) for p in present):
        raise BundleError("the bundle holds no round folder")
    return meta


class _Counted:
    """Reads from a zip member, refusing more bytes than its header declared."""

    def __init__(self, fh: IO[bytes], limit: int) -> None:
        self.fh, self.limit, self.n = fh, limit, 0

    def read(self, k: int = -1) -> bytes:
        b = self.fh.read(k)
        self.n += len(b)
        if self.n > self.limit:
            raise BundleError("a member is larger than its header says")
        return b


def import_bundle(bundle: Path, settings: Settings) -> ImportResult:
    """Validate and install ``bundle``; raise :class:`BundleError` and leave RUNS_DIR unchanged
    on any problem."""
    root = settings.runs_root()
    root.mkdir(parents=True, exist_ok=True)
    if bundle.is_symlink() or not bundle.is_file():
        raise BundleError(f"{bundle} is not a regular file")
    with bundle.open("rb") as fh:
        bundle_sha = _sha256(fh)
    try:
        zf = zipfile.ZipFile(bundle)
    except zipfile.BadZipFile as exc:
        raise BundleError("not a zip file") from exc
    with zf:
        run, files = _validate(zf, settings)
        meta = _listing(zf, run, files)
        dest = root / run
        if dest.exists() or dest.is_symlink():
            prior = dest / IMPORT_FILE
            if prior.is_file() and json.loads(prior.read_text()).get("bundle_sha256") == bundle_sha:
                return ImportResult(run, dest, len(files), 0, bundle_sha, unchanged=True)
            raise BundleError(f"a run named {run!r} already exists and was not made by this bundle")
        twin = scan(root).get(run_id(run))
        if twin is not None:
            raise BundleError(f"{run!r} would get the same run id as {twin.path.name!r}: {twin.id}")
        stage = root / f".import-{uuid.uuid4().hex}"
        stage.mkdir()
        try:
            written = 0
            for rel, info in sorted(files.items()):
                target = stage.joinpath(*rel.split("/"))
                if not target.resolve().is_relative_to(stage.resolve()):
                    raise BundleError(f"unsafe path in bundle: {rel[:200]!r}")
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info) as src, target.open("xb") as dst:
                    counted = _Counted(src, info.file_size)
                    while chunk := counted.read(_CHUNK):
                        dst.write(chunk)
                    written += counted.n
                if rel == BUNDLE_FILE:
                    continue
                with target.open("rb") as fh:
                    if _sha256(fh) != meta["files"][rel]:
                        raise BundleError(f"sha256 of {rel[:200]!r} does not match {BUNDLE_FILE}")
                if rel.endswith(".safetensors"):
                    with target.open("rb") as fh:
                        check_safetensors(fh, target.stat().st_size)
                if rel == "manifest.json" or rel.endswith("/manifest.json"):
                    try:
                        ok = isinstance(json.loads(target.read_text(encoding="utf-8")), dict)
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        ok = False
                    if not ok:
                        raise BundleError(f"{rel[:200]!r} is not a JSON object")
            (stage / IMPORT_FILE).write_text(
                json.dumps(
                    {
                        "source": "imported",
                        "bundle": bundle.name,
                        "bundle_sha256": bundle_sha,
                        "imported_utc": utc_now(),
                        "bundle_created_utc": meta.get("created_utc"),
                        "host": meta.get("host"),
                    },
                    indent=1,
                )
                + "\n",
                encoding="utf-8",
            )
            stage.rename(dest)
        except BaseException:
            shutil.rmtree(stage, ignore_errors=True)
            raise
    return ImportResult(run, dest, len(files), written, bundle_sha, unchanged=False)


def read_import(run_dir: Path, *, variant: bool = False) -> dict[str, Any] | None:
    """The ``import.json`` of an imported run (for a sweep variant: of its experiment folder)."""
    for p in (run_dir / IMPORT_FILE, *([run_dir.parent / IMPORT_FILE] if variant else [])):
        if p.is_file() and not p.is_symlink():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                return None
            return data if isinstance(data, dict) and data.get("source") == "imported" else None
    return None
