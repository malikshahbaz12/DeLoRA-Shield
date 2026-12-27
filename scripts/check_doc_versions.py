"""Fail if a doc under docs/ changed relative to the base branch without a version bump.

    python scripts/check_doc_versions.py --base origin/main

Living-docs rule 3: every change to a doc's body must change its front-matter ``version``.
Generated files (RESULTS.md, what `make thesis` writes from it, manifests) are exempt because the
generator sets the version.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

EXEMPT = (
    "docs/results/RESULTS.md",
    "docs/results/THESIS_TABLES.md",
    "docs/results/MANIFEST_INDEX.md",
    "docs/results/manifests/",
)


def git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=False).stdout


def version_of(text: str) -> str | None:
    m = re.search(
        r"^version:\s*(\S+)", text.split("---\n", 2)[1] if text.startswith("---\n") else "", re.M
    )
    return m.group(1) if m else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="origin/main")
    args = ap.parse_args()
    if not git("rev-parse", "--verify", args.base).strip():
        print(f"base {args.base} not found; skipping doc version check")
        return 0
    changed = [
        p
        for p in git("diff", "--name-only", f"{args.base}...HEAD").split()
        if p.startswith("docs/") and p.endswith(".md")
    ]
    bad = []
    for p in changed:
        if p.startswith(EXEMPT) or not Path(p).exists():
            continue
        old = git("show", f"{args.base}:{p}")
        if old and version_of(old) == version_of(Path(p).read_text(encoding="utf-8")):
            bad.append(p)
    for p in bad:
        print(f"{p}: content changed but front-matter version did not")
    print(f"{len(changed)} doc(s) changed, {len(bad)} without a version bump")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
