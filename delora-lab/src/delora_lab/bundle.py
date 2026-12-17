"""Pack a finished run folder into an import bundle (P1-09, P1-12).

    python -m delora_lab.bundle RUN_DIR [--out BUNDLE.zip] [--host-info JSON]

The zip holds one top-level folder named after the run, every file of the run, and
``bundle.json`` listing the sha256 of each file; ``delora-admin import-run`` checks all of it
(see ``delora_api.ops.import_run``). Only the file types the importer accepts are packed; any
other file makes packing fail, so nothing is dropped silently. Hidden files, ``*.tmp`` and
``__pycache__`` are skipped. Members are written in sorted order with a fixed timestamp, so the
same run gives the same bundle bytes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
import zipfile
from pathlib import Path
from typing import Any

ALLOWED_SUFFIXES = frozenset({".json", ".jsonl", ".csv", ".md", ".txt", ".png", ".safetensors"})
FIXED_TIME = (2020, 1, 1, 0, 0, 0)
_CHUNK = 1024**2


class PackError(Exception):
    """The run folder cannot be packed as it is; the message says what to change."""


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(_CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


def run_files(run_dir: Path) -> list[Path]:
    """Files to pack, relative to ``run_dir``, sorted."""
    out: list[Path] = []
    for p in sorted(run_dir.rglob("*")):
        rel = p.relative_to(run_dir)
        if any(part.startswith(".") or part == "__pycache__" for part in rel.parts):
            continue
        if p.is_symlink():
            raise PackError(f"symbolic link in the run folder: {rel}")
        if not p.is_file() or p.suffix == ".tmp" or rel.as_posix() == "bundle.json":
            continue
        if p.suffix.lower() not in ALLOWED_SUFFIXES:
            raise PackError(f"file type the importer refuses: {rel} (rename logs to .txt)")
        out.append(rel)
    return out


def pack(run_dir: Path, out: Path, host: dict[str, Any] | None = None) -> tuple[Path, str]:
    """Write the bundle; return (path, sha256 of the zip)."""
    run_dir = run_dir.resolve()
    name = run_dir.name
    if not (run_dir / "manifest.json").is_file():
        raise PackError(f"{run_dir} has no manifest.json (did the run finish?)")
    files = run_files(run_dir)
    listing = {
        "schema": 1,
        "run": name,
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "host": host or {},
        "files": {rel.as_posix(): _sha256(run_dir / rel) for rel in files},
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel in files:
            info = zipfile.ZipInfo(f"{name}/{rel.as_posix()}", date_time=FIXED_TIME)
            info.external_attr = (0o100644 & 0xFFFF) << 16  # regular file, rw-r--r--
            info.compress_type = zipfile.ZIP_DEFLATED
            with (run_dir / rel).open("rb") as src, zf.open(info, "w") as dst:
                while chunk := src.read(_CHUNK):
                    dst.write(chunk)
        info = zipfile.ZipInfo(f"{name}/bundle.json", date_time=FIXED_TIME)
        info.external_attr = (0o100644 & 0xFFFF) << 16
        info.compress_type = zipfile.ZIP_DEFLATED
        zf.writestr(info, json.dumps(listing, indent=1, sort_keys=True) + "\n")
    return out, _sha256(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("run_dir", type=Path)
    ap.add_argument("--out", type=Path, default=None, help="default: <run_dir>.zip")
    ap.add_argument("--host-info", default=None, help="JSON object stored as bundle host")
    args = ap.parse_args(argv)
    host = json.loads(args.host_info) if args.host_info else None
    try:
        path, digest = pack(args.run_dir, args.out or args.run_dir.with_suffix(".zip"), host)
    except PackError as exc:
        print(f"error: {exc}")
        return 1
    with zipfile.ZipFile(path) as zf:
        bad = zf.testzip()
    if bad is not None:
        print(f"error: {path} is corrupt at {bad}")
        return 1
    print(json.dumps({"bundle": str(path), "sha256": digest}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
