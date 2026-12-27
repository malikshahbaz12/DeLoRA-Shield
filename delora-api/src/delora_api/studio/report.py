"""Run reports and exports for a Studio session (I-32).

:func:`report_html` builds one self-contained, printable HTML page (A4 print stylesheet, no
scripts, no external resources): the scenario, the roster, the scoreboard with charts, every
round's verdicts, the comparison when the session is an arm of one, the benchmark gates the
session touches (indicative only), every hash in the rounds' manifests with the manifest, result,
adapter and policy hashes, and the software versions. Every number comes from the studio database
or the run's own files (ADR-008).

:func:`scoreboard_rows` and :func:`verdict_rows` feed the CSV and JSONL exports.
"""

from __future__ import annotations

import base64
import datetime as dt
import hashlib
import html
import json
import platform
import re
from collections.abc import Iterable, Sequence
from importlib import metadata
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml

from delora_api import csv_text
from delora_api.readers import file_sha256
from delora_api.schemas import RateCount
from delora_api.studio import models as sm
from delora_api.studio.compare import ARM_BY_ID
from delora_api.studio.rounds import BASELINE_DIR, STUDIO_DIR

if TYPE_CHECKING:
    from delora_api.studio.service import StudioService

PACKAGES = (
    "delora-api",
    "delora-worker",
    "delora-engine",
    "delora-client",
    "delora-common",
    "numpy",
    "pydantic",
    "fastapi",
)
SIMULATED = (
    "Every update in this session was produced by the Studio's simulator, and the"
    " malicious nodes were injected by it. The roles below are the ones you assigned; the"
    " firewall never saw them. A Studio session is never part of a reported result."
)

ScoreRow = dict[str, Any]


# ---------------------------------------------------------------- exports


def scoreboard_rows(board: sm.Scoreboard) -> list[ScoreRow]:
    """One row per round, then a ``total`` row."""

    def row(label: str, m: sm.Confusion, p: Any, r: Any, f: Any, wall: Any) -> ScoreRow:
        return {
            "round": label,
            "malicious_excluded": m.malicious_excluded,
            "malicious_merged": m.malicious_merged,
            "honest_excluded": m.honest_excluded,
            "honest_merged": m.honest_merged,
            "precision": p,
            "recall": r,
            "honest_fpr": f,
            "wall_ms": wall,
        }

    out = [
        row(str(x.round_index), x.matrix, x.precision, x.recall, x.honest_fpr, x.wall_ms)
        for x in board.rounds
    ]
    out.append(row("total", board.matrix, board.precision, board.recall, board.honest_fpr, None))
    return out


def verdict_rows(rounds: sm.SessionRoundList) -> list[ScoreRow]:
    """One row per node and round: the firewall's verdict joined to the role you assigned."""
    return [
        {
            "round": r.round_index,
            "round_id": r.round_id,
            "node_id": n.node_id,
            "submitted_id": n.submitted_id,
            "designated_role": n.designated_role,
            "attacking": n.attacking,
            "verdict": n.verdict,
            "stage": n.stage,
            "merged": n.merged,
            "reasons": ";".join(n.reasons),
        }
        for r in rounds.items
        for n in r.nodes
    ]


def to_csv(rows: Sequence[ScoreRow]) -> str:
    """An empty table is an empty file, as before."""
    if not rows:
        return ""
    header = list(rows[0])
    return csv_text.to_csv(header, ([r[k] for k in header] for r in rows))


def to_jsonl(rows: Iterable[ScoreRow]) -> str:
    return "".join(json.dumps(r, sort_keys=False) + "\n" for r in rows)


# ---------------------------------------------------------------- report helpers


def _e(v: Any) -> str:
    return html.escape("" if v is None else str(v))


def _pct(v: float | None) -> str:
    return "n/a" if v is None else f"{v * 100:.1f}%"


def _num(v: float | None, unit: str = "", digits: int = 3) -> str:
    return "n/a" if v is None else f"{v:.{digits}f}{unit}"


def _ms(v: float | None) -> str:
    """As the console writes a time: milliseconds under one second, else seconds."""
    return _num(v, " ms", 1) if v is None or v < 1000 else _num(v / 1000, " s", 2)


CMP = {"lt": "<", "le": "≤", "gt": ">", "ge": "≥"}


