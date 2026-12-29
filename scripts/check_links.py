"""Check relative markdown links and doc front matter (offline, CI-safe).

    python scripts/check_links.py

* every relative link/image in docs/**/*.md, README.md and CHANGELOG.md resolves to a file;
* every file under docs/ (except generated manifests) starts with YAML front matter holding
  title, status, owner, version, last_updated, applies_to, and has a Changelog section.
External http(s) links are not fetched (CI must not depend on third-party uptime).
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
LINK = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
FIELDS = ("title", "status", "owner", "version", "last_updated", "applies_to")


def md_files() -> list[Path]:
    files = [REPO / n for n in ("README.md", "CHANGELOG.md", "INSTALL.md", "SECURITY.md")]
    files += sorted((REPO / "docs").rglob("*.md"))
    return [f for f in files if f.exists()]


def check_links(path: Path) -> list[str]:
    errors = []
    text = path.read_text(encoding="utf-8")
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    for target in LINK.findall(text):
        if target.startswith(("http://", "https://", "mailto:", "#")):
            continue
        file_part = target.split("#", 1)[0]
        if not file_part:
            continue
        if not (path.parent / file_part).resolve().exists():
            errors.append(f"{path.relative_to(REPO)}: broken link -> {target}")
    return errors


def check_front_matter(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    rel = path.relative_to(REPO)
    if not text.startswith("---\n"):
        return [f"{rel}: missing YAML front matter"]
    head = text.split("---\n", 2)[1]
    keys = {line.split(":", 1)[0].strip() for line in head.splitlines() if ":" in line}
    errs = [f"{rel}: front matter lacks '{k}'" for k in FIELDS if k not in keys]
    if not re.search(r"^## Changelog\s*$", text, flags=re.M):
        errs.append(f"{rel}: no '## Changelog' section")
    return errs


def main() -> int:
    errors: list[str] = []
    for f in md_files():
        errors += check_links(f)
        if (REPO / "docs") in f.parents:
            errors += check_front_matter(f)
    for e in errors:
        print(e)
    print(f"checked {len(md_files())} markdown files: {len(errors)} problem(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    ).parse_args()
    sys.exit(main())
