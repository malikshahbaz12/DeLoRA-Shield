"""Release notes from CHANGELOG.md, for the draft that the release workflow prepares (P6-05).

    python scripts/release_notes.py              # what is under [Unreleased]
    python scripts/release_notes.py v1.0.0-rc.1  # the section of that version

A version without its own section fails: write the section first, then tag.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

CHANGELOG = Path(__file__).resolve().parents[1] / "CHANGELOG.md"


def section(text: str, version: str) -> str | None:
    """The body under ``## [version]`` (a leading ``v`` does not count), or None."""
    name = re.escape(version.removeprefix("v"))
    m = re.search(rf"^## \[v?{name}\][^\n]*\n(.*?)(?=^## \[|\Z)", text, re.M | re.S | re.I)
    return m.group(1).strip() if m else None


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("version", nargs="?", default="Unreleased", help="v1.0.0, for example")
    version = ap.parse_args(argv).version
    body = section(CHANGELOG.read_text(encoding="utf-8"), version)
    if not body:
        sys.stderr.write(f"CHANGELOG.md has no section [{version}] with text\n")
        return 1
    sys.stdout.write(
        f"{body}\n\nInstall or upgrade: INSTALL.md. What is known not to work: docs/LIMITATIONS.md.\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