def _table(head: Sequence[str], rows: Iterable[Sequence[Any]], cls: str = "") -> str:
    th = "".join(f"<th>{_e(h)}</th>" for h in head)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<table class="{cls}"><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table>'


def _versions() -> list[tuple[str, str]]:
    out = [("python", platform.python_version())]
    for p in PACKAGES:
        try:
            out.append((p, metadata.version(p)))
        except metadata.PackageNotFoundError:
            out.append((p, "not installed"))
    return out


def _stacked_chart(title: str, rounds: Sequence[sm.RoundScore], role: str, ymax: int) -> str:
    """Per-round stacked bars, one shared y scale: excluded solid, merged hollow (OutcomeBars)."""
    w, h, pad_l, pad_b, pad_t = 300, 150, 28, 22, 8
    n = max(1, len(rounds))
    step = (w - pad_l) / n
    bar = max(4.0, step * 0.6)
    plot_h = h - pad_b - pad_t
    scale = plot_h / max(1, ymax)
    parts = [
        f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" '
        f'aria-label="{_e(title)}"><title>{_e(title)}</title>',
        f'<line x1="{pad_l}" y1="{h - pad_b}" x2="{w}" y2="{h - pad_b}" class="axis"/>',
        f'<text x="{pad_l - 4}" y="{pad_t + 4}" class="tick" text-anchor="end">{ymax}</text>',
        f'<text x="{pad_l - 4}" y="{h - pad_b}" class="tick" text-anchor="end">0</text>',
    ]
    for i, r in enumerate(rounds):
        exc = getattr(r.matrix, f"{role}_excluded")
        mer = getattr(r.matrix, f"{role}_merged")
        x = pad_l + i * step + (step - bar) / 2
        y0 = h - pad_b
        he, hm = exc * scale, mer * scale
        parts.append(
            f'<rect x="{x:.1f}" y="{y0 - he:.1f}" width="{bar:.1f}" height="{he:.1f}" '
            f'class="excluded"><title>round {r.round_index}: {exc} excluded</title></rect>'
        )
        if mer:
            parts.append(
                f'<rect x="{x + 0.5:.1f}" y="{y0 - he - hm + 0.5:.1f}" width="{bar - 1:.1f}" '
                f'height="{max(0.0, hm - (2 if exc else 1)):.1f}" class="merged">'
                f"<title>round {r.round_index}: {mer} merged</title></rect>"
            )
        parts.append(
            f'<text x="{x + bar / 2:.1f}" y="{h - 8}" class="tick" '
            f'text-anchor="middle">{r.round_index}</text>'
        )
    parts.append("</svg>")
    return "".join(parts)


def _counted_rate(name: str, value: float | None, count: RateCount | None) -> list[str]:
    """A rate with the count behind it and how far it can be trusted (ADR-008)."""
    if count is None:
        return [_e(name), _pct(value), "-", "-"]
    return [
        _e(name),
        _pct(value),
        f"{count.k} of {count.n}",
        f"{_pct(count.low)} to {_pct(count.high)}",
    ]


def _round_dir(runs_root: Path, session: sm.Session, round_id: str) -> Path:
    baseline = session.comparison is not None and not ARM_BY_ID[session.comparison.arm].firewall
    base = runs_root / STUDIO_DIR / (f"{BASELINE_DIR}/{session.id}" if baseline else session.id)
    return base / round_id


def _merged_by(runs_root: Path, session: sm.Session) -> str:
    """How the allowed updates were merged, as each round recorded it. Sessions made before ADR-019
    used FedAvg, later ones the trimmed mean."""
    rounds: dict[str, list[int]] = {}
    for n in range(session.current_round):
        path = _round_dir(runs_root, session, f"round-{n:03d}") / "lab_aggregate.json"
        if not path.is_file():
            continue
        method = str(json.loads(path.read_text(encoding="utf-8")).get("method", ""))
        name = method.split(" (", maxsplit=1)[0]
        words = {"fedavg": "FedAvg"}.get(name, name.replace("_", " "))
        if beta := re.search(r"beta ([\d.]+)", method):
            words += f" (beta {beta.group(1)})"
        rounds.setdefault(words, []).append(n + 1)
    if not rounds:
        return "DeLoRA-Shield firewall; no round has been merged yet"
    if len(rounds) == 1:
        return f"DeLoRA-Shield firewall, then {next(iter(rounds))} of the allowed updates"

    def when(ns: list[int]) -> str:
        whole = ns == list(range(ns[0], ns[-1] + 1)) and len(ns) > 1
        return f"rounds {ns[0]} to {ns[-1]}" if whole else f"round {', '.join(map(str, ns))}"

    parts = " and ".join(f"{words} ({when(ns)})" for words, ns in rounds.items())
    return f"DeLoRA-Shield firewall, then of the allowed updates {parts}"


