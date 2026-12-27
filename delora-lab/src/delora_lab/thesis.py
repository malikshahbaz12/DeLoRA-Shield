"""Figures and tables for the report, each tied to the manifest it came from (P7-07).

    make thesis                            # draw every figure again, compare, write the two files below
    python -m delora_lab.thesis --check    # needs no runs: everything published has its manifest (CI)

RESULTS.md stays the source: ``make report`` generates it from ``runs/``. Here each of its tables and
figures gets an id that stays the same when a section is added in front of it. Two files are written:

* ``THESIS_TABLES.md``: every table with its id, what it shows and where it comes from;
* ``MANIFEST_INDEX.md``: the manifest, the commit and the pre-registration behind every id.

A figure is never replaced: when the rows give another picture than the published one, that is an error
for a person to look at.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from delora_common.config import ExperimentConfig
from delora_common.hashing import sha256_file
from delora_common.manifest import build_manifest, write_manifest

RESULTS = Path("docs/results")
#: Sections whose heading does not start with an id of their own.
KEYS = {
    "M2: Dirichlet Non-IID partitions (I-06)": "I-06",
    "M2: backdoor strength, single client (I-07)": "I-07",
    "E-1 calibration (ADR-010, ADR-012)": "E-1-calibration",
    "Pre-registered held-out evaluation of decision rule v2 (ADR-012)": "held-out",
    "Post-hoc exploration: round-relative peer z-score (NOT the policy)": "post-hoc",
    "P3-05: Stage 2 temporal memory, BLOCK on persistent rings (held-out)": "P3-05-stage2",
    "P3-05: adaptive Sybil attacker against the firewall with Stage 2 (held-out)": "P3-05-adaptive",
}
#: Tables that a script worked out from the rounds of these runs, not from a run of its own.
SOURCES = {
    "E-1-calibration": ("e1_null",),
    "post-hoc": ("e1_null", "e2_detection", "e3_noniid"),
}
#: What `make partitions` draws; its figures are older than the rule that a run writes a manifest.
PARTITION: dict[str, Any] = {
    "alphas": [0.1, 0.5, 1.0],
    "n_clients": 20,
    "pool_size": 8000,
    "min_samples": 20,
    "dataset": "fancyzhx/ag_news",
    "seed": 0,
}
PARTITION_KIND = "analysis:partition"
#: Figures that a section of RESULTS.md draws itself from the runs it cites.
REPORT_KIND = "analysis:report_figures"
REPORT_FIGURES = "_report_figures"


@dataclass(frozen=True)
class Item:
    """One table or figure of RESULTS.md."""

    id: str
    caption: str
    manifests: tuple[str, ...]
    prereg: str | None
    lines: tuple[str, ...] = field(default=(), repr=False)
    file: str | None = None


def _title(heading: str) -> str:
    words = heading.split(": ", 1)[-1]
    words = re.sub(r"\s*\((?:I|E|ADR|NFR|FR)-\d[^)]*\)$", "", words)
    return _capital(words)


def _capital(words: str) -> str:
    """The name of a run, such as e2_holdout, stays as it is."""
    return words if "_" in words.split(" ", maxsplit=1)[0] else words[:1].upper() + words[1:]


def _above(lines: list[str], at: int) -> str:
    """The words right above a table, when they name it: bold, or ending in a colon."""
    k = at - 1
    while k >= 0 and not lines[k].strip():
        k -= 1
    text = lines[k].strip() if k >= 0 else ""
    if bold := re.match(r"\*\*(.+?)\*\*", text):
        return bold.group(1).rstrip(".")
    return re.sub(r"[*`]", "", text[:-1]) if text.endswith(":") else ""


def _links(text: str) -> tuple[str, ...]:
    return tuple(dict.fromkeys(re.findall(r"\(manifests/([^)#]+)\.json\)", text)))


def read(text: str) -> list[Item]:
    """The tables and figures of RESULTS.md, in its order."""
    items: list[Item] = []
    keys: set[str] = set()
    for section in re.split(r"^## ", text, flags=re.M)[1:]:
        heading, _, body = section.partition("\n")
        key = KEYS.get(heading, heading.split(":")[0].strip().replace(" ", "-"))
        lines, title = body.splitlines(), _title(heading)
        every = _links(body) or SOURCES.get(key, ())
        prereg = re.search(r"\(prereg/([\w-]+)\.md\)", body)
        found: list[Item] = []
        n_tables = n_figures = i = after = 0
        while i < len(lines):
            for name in re.findall(r"!\[[^\]]*\]\(figures/([^)]+)\)", lines[i]):
                n_figures += 1
                found.append(Item(f"{key}-F{n_figures}", title, (), None, file=name))
            if not lines[i].startswith("|"):
                i += 1
                continue
            end = i
            while end < len(lines) and lines[end].startswith("|"):
                end += 1
            n_tables += 1
            own = _above(lines, i)
            near = _links("\n".join(lines[after:i])) or _links("\n".join(lines[:i])) or every
            found.append(
                Item(
                    id=f"{key}-T{n_tables}",
                    caption=f"{title}. {_capital(own)}" if own else title,
                    manifests=near,
                    prereg=prereg.group(1) if prereg else None,
                    lines=tuple(lines[i:end]),
                )
            )
            i = after = end
        if found and key in keys:
            raise ValueError(f"two sections of RESULTS.md are called {key}: name one in KEYS")
        keys |= {key} if found else set()
        items += found
    return items


# --------------------------------------------------------------------------- manifests


def _json(path: Path) -> dict[str, Any]:
    made: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return made


def _figures(made: dict[str, Any]) -> dict[str, str]:
    """File name -> sha256 of the figures that a manifest names."""
    named = made.get("artifacts", {}).items()
    return {k.removeprefix("figure:"): str(v) for k, v in named if k.startswith("figure:")}


def _manifests(results: Path) -> dict[str, dict[str, Any]]:
    return {p.stem: _json(p) for p in sorted((results / "manifests").glob("*.json"))}


def _named(manifests: dict[str, dict[str, Any]]) -> dict[str, dict[str, str]]:
    """Figure file -> {manifest that names it: sha256}."""
    out: dict[str, dict[str, str]] = {}
    for name, made in manifests.items():
        for file, sha in _figures(made).items():
            out.setdefault(file, {})[name] = sha
    return out


def _commit(made: dict[str, Any]) -> str:
    git = made.get("git") or {}
    words = f"`{str(git.get('commit') or 'unknown')[:10]}`"
    return words + (" and changes not committed" if git.get("dirty") else "")


# --------------------------------------------------------------------------- what is written


def _front(title: str, text: str) -> list[str]:
    """Version and date are those of RESULTS.md, so the same results always give the same file."""

    def of(name: str, otherwise: str) -> str:
        hit = re.search(rf"^{name}: (.+)$", text, flags=re.M)
        return hit.group(1) if hit else otherwise

    return [
        "---",
        f"title: {title} (generated)",
        "status: generated",
        "owner: Shahbaz, Waqar",
        f"version: {of('version', '0.0.0')}",
        f"last_updated: {of('last_updated', '1970-01-01')}",
        f"applies_to: {of('applies_to', 'v0.0.0')}",
        "---",
        "",
        f"# {title}",
        "",
    ]


def _end(text: str) -> list[str]:
    version = re.search(r"^version: (.+)$", text, flags=re.M)
    return ["## Changelog", "", f"- {version.group(1) if version else '0.0.0'}: generated from RESULTS.md.", ""]  # fmt: skip


def _sources(names: tuple[str, ...]) -> str:
    return ", ".join(f"[{n}](manifests/{n}.json)" for n in names) or "none"


def _prereg(item: Item) -> str:
    return f"[{item.prereg}](prereg/{item.prereg}.md)" if item.prereg else "-"


def tables(text: str) -> str:
    out = _front("Tables for the report", text)
    out += [
        "> Generated by `make thesis` from [RESULTS](RESULTS.md); do not edit by hand. Quote a table by its id.",
        "> The id stays when sections are added. The figures and the commits are in",
        "> [MANIFEST_INDEX](MANIFEST_INDEX.md); what may be said about a number is in the",
        "> [claims ledger](../process/CLAIMS_LEDGER.md).",
        "",
    ]
    for item in read(text):
        if item.file is None:
            source = f"Source: {_sources(item.manifests)}."
            if item.prereg:
                source += f" Pre-registered: {_prereg(item)}."
            out += [f"## {item.id}", "", f"{item.caption}. {source}", "", *item.lines, ""]
    return "\n".join(out + _end(text))


def index(text: str, results: Path) -> str:
    manifests = _manifests(results)
    named, items = _named(manifests), read(text)
    shown = {i.file: i for i in items if i.file}

    def of(file: str) -> str:
        return _sources(tuple(named.get(file, ())))

    out = _front("Index of figures, tables and manifests", text)
    out += [
        "> Generated by `make thesis`; do not edit by hand. A manifest holds the settings, the commit, the seeds,",
        "> the versions and the hash of every file of a run. `python -m delora_lab.thesis --check` fails when a",
        "> figure or a table has none, or when a figure is not the file that its manifest names.",
        "",
        "## Tables",
        "",
        "| Table | What it shows | Manifests | Pre-registration |",
        "|---|---|---|---|",
        *(
            f"| [{i.id}](THESIS_TABLES.md#{i.id.lower()}) | {i.caption} | {_sources(i.manifests)} | {_prereg(i)} |"
            for i in items
            if i.file is None
        ),
        "",
        "## Figures shown in RESULTS",
        "",
        "| Figure | File | Section | Manifest |",
        "|---|---|---|---|",
        *(
            f"| {i.id} | [{file}](figures/{file}) | {i.caption} | {of(file)} |"
            for file, i in shown.items()
        ),
        "",
        "## Other figures",
        "",
        "| File | Manifest |",
        "|---|---|",
        *(
            f"| [{p.name}](figures/{p.name}) | {of(p.name)} |"
            for p in sorted((results / "figures").glob("*.png"))
            if p.name not in shown
        ),
        "",
        "## Manifests",
        "",
        "| Manifest | Kind | Made (UTC) | Commit | Policy |",
        "|---|---|---|---|---|",
        *(
            f"| [{n}](manifests/{n}.json) | {m.get('kind', '-')} | {m.get('created_utc', '-')} | {_commit(m)} "
            f"| {(m.get('results') or {}).get('policy_version', '-')} |"
            for n, m in manifests.items()
        ),
        "",
    ]
    return "\n".join(out + _end(text))


def _generated(results: Path) -> dict[str, str]:
    text = (results / "RESULTS.md").read_text(encoding="utf-8")
    return {"THESIS_TABLES.md": tables(text), "MANIFEST_INDEX.md": index(text, results)}


def write(results: Path) -> None:
    for name, body in _generated(results).items():
        (results / name).write_text(body, encoding="utf-8")


# --------------------------------------------------------------------------- the check


def problems(results: Path) -> list[str]:
    """What is wrong with the published results. Needs nothing but docs/results."""
    found = []
    named = _named(_manifests(results))
    for item in read((results / "RESULTS.md").read_text(encoding="utf-8")):
        if item.file:
            if not (results / "figures" / item.file).is_file():
                found.append(f"{item.file}: shown in RESULTS.md and not there")
            continue
        if not item.manifests:
            found.append(f"{item.id}: no manifest")
        found += [
            f"{name}.json: named by {item.id} and not there"
            for name in item.manifests
            if not (results / "manifests" / f"{name}.json").is_file()
        ]
    for png in sorted((results / "figures").glob("*.png")):
        hashes = named.get(png.name)
        if not hashes:
            found.append(f"{png.name}: no manifest names it")
        elif sha256_file(png) not in hashes.values():
            found.append(f"{png.name}: not the file that {', '.join(hashes)} names")
    for name, body in _generated(results).items():
        path = results / name
        if not path.is_file() or path.read_text(encoding="utf-8") != body:
            found.append(f"{name} is not up to date: make thesis")
    return found


# --------------------------------------------------------------------------- drawing again


def _draw(name: str, made: dict[str, Any], runs: Path, out: Path) -> str | None:
    """Draw the figures of one manifest into ``out``; what is in the way, if anything."""
    if made["kind"] == PARTITION_KIND:
        draw_partition(made["config"], out)
        return None
    from delora_lab.figures import experiment_figures

    config = {k: v for k, v in made["config"].items() if k != "config_file"}
    rows = runs / config["name"] / "results.json"
    if not rows.is_file():
        return f"{name}: its rows are not in {runs}/, so its figures cannot be drawn again here"
    if sha256_file(rows) != made["artifacts"]["results"]:
        return f"{name}: the rows in {runs.name}/ are not those of the manifest"
    experiment_figures(ExperimentConfig.model_validate(config), json.loads(rows.read_text()), out)
    return None


def draw_partition(config: dict[str, Any], out: Path) -> None:
    from delora_client.data.partition import main as partition

    out.mkdir(parents=True, exist_ok=True)
    words = ["--alphas", *map(str, config["alphas"]), "--out", str(out)]
    for name in ("n_clients", "pool_size", "min_samples", "dataset", "seed"):
        words += [f"--{name.replace('_', '-')}", str(config[name])]
    partition(words)


def redraw(runs: Path, results: Path) -> tuple[int, list[str]]:
    """Every figure again from the rows it came from: how many were compared, and what does not fit."""
    count, found = 0, []
    for name, made in _manifests(results).items():
        figures = _figures(made)
        if not figures or made["kind"] == REPORT_KIND:  # `make report` draws those itself
            continue
        with tempfile.TemporaryDirectory() as folder:
            if problem := _draw(name, made, runs, Path(folder)):
                found.append(problem)
                continue
            for file, sha in sorted(figures.items()):
                new, old = Path(folder) / file, results / "figures" / file
                count += 1
                if not new.is_file():
                    found.append(f"{file}: named by {name}, and its rows do not give it")
                elif sha256_file(new) != (sha256_file(old) if old.is_file() else sha):
                    found.append(f"{file}: drawn again from the rows it is another picture")
                elif not old.is_file():
                    shutil.copyfile(new, old)
    return count, found


# --------------------------------------------------------------------------- manifests that were missing


def _without(results: Path, *, but: str = "") -> Iterator[Path]:
    """The figures that no manifest names (``but`` one that is made again)."""
    named = _named({n: m for n, m in _manifests(results).items() if n != but})
    return (p for p in sorted((results / "figures").glob("*.png")) if p.name not in named)


def adopt(runs: Path, results: Path) -> list[str]:
    """Give figures without a manifest the one they have, or can have; what was written."""
    out = []
    missing = {p.name: sha256_file(p) for p in _without(results)}
    for path in sorted(runs.glob("*/manifest.json")):
        named = _figures(_json(path))
        if any(named.get(file) == sha for file, sha in missing.items()):
            shutil.copyfile(path, results / "manifests" / f"{path.parent.name}.json")
            out.append(f"{path.parent.name}.json: copied from {path}")
    mine = [f"partition_alpha_{a}.png" for a in PARTITION["alphas"]]
    if set(mine) <= set(missing):
        with tempfile.TemporaryDirectory() as folder:
            draw_partition(PARTITION, Path(folder))
            files = [*mine, "partition_report.json"]
            same = all(
                (Path(folder) / f).read_bytes() == (results / "figures" / f).read_bytes()
                for f in files
            )
        if same:
            write_manifest(
                results / "manifests" / "partition.json",
                build_manifest(
                    kind=PARTITION_KIND,
                    config=dict(PARTITION),
                    seeds={"data": PARTITION["seed"]},
                    artifacts={
                        **{f"figure:{f}": results / "figures" / f for f in mine},
                        "report": results / "figures" / "partition_report.json",
                    },
                ),
            )
            out.append("partition.json: written; drawn again, the figures are the published ones")
    out += _report_figures(results)
    return out


def _report_figures(results: Path) -> list[str]:
    """Figures that a section draws from the runs it cites: their hashes and those manifests."""
    text = (results / "RESULTS.md").read_text(encoding="utf-8")
    cited = {}
    for section in re.split(r"^## ", text, flags=re.M)[1:]:
        for file in re.findall(r"\(figures/([^)]+)\)", section):
            cited[file] = list(_links(section))
    drawn = {
        p.name: cited[p.name] for p in _without(results, but=REPORT_FIGURES) if cited.get(p.name)
    }
    path = results / "manifests" / f"{REPORT_FIGURES}.json"
    artifacts = {f"figure:{f}": results / "figures" / f for f in drawn}
    hashes = {k: sha256_file(v) for k, v in artifacts.items()}
    if not drawn or (path.is_file() and _json(path)["artifacts"] == hashes):
        return []
    write_manifest(
        path,
        build_manifest(
            kind=REPORT_KIND,
            config={"drawn_by": "delora_lab.report"},
            seeds={},
            artifacts=dict(artifacts),
            results={"rows_of": drawn},
        ),
    )
    return [f"{path.name}: {len(drawn)} figures that the report draws itself"]


def stale(runs: Path, results: Path) -> list[str]:
    """Is RESULTS.md what ``runs/`` gives today, apart from its version and its date?"""
    from delora_lab.report import build

    text = (results / "RESULTS.md").read_text(encoding="utf-8")
    version, date = (
        re.search(rf"^{name}: (.+)$", text, flags=re.M) for name in ("version", "last_updated")
    )
    if version and date and build(runs, version.group(1), date.group(1)) == text:
        return []
    return ["RESULTS.md is not what runs/ gives: make report, and look at what changed"]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--check", action="store_true", help="only look at docs/results; needs no runs")
    ap.add_argument("--runs-dir", type=Path, default=Path("runs"))
    ap.add_argument("--results", type=Path, default=RESULTS)
    args = ap.parse_args(argv)
    found: list[str] = []
    said = "looked at"
    if not args.check:
        found += stale(args.runs_dir, args.results)
        for line in adopt(args.runs_dir, args.results):
            print(line)
        count, wrong = redraw(args.runs_dir, args.results)
        found += wrong
        said = f"{count} figures drawn again,"
        write(args.results)
    found += problems(args.results)
    for problem in found:
        print(problem, file=sys.stderr)
    items = read((args.results / "RESULTS.md").read_text(encoding="utf-8"))
    n = sum(i.file is None for i in items)
    print(f"{said} {n} tables and {len(items) - n} figures of RESULTS.md, {len(found)} problems")
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())
