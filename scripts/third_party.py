"""THIRD_PARTY_NOTICES.md: every library that DeLoRA-Shield is delivered with, and its licence (P6-11).

    python scripts/third_party.py --write     # make notices
    python scripts/third_party.py --check     # CI: fails when the file is out of date

The names and versions come from the lock files (``uv.lock``, ``package-lock.json``) and from the
contract libraries in ``delora-contracts/lib``. The licence is what the package itself declares.
Both commands also fail on a licence that is not in ``ACCEPTED``: a person decides about a new
licence before the library is delivered. Tools that only build or test the code are not listed,
because nobody receives them.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tomllib
from importlib import metadata
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "THIRD_PARTY_NOTICES.md"

#: Licences that allow delivery together with software under any licence, as long as their text is
#: kept. LGPL and MPL ask that changes to the library itself stay open; we change none.
ACCEPTED = {
    "0BSD",
    "Apache-2.0",
    "Apache-2.0 WITH LLVM-exception",
    "BSD",
    "BSD-2-Clause",
    "BSD-3-Clause",
    "BSL-1.0",
    "CC0-1.0",
    "CNRI-Python",
    "ISC",
    "LGPL-3.0-only",
    "MIT",
    "MIT-0",
    "MIT-CMU",
    "MPL-2.0",
    "OFL-1.1",
    "PSF-2.0",
    "Unlicense",
    "Zlib",
}

#: Older ways to write the same licence.
SPELLINGS = {
    "Apache 2.0 License": "Apache-2.0",
    "Apache Software License": "Apache-2.0",
    "BSD License": "BSD",
    "ISC License (ISCL)": "ISC",
    "MIT License": "MIT",
    "Mozilla Public License 2.0 (MPL 2.0)": "MPL-2.0",
    "Python Software Foundation License": "PSF-2.0",
}

#: Read by hand where the package does not say, or is not installed on this computer.
READ_BY_HAND = {
    "bitsandbytes": "MIT",  # GPU computers only
    "colorama": "BSD-3-Clause",  # Windows only
    "pycryptodome": "BSD-2-Clause AND Unlicense",  # its LICENSE.rst; the package says "BSD, Public Domain"
    "pywin32": "PSF-2.0",  # Windows only, with web3
    "webgl-constants": "MIT",  # its LICENSE file; package.json names none
}

#: (library, version, licence) of delora-contracts/lib, see delora-contracts/README.md
CONTRACT_LIBRARIES = [
    ("forge-std", "1.9.7", "MIT OR Apache-2.0"),
    ("openzeppelin-contracts", "5.0.2", "MIT"),
]

HEAD = """# Third-party notices

DeLoRA-Shield is delivered with the libraries below. Each stays under its own licence; the names of
the licences are what the packages declare. Written by `make notices` from the lock files; do not edit
it by hand.

The licence texts travel with the copies: the Python packages carry theirs in the image
(`*.dist-info`), the console serves the ones of its libraries at `/licences.txt`, and the contract
libraries keep theirs in `delora-contracts/lib`.

## Models and data

They are not part of the project. The programs download them from Hugging Face when they are first used.

| What | From | Licence |
|---|---|---|
| DistilBERT | `distilbert-base-uncased` | Apache-2.0 |
| TinyLlama | `TinyLlama/TinyLlama-1.1B-Chat-v1.0` | Apache-2.0 |
| AG News | `fancyzhx/ag_news` | not stated ("unknown" on its page) |

**AG News is for research.** Its authors offer it for research and other non-commercial use, and it names no
licence. An adapter trained on it, such as the ones in our results, should not be sold. For any other use,
train on data you have the rights to. More in the [model card](docs/ai/MODEL_CARD.md).

## Programs in the containers