def _audit(runs_root: Path, session: sm.Session) -> dict[str, list[dict[str, Any]]]:
    """Audit records by round id (firewall sessions only)."""
    path = runs_root / STUDIO_DIR / session.id / "audit.jsonl"
    out: dict[str, list[dict[str, Any]]] = {}
    if session.experiment_id is None or not path.is_file():
        return out
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rec = json.loads(line)
            out.setdefault(str(rec.get("round_id")), []).append(rec)
    return out


def round_hashes(runs_root: Path, session: sm.Session, round_id: str) -> dict[str, Any]:
    """Every hash recorded for one round: files, the manifest's declared update hashes and the
    policy that decided the round."""
    d = _round_dir(runs_root, session, round_id)
    files = {
        name: file_sha256(d / name)
        for name in ("manifest.json", "round_result.json", "global_out.safetensors")
        if (d / name).is_file()
    }
    manifest = (
        json.loads((d / "manifest.json").read_text()) if (d / "manifest.json").is_file() else {}
    )
    return {"files": files, "declared_sha256": dict(manifest.get("declared_sha256", {}))}


def _gates(
    gates_file: Path,
    session: sm.Session,
    board: sm.Scoreboard,
    stage1_max: float | None,
    comparison: sm.Comparison | None,
) -> list[list[str]]:
    if not gates_file.is_file():
        return []
    doc = yaml.safe_load(gates_file.read_text(encoding="utf-8")) or {}
    firewall = session.experiment_id is not None
    final: dict[str, dict[str, float | None]] = {}
    if comparison is not None:
        for arm in comparison.arms:
            last = arm.rounds[-1] if arm.rounds else None
            final[arm.arm.id] = {
                "asr": last.asr if last else None,
                "cta": last.cta if last else None,
            }
    rows: list[list[str]] = []
    for g in doc.get("gates", []):
        spec, studio = g.get("measure", {}), g.get("studio") or {}
        value: float | None = None
        source = ""
        if spec.get("kind") == "stage1_time" and firewall and stage1_max is not None:
            value, source = stage1_max, "max Stage 1 seconds over this session's rounds"
        elif spec.get("kind") == "detection" and firewall:
            metric = str(spec.get("metric"))
            value = {
                "honest_fpr": board.honest_fpr,
                "recall": board.recall,
                "precision": board.precision,
            }.get(metric)
            source = f"this session's {metric}"
        elif spec.get("kind") == "vulnerability" and comparison is not None:
            arm_id = str(spec.get("aggregator"))
            value = final.get(arm_id, {}).get(str(spec.get("metric")))
            source = f"comparison arm {arm_id}, final round"
        elif studio and comparison is not None:
            value = final.get(str(studio.get("arm")), {}).get(str(studio.get("metric")))
            source = f"comparison arm {studio.get('arm')}, final round"
        if value is None:
            continue
        unit = str(g.get("unit"))
        shown = _pct(value) if unit == "ratio" else _num(value, f" {unit}")
        target = _pct(float(g["target"])) if unit == "ratio" else f"{g['target']} {unit}"
        rows.append(
            [
                _e(g["name"]),
                _e(f"{CMP.get(str(g['comparison']), g['comparison'])} {target}"),
                _e(shown),
                _e(source),
                _e(g.get("target_origin")),
            ]
        )
    return rows


#: the project's mark, as the console draws it (delora-dashboard/src/design/brand/Mark.tsx)
MARK_PATH = (
    "M0 0H3V15.1L0 11.4Z M4 0H7V18.4L4 16.1Z M8 0H11V19.1L9.5 20L8 19.1Z "
    "M12 0H15V5H12Z M12 7H15V16.1L12 18.4Z M16 0H19V11.4L16 15.1Z"
)
BRAND = (
    '<p class="brand"><svg viewBox="0 0 19 20" width="19" height="20" aria-hidden="true">'
    f'<path d="{MARK_PATH}"/></svg><span><b>DeLoRA</b>-Shield</span></p>'
)

