"""Pre-registration guard for headline results (plan P0-04; extends ADR-008).

A results section that is not grandfathered must name a pre-registration file under
``docs/results/prereg/`` whose ``prereg_status`` is ``frozen`` and whose ``frozen_utc`` is strictly
earlier than the ``created_utc`` of the manifest the section reports. Otherwise the generator
fails with :class:`PreregError` instead of publishing the table.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

PREREG_DIR = Path("docs/results/prereg")

#: Sections that existed before the protocol. They keep rendering without an id so that
#: ``make report`` reproduces the current RESULTS.md. Do not add to this set.
LEGACY_SECTIONS: frozenset[str] = frozenset(
    {
        "m1_baseline",
        "partition",
        "i07_backdoor",
        "m2_vulnerability",
        "calibration",
        "e1_null",
        "e2_detection",
        "e3_noniid",
        "e4_representation",
        "sanity_untargeted",
        "holdout",
        "e5_scaling",
        "posthoc_peer_z",
    }
)

_ID = re.compile(r"^[a-z0-9][a-z0-9-]*$")


class PreregError(ValueError):
    """A headline section has no valid pre-registration."""


@dataclass(frozen=True)
class GuardedSection:
    """A section that must be pre-registered: its id, manifest, prereg id and renderer."""

    section_id: str
    manifest: Path
    prereg_id: str | None
    render: Callable[[], list[str]]


def _front_matter(text: str) -> dict[str, str]:
    m = re.match(r"^---\n(.*?)\n---\n", text, flags=re.S)
    out: dict[str, str] = {}
    if not m:
        return out
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            out[k.strip()] = v.strip()
    return out


def _parse_utc(value: str, what: str) -> dt.datetime:
    try:
        return dt.datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.UTC)
    except ValueError as e:
        raise PreregError(f"{what} is not an ISO UTC time (YYYY-MM-DDTHH:MM:SSZ): {value!r}") from e


def check(
    section_id: str,
    prereg_id: str | None,
    manifest: Path,
    *,
    prereg_dir: Path = PREREG_DIR,
) -> str:
    """Validate the pre-registration of ``section_id``; return a markdown link to it.

    Legacy sections return an empty string. Raises :class:`PreregError` otherwise.
    """
    if section_id in LEGACY_SECTIONS:
        return ""
    if not prereg_id:
        raise PreregError(
            f"section {section_id!r} reports headline numbers but names no pre-registration id"
        )
    if not _ID.match(prereg_id):
        raise PreregError(f"invalid pre-registration id {prereg_id!r} (lower-case, hyphens)")
    path = prereg_dir / f"{prereg_id}.md"
    if not path.is_file():
        raise PreregError(f"pre-registration file {path} does not exist (section {section_id!r})")
    fm = _front_matter(path.read_text(encoding="utf-8"))
    if fm.get("prereg_id") != prereg_id:
        raise PreregError(f"{path}: prereg_id in the front matter must be {prereg_id!r}")
    if fm.get("prereg_status") != "frozen":
        raise PreregError(f"{path}: prereg_status must be 'frozen' before results are reported")
    frozen = _parse_utc(fm.get("frozen_utc", ""), f"{path}: frozen_utc")
    if not manifest.is_file():
        raise PreregError(f"manifest {manifest} for section {section_id!r} does not exist")
    created_raw = json.loads(manifest.read_text(encoding="utf-8")).get("created_utc", "")
    created = _parse_utc(created_raw, f"{manifest}: created_utc")
    if not frozen < created:
        raise PreregError(
            f"{path} was frozen at {fm['frozen_utc']} which is not before the manifest "
            f"{manifest} created at {created_raw}: results may not precede their pre-registration"
        )
    return f"[prereg](prereg/{prereg_id}.md)"


def require_frozen(prereg_id: str, *, prereg_dir: Path = PREREG_DIR) -> dt.datetime:
    """The freeze time of a frozen pre-registration; raises before a held-out run is scored
    against a draft (evaluation protocol rule 1)."""
    path = prereg_dir / f"{prereg_id}.md"
    if not path.is_file():
        raise PreregError(f"pre-registration file {path} does not exist")
    fm = _front_matter(path.read_text(encoding="utf-8"))
    if fm.get("prereg_id") != prereg_id or fm.get("prereg_status") != "frozen":
        raise PreregError(f"{path} is not frozen: held-out data may not be scored against it yet")
    frozen = _parse_utc(fm.get("frozen_utc", ""), f"{path}: frozen_utc")
    if frozen > dt.datetime.now(dt.UTC):
        raise PreregError(f"{path}: frozen_utc {fm['frozen_utc']} is in the future")
    return frozen


def render_guarded(
    sections: tuple[GuardedSection, ...], *, prereg_dir: Path = PREREG_DIR
) -> list[str]:
    """Check every guarded section, then render them; any failure aborts the whole report."""
    for s in sections:
        check(s.section_id, s.prereg_id, s.manifest, prereg_dir=prereg_dir)
    parts: list[str] = []
    for s in sections:
        parts += s.render()
    return parts