They run as programs of their own; nothing of them is linked into ours. The images we build contain
Debian or Alpine Linux, Python (PSF-2.0) and Caddy (Apache-2.0), and the local chain contains Foundry (MIT
or Apache-2.0). PostgreSQL (PostgreSQL License), Prometheus (Apache-2.0) and Grafana (AGPL-3.0, unchanged) are
downloaded from their makers.
"""


def _spdx(text: str) -> str:
    return " AND ".join(SPELLINGS.get(p, p) for p in text.split("; "))


def _accepted(licence: str) -> bool:
    """Every part of an AND, and one side of an OR, must be accepted."""
    parts = re.split(r"\s+AND\s+", licence.replace("(", "").replace(")", ""))
    return all(any(o in ACCEPTED for o in re.split(r"\s+OR\s+", p)) for p in parts)


def _python_licence(name: str) -> str:
    if name in READ_BY_HAND:
        return READ_BY_HAND[name]
    try:
        m = metadata.distribution(name).metadata
    except metadata.PackageNotFoundError:
        return "not installed here"
    if expression := m.get("License-Expression"):
        return str(expression)
    declared = [
        c.split(" :: ")[-1] for c in m.get_all("Classifier") or [] if c.startswith("License ::")
    ]
    first_line = (m.get("License") or "").strip().split("\n")[0]
    return _spdx("; ".join(declared) or first_line or "not declared")


def _runtime_python() -> list[tuple[str, str, str]]:
    """What ``uv sync --no-dev`` installs, with the optional GPU part: name, version, licence."""
    lock = tomllib.loads((REPO / "uv.lock").read_text(encoding="utf-8"))
    packages: dict[str, list[dict[str, object]]] = {}
    for p in lock["package"]:
        packages.setdefault(p["name"], []).append(p)
    todo = [n for n, ps in packages.items() if "registry" not in ps[0]["source"]]  # type: ignore[operator]
    ours = set(todo)
    seen: set[str] = set()
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        for p in packages[name]:
            groups = [p.get("dependencies", []), *p.get("optional-dependencies", {}).values()]  # type: ignore[attr-defined]
            todo += [d["name"] for g in groups for d in g]
    rows = []
    for name in sorted(seen - ours):
        version = max(str(p["version"]) for p in packages[name])
        rows.append((name, version, _python_licence(name)))
    return rows


def _console() -> list[tuple[str, str, str]]:
    lock = json.loads((REPO / "delora-dashboard/package-lock.json").read_text(encoding="utf-8"))
    rows = set()
    for folder, p in lock["packages"].items():
        if folder and not p.get("dev"):
            name = folder.rsplit("node_modules/", 1)[-1]
            licence = READ_BY_HAND.get(name) or p.get("license") or "not declared"
            rows.add((name, p["version"], licence))
    return sorted(rows)


def _table(rows: list[tuple[str, str, str]]) -> str:
    lines = ["| Library | Version | Licence |", "|---|---|---|"]
    return "\n".join(lines + [f"| {n} | {v} | {lic} |" for n, v, lic in rows])


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    how = ap.add_mutually_exclusive_group(required=True)
    how.add_argument("--write", action="store_true", help=f"write {OUT.name}")
    how.add_argument("--check", action="store_true", help=f"fail when {OUT.name} is out of date")
    args = ap.parse_args()

    parts = [
        ("Python libraries", _runtime_python()),
        ("Libraries of the console", _console()),
        ("Libraries of the contracts", CONTRACT_LIBRARIES),
    ]
    refused = [r for _, rows in parts for r in rows if not _accepted(r[2])]
    for name, version, licence in refused:
        sys.stderr.write(f"licence not accepted: {name} {version}: {licence}\n")
    text = HEAD + "".join(f"\n## {title}\n\n{_table(rows)}\n" for title, rows in parts)
    if args.write:
        OUT.write_text(text, encoding="utf-8")
    elif not OUT.exists() or OUT.read_text(encoding="utf-8") != text:
        sys.stderr.write(f"{OUT.name} is out of date: run `make notices` and commit it\n")
        return 1
    sys.stdout.write(f"{sum(len(rows) for _, rows in parts)} libraries, {len(refused)} refused\n")
    return 1 if refused else 0


if __name__ == "__main__":
    raise SystemExit(main())