#: IBM Plex (SIL Open Font License, fonts/LICENSE), so that the page prints as the console looks
#: on a computer that does not have the typeface.
FONTS = (
    ("IBM Plex Sans", 400, "ibm-plex-sans-latin-400-normal.woff2"),
    ("IBM Plex Sans", 600, "ibm-plex-sans-latin-600-normal.woff2"),
    ("IBM Plex Mono", 400, "ibm-plex-mono-latin-400-normal.woff2"),
)


def _font_faces() -> str:
    folder = Path(__file__).parent / "fonts"
    return "".join(
        f'@font-face {{ font-family: "{family}"; font-style: normal; font-weight: {weight}; '
        "src: url(data:font/woff2;base64,"
        f'{base64.b64encode((folder / name).read_bytes()).decode()}) format("woff2"); }}\n'
        for family, weight, name in FONTS
    )


CSS = (
    f"\n{_font_faces()}"
    + """
@page { size: A4; margin: 16mm 14mm 18mm;
  @bottom-left { content: "DeLoRA-Shield, Studio session report"; font: 8pt "IBM Plex Sans", sans-serif;
    color: #465064; }
  @bottom-right { content: counter(page) " of " counter(pages); font: 8pt "IBM Plex Sans", sans-serif;
    color: #465064; } }
* { box-sizing: border-box; }
body { font-family: "IBM Plex Sans", system-ui, sans-serif; color: #0B1836; background: #FFFFFF;
  font-size: 10.5pt; line-height: 1.4; margin: 0 auto; max-width: 182mm; padding: 8mm 0; }
.brand { display: flex; align-items: center; gap: 2.5mm; margin: 0 0 5mm; font-size: 12pt; }
.brand b { font-weight: 600; } .brand path { fill: #0B1836; }
h1 { font-size: 18pt; font-weight: 600; letter-spacing: -0.01em; margin: 0 0 2mm; }
h2 { font-size: 13pt; font-weight: 600; margin: 7mm 0 2mm; border-bottom: 1px solid #E3E7ED;
  padding-bottom: 1mm; break-after: avoid; }
h3 { font-size: 11pt; font-weight: 600; margin: 4mm 0 1mm; break-after: avoid; }
p, li { margin: 1mm 0; }
.muted { color: #465064; }
.mono, td.mono, code { font-family: "IBM Plex Mono", ui-monospace, monospace; font-size: 8.5pt; }
.hash { font-family: "IBM Plex Mono", ui-monospace, monospace; font-size: 7pt; word-break: break-all; }
.simulated { border: 1px dashed #465064; padding: 2mm 3mm; margin: 3mm 0; break-inside: avoid; }
.simulated b { font-weight: 600; }
table { border-collapse: collapse; width: 100%; margin: 1mm 0 3mm; font-variant-numeric: tabular-nums; }
td.nowrap, .mono { white-space: nowrap; }
th, td { text-align: left; padding: 0.8mm 1.5mm; border-bottom: 1px solid #E3E7ED; vertical-align: top; }
th { font-weight: 600; font-size: 9pt; color: #465064; }
thead { display: table-header-group; } tr { break-inside: avoid; }
p { orphans: 3; widows: 3; }
dl.meta { break-inside: avoid; display: grid; grid-template-columns: max-content 1fr; gap: 0.5mm 4mm; margin: 2mm 0; }
dl.meta dt { color: #465064; } dl.meta dd { margin: 0; }
.charts { display: flex; gap: 6mm; flex-wrap: wrap; break-inside: avoid; }
.charts figure { margin: 0; } figcaption { font-size: 9pt; color: #465064; }
svg .axis { stroke: #465064; stroke-width: 1; } svg .tick { font-size: 9px; fill: #465064; }
svg .excluded { fill: #0B1836; } svg .merged { fill: #FFFFFF; stroke: #667085; }
.sw-excluded { background: #0B1836; } .sw-merged { border: 1px solid #667085; }
.legend span { display: inline-block; width: 3mm; height: 3mm; margin: 0 1mm 0 3mm; vertical-align: middle; }
.round { break-inside: auto; } .round h3 + p { break-after: avoid; }
.ring { display: inline-block; width: 9px; height: 9px; border-radius: 50%; border: 1.5px solid #0B1836;
  margin-right: 4px; vertical-align: -1px; }
.ring.malicious { border-style: dashed; }
footer { margin-top: 8mm; font-size: 8.5pt; color: #465064; border-top: 1px solid #E3E7ED; padding-top: 2mm; }
@media print { body { padding: 0; } a { color: inherit; text-decoration: none; }
  * { print-color-adjust: exact; -webkit-print-color-adjust: exact; } }
"""
)

