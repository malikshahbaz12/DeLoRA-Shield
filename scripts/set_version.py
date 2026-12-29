"""Write one version into every part of the project, or compare what is there.

    python scripts/set_version.py 1.0.0-rc.2           # write it everywhere
    python scripts/set_version.py --check              # do all parts carry the same version?
    python scripts/set_version.py --check v1.0.0-rc.1  # ... and is it this one?

Python writes a candidate as 1.0.0rc1 (PEP 440); the console and the tag write 1.0.0-rc.1.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PACKAGES = ("common", "engine", "client", "lab", "api", "worker", "bridge")
FORM = re.compile(r"v?(\d+\.\d+\.\d+)(?:-(rc|dev)\.(\d+))?")

_TOML = r'^version = "([^"]+)"$'
_JSON = r'^  "version": "([^"]+)",?$'
#: file -> how each version of ours is found in it
PYTHON: dict[str, str] = {
    "pyproject.toml": _TOML,
    **{f"delora-{p}/pyproject.toml": _TOML for p in PACKAGES},
    **{f"delora-{p}/src/delora_{p}/__init__.py": r'^__version__ = "([^"]+)"$' for p in PACKAGES},
    "uv.lock": r'^name = "delora-[a-z]+"\nversion = "([^"]+)"$',
    "delora-api/openapi.json": _JSON,
}
CONSOLE: dict[str, str] = {
    "delora-dashboard/package.json": _JSON,
    "delora-dashboard/package-lock.json": r'"name": "delora-dashboard",\n +"version": "([^"]+)",$',
}
#: files that name more than one of our parts
SEVERAL = {"uv.lock": len(PACKAGES) + 1, "delora-dashboard/package-lock.json": 2}


def spellings(version: str) -> tuple[str, str]:
    """(for Python, for the console) of ``1.0.0-rc.1`` or ``v1.0.0-rc.1``."""
    m = FORM.fullmatch(version)
    if m is None:
        raise ValueError(f"{version!r} is no version; write 1.0.0, 1.0.0-rc.1 or 1.1.0-dev.0")
    number, kind, n = m.groups()
    if kind is None:
        return number, number
    return f"{number}{'.dev' if kind == 'dev' else kind}{n}", f"{number}-{kind}.{n}"


def matches(name: str, pattern: str) -> tuple[str, list[re.Match[str]]]:
    text = (REPO / name).read_text(encoding="utf-8")
    found = list(re.finditer(pattern, text, re.M))
    if len(found) != SEVERAL.get(name, 1):
        raise ValueError(f"{name}: {len(found)} versions found, not {SEVERAL.get(name, 1)}")
    return text, found


def write(version: str) -> None:
    done: dict[str, str] = {}
    for places, new in zip((PYTHON, CONSOLE), spellings(version), strict=True):
        for name, pattern in places.items():
            text, found = matches(name, pattern)
            for m in reversed(found):
                text = text[: m.start(1)] + new + text[m.end(1) :]
            done[name] = text
    for name, text in done.items():  # only when every place was found
        (REPO / name).write_text(text, encoding="utf-8")
    print(f"{len(done)} files carry {version.removeprefix('v')}")


def check(version: str | None) -> int:
    """The version is the one given, else the one of the console."""
    if version is None:
        name = "delora-dashboard/package.json"
        version = matches(name, CONSOLE[name])[1][0].group(1)
    wrong = []
    for places, want in zip((PYTHON, CONSOLE), spellings(version), strict=True):
        for name, pattern in places.items():
            has = {m.group(1) for m in matches(name, pattern)[1]} - {want}
            wrong += [f"{name} has {v}, not {want}" for v in sorted(has)]
    for line in wrong:
        print(line, file=sys.stderr)
    if not wrong:
        print(f"every part carries {version.removeprefix('v')}")
    return 1 if wrong else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument(
        "version", nargs="?", help="1.0.0, 1.0.0-rc.1 or 1.1.0-dev.0, with or without v"
    )
    ap.add_argument("--check", action="store_true", help="compare, and change nothing")
    args = ap.parse_args(argv)
    if args.version is None and not args.check:
        ap.error("give a version, or --check")
    try:
        if args.check:
            return check(args.version)
        write(args.version)
    except ValueError as exc:
        ap.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