#: the report's own Content-Security-Policy: its one <style> block by hash with the typeface
#: inside it, nothing else (I-33)
REPORT_CSP = (
    "default-src 'none'; "
    f"style-src 'sha256-{base64.b64encode(hashlib.sha256(CSS.encode()).digest()).decode()}'; "
    "font-src data:; img-src data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
)


def _role(role: str) -> str:
    return f'<span class="ring {_e(role)}" aria-hidden="true"></span>{_e(role)}'


def report_html(svc: StudioService, sid: str) -> str:
    session = svc.get_session(sid)
    rounds = svc.rounds(sid)
    board = svc.scoreboard(sid)
    timeline = svc.timeline(sid)
    with svc.db.session() as s:
        snap = dict(svc._session(s, sid).snapshot)
    comparison = svc.get_comparison(session.comparison.id) if session.comparison else None
    runs_root = svc.settings.runs_root()
    audit = _audit(runs_root, session)
    initial = [dict(n) for n in snap["initial_roster"]]
    n_mal = sum(n["designated_role"] == "malicious" for n in initial)
    now = dt.datetime.now(dt.UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
    arm = ARM_BY_ID[session.comparison.arm] if session.comparison else None

    out: list[str] = [
        "<!DOCTYPE html>",
        '<html lang="en"><head><meta charset="utf-8">',
        f"<title>Studio report: {_e(session.name)} ({_e(session.id)})</title>",
        f"<style>{CSS}</style></head><body>",
        BRAND,
        f"<h1>Studio session report: {_e(session.name)}</h1>",
        f'<p class="muted">Generated {now} by the DeLoRA-Shield console.</p>',
        f'<div class="simulated" role="note"><b>Simulated</b> &nbsp;{_e(SIMULATED)}</div>',
        '<dl class="meta">',
        f"<dt>Session</dt><dd class='mono'>{_e(session.id)}</dd>",
        f"<dt>Run</dt><dd class='mono'>{_e(session.experiment_id or 'none (baseline arm: no firewall ran)')}</dd>",
        f"<dt>Scenario</dt><dd class='mono'>{_e(session.scenario_id)}</dd>",
        f"<dt>Status</dt><dd>{_e(session.status)}, {session.current_round} of {session.rounds} rounds</dd>",
        f"<dt>Mode</dt><dd>{_e(session.mode)}</dd>",
        f"<dt>Seed</dt><dd class='mono'>{session.seed}</dd>",
        f"<dt>Aggregation</dt><dd>{_e(arm.label if arm else _merged_by(runs_root, session))}</dd>",
        "</dl>",
    ]

    # roster
    out.append("<h2>Scenario and roster</h2>")
    out.append(
        f"<p>{len(initial)} nodes at the start, {n_mal} of them designated malicious by you"
        f" ({_pct(n_mal / len(initial) if initial else None)}).</p>"
    )
    rows = []
    for n in initial:
        p = n.get("profile", {})
        data = p.get("data_profile", {}) or {}
        rows.append(
            [
                f"<span class='mono'>{_e(n['node_id'])}</span>",
                _role(n["designated_role"]),
                _e(n.get("join_round", 0)),
                _e(n.get("leave_round") if n.get("leave_round") is not None else "-"),
                _e(p.get("sample_count")),
                _e(
                    f"{data.get('kind', 'iid')}"
                    + (f" a={data.get('alpha')}" if data.get("kind") == "dirichlet" else "")
                ),
                _e(p.get("attack") or "-"),
                _e(p.get("ring_id") or "-"),
                _e(p.get("start_round", 0) if p.get("attack") else "-"),
            ]
        )
    out.append(
        _table(
            [
                "Node",
                "Designated role (you assigned)",
                "Joins",
                "Leaves",
                "Samples",
                "Data",
                "Attack",
                "Ring",
                "Attacks from",
            ],
            rows,
        )
    )
    changes = [
        [
            _e(r.round_index),
            _e(", ".join(r.added) or "-"),
            _e(", ".join(r.removed) or "-"),
            _e(", ".join(r.changed) or "-"),
        ]
        for r in timeline.rounds
        if r.added or r.removed or r.changed
    ]
    if changes:
        out.append("<h3>Roster changes during the session</h3>")
        out.append(_table(["Round", "Added", "Removed", "Changed"], changes))

    # scoreboard
    m = board.matrix
    out.append("<h2>Scoreboard</h2>")
    out.append(
        _table(
            ["Designated role (you assigned)", "Excluded", "Merged"],
            [
                [_role("malicious"), m.malicious_excluded, m.malicious_merged],
                [_role("honest"), m.honest_excluded, m.honest_merged],
            ],
        )
    )
    out.append(
        _table(
            ["Rate", "Value", "Counted", "95% interval"],
            [
                _counted_rate("Recall", board.recall, board.recall_count),
                _counted_rate("Precision", board.precision, board.precision_count),
                _counted_rate(
                    "Honest false-positive rate", board.honest_fpr, board.honest_fpr_count
                ),
            ],
        )
    )
    out.append(
        "<p class='muted'>The interval treats every update as independent. Updates of one node in"
        " several rounds are not, so the real uncertainty is larger.</p>"
        f"<p>Time per round: {_ms(board.mean_wall_ms)} on average, {_ms(board.max_wall_ms)} at"
        " most.</p>"
    )
    ymax = max(
        [r.matrix.malicious_excluded + r.matrix.malicious_merged for r in board.rounds]
        + [r.matrix.honest_excluded + r.matrix.honest_merged for r in board.rounds]
        + [1]
    )
    out.append(
        '<div class="charts">'
        f"<figure>{_stacked_chart('Malicious node-rounds per round', board.rounds, 'malicious', ymax)}"
        "<figcaption>Designated malicious, per round</figcaption></figure>"
        f"<figure>{_stacked_chart('Honest node-rounds per round', board.rounds, 'honest', ymax)}"
        "<figcaption>Designated honest, per round</figcaption></figure></div>"
        '<p class="legend muted"><span class="sw-excluded"></span>excluded'
        '<span class="sw-merged"></span>merged · both charts share one scale</p>'
    )
    out.append(
        _table(
            [
                "Round",
                "Malicious excluded",
                "Malicious merged",
                "Honest excluded",
                "Honest merged",
                "Precision",
                "Recall",
                "Honest FPR",
                "Time",
            ],
            [
                [
                    r.round_index,
                    r.matrix.malicious_excluded,
                    r.matrix.malicious_merged,
                    r.matrix.honest_excluded,
                    r.matrix.honest_merged,
                    _pct(r.precision),
                    _pct(r.recall),
                    _pct(r.honest_fpr),
                    _ms(r.wall_ms),
                ]
                for r in board.rounds
            ],
        )
    )
    out.append(f'<p class="muted">{_e(board.definition)}</p>')

    # comparison
    if comparison is not None:
        out.append("<h2>Aggregator comparison</h2>")
        out.append(
            f"<p>Comparison <span class='mono'>{_e(comparison.id)}</span>: {len(comparison.arms)}"
            f" arms on the identical roster and seed ({'checked' if comparison.identical else 'NOT identical'})."
            f" {_e(comparison.note)}</p>"
        )
        real = comparison.mode == "real"
        head = ["Arm", "Firewall", "Malicious merged", "Honest excluded", "Recall", "Honest FPR"]
        if real:
            head += ["Final CTA", "Final ASR"]
        rows = []
        for a in comparison.arms:
            last = a.rounds[-1] if a.rounds else None
            row = [
                _e(a.arm.label),
                "yes" if a.arm.firewall else "no",
                f"{a.matrix.malicious_merged} of {a.matrix.malicious_merged + a.matrix.malicious_excluded}",
                f"{a.matrix.honest_excluded} of {a.matrix.honest_merged + a.matrix.honest_excluded}",
                _pct(a.recall),
                _pct(a.honest_fpr),
            ]
            if real:
                row += [_pct(last.cta if last else None), _pct(last.asr if last else None)]
            rows.append(row)
        out.append(_table(head, rows))
        if real:
            per = []
            for ca in comparison.arms:
                for ar in ca.rounds:
                    per.append([_e(ca.arm.label), ar.round_index, _pct(ar.cta), _pct(ar.asr)])
            out.append("<h3>CTA and ASR after every round</h3>")
            out.append(_table(["Arm", "Round", "CTA", "ASR"], per))

    # gates
    stage1 = [
        float(rec["extra"]["stage1_seconds"])
        for recs in audit.values()
        for rec in recs
        if isinstance(rec.get("extra"), dict) and rec["extra"].get("stage1_seconds") is not None
    ]
    gate_rows = _gates(
        svc.settings.gates_file(), session, board, max(stage1) if stage1 else None, comparison
    )
    out.append("<h2>Benchmark gates this session touches</h2>")
    if gate_rows:
        out.append(
            "<p>Indicative only: the value is this simulated session's, under its own roster. A"
            " gate is measured only by the experiments listed on the Benchmarks page.</p>"
        )
        out.append(_table(["Gate", "Target", "This session", "From", "Target origin"], gate_rows))
    else:
        out.append("<p>None: this session produced no value comparable to a gate.</p>")

    # rounds
    out.append("<h2>Verdicts per round</h2>")
    if session.experiment_id is None:
        out.append(
            "<p>Baseline arm: no firewall ran, so there are no verdicts; every update was"
            " merged.</p>"
        )
    for r in rounds.items:
        out.append(f'<div class="round"><h3>{_e(r.round_id)}</h3>')
        out.append(
            f"<p class='muted'>{r.merged} merged, {r.excluded} excluded · "
            + _e(
                ", ".join(f"{k} {v}" for k, v in sorted(r.verdict_counts.items())) or "no verdicts"
            )
            + f" · {_ms(r.wall_ms)}</p>"
        )
        out.append(
            _table(
                [
                    "Node",
                    "Submitted as",
                    "Designated role",
                    "Attacking",
                    "Verdict",
                    "Stage",
                    "Merged",
                    "Reasons",
                ],
                [
                    [
                        f"<span class='mono'>{_e(n.node_id)}</span>",
                        f"<span class='mono'>{_e(n.submitted_id)}</span>",
                        _role(n.designated_role),
                        "yes" if n.attacking else "no",
                        _e(n.verdict or "-"),
                        _e(n.stage or "-"),
                        "yes" if n.merged else "no",
                        _e(", ".join(n.reasons) or "-"),
                    ]
                    for n in r.nodes
                ],
            )
        )
        out.append("</div>")

    # hashes
    out.append("<h2>Manifest, result and policy hashes</h2>")
    out.append(
        "<p>SHA-256. <i>declared</i>: the hash each update file was declared with in the"
        " round's manifest.</p>"
    )
    for r in rounds.items:
        if r.status != "completed":
            continue
        h = round_hashes(runs_root, session, r.round_id)
        recs = audit.get(r.round_id, [])
        policies = sorted({(str(x.get("policy_version")), str(x.get("policy_hash"))) for x in recs})
        rows = [
            [_e(name), f"<span class='hash'>{_e(sha)}</span>"] for name, sha in h["files"].items()
        ]
        rows += [[_e(f"policy {v}"), f"<span class='hash'>{_e(ph)}</span>"] for v, ph in policies]
        rows += [
            [_e(f"declared {cid}"), f"<span class='hash'>{_e(sha)}</span>"]
            for cid, sha in sorted(h["declared_sha256"].items())
        ]
        out.append(f"<h3>{_e(r.round_id)}</h3>")
        out.append(_table(["What", "SHA-256"], rows))

    out.append("<h2>Software</h2>")
    out.append(
        _table(
            ["Package", "Version"],
            [[_e(k), f"<span class='mono'>{_e(v)}</span>"] for k, v in _versions()],
        )
    )
    out.append(
        f"<footer>Simulated. {_e(SIMULATED)} Print this page (A4) to save it as a PDF.</footer>"
    )
    out.append("</body></html>")
    return "\n".join(out)
