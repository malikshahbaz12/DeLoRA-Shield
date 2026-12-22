"""Generated RESULTS sections of phase P2 that run after P2-03 (P2-11).

Each section is guarded by its pre-registration (``delora_lab.prereg``): it is rendered only when
every manifest it reports exists and was created after the pre-registration was frozen;
otherwise :func:`pending` prints a "Not run yet" line naming the make target.
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Any

from delora_lab import expectations
from delora_lab.prereg import GuardedSection

MANIFESTS = Path("docs/results/manifests")


@dataclass(frozen=True)
class Planned:
    """One pre-registered P2 section: its manifests (run folders), prereg and renderer."""

    section_id: str
    title: str
    prereg_id: str
    make: str
    runs: tuple[str, ...]
    render: Callable[[Path], list[str]]


def _load(path: Path) -> Any:
    return json.loads(path.read_text()) if path.exists() else None


def _sync(runs: Path, name: str) -> Path:
    """Copy runs/<name>/manifest.json to docs/results/manifests/<name>.json; return the copy."""
    src, dst = runs / name / "manifest.json", MANIFESTS / f"{name}.json"
    if src.exists():
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    return dst


def _cite(runs: Path, names: tuple[str, ...]) -> str:
    parts = []
    for n in names:
        g = (_load(runs / n / "manifest.json") or {}).get("git", {})
        c = (g.get("commit") or "unknown")[:10]
        dirty = " (dirty tree)" if g.get("dirty") else ""
        parts.append(f"{n} [manifest](manifests/{n}.json) (commit `{c}`{dirty})")
    return ", ".join(parts)


def _iv(d: dict[str, Any] | None, pct: bool = True) -> str:
    """Format an Interval stored as a dict (estimate, low, high, n)."""
    from delora_engine.evaluation.stats import Interval, fmt_interval

    if not d or d.get("estimate") is None:
        return "n/a"
    iv = Interval(
        float(d["estimate"]),
        float(d["low"]) if d.get("low") is not None else math.nan,
        float(d["high"]) if d.get("high") is not None else math.nan,
        int(d["n"]),
    )
    return fmt_interval(iv, pct=pct)


# ----------------------------------------------------------------------------- P2-05


def section_attribution(runs: Path) -> list[str]:
    res = _load(runs / "_attribution_eval" / "heldout_eval.json")
    out = ["## P2-05: attack attribution on held-out rounds", ""]
    if res is None:
        return [*out, "_Not run yet._", ""]
    p = res["pooled"]
    pol = ", ".join(f"{v} (`{h[:12]}`)" for v, h in res["policies"])
    out += [
        f"Pre-registered in [prereg](prereg/p2-05-attribution.md) (ADR-017); "
        f"{_cite(runs, ('_attribution_eval', *res['experiments']))}. Policy {pol}. Rules fitted on "
        f"development seeds 0-2, scored once on held-out seeds 3-5; "
        f"{p['n_client_rounds']} client-rounds. Rows: truth; columns: what the firewall said "
        "(`none` = not flagged).",
        "",
    ]
    cols = list(next(iter(p["confusion"].values())))
    out += ["| truth | " + " | ".join(cols) + " |", "|---" * (len(cols) + 1) + "|"]
    for truth, row in p["confusion"].items():
        out.append(f"| {truth} | " + " | ".join(str(row[c]) for c in cols) + " |")
    out += [
        "",
        "| class | payload recall | payload precision | flagged at all |",
        "|---|---|---|---|",
    ]
    for cls, m in p["classes"].items():
        if cls == "honest":
            continue
        out.append(
            f"| {cls} | {_iv(m['recall'])} | {_iv(m['precision'])} | {_iv(m['flag_recall'])} |"
        )
    out += [
        "",
        f"Honest false-positive rate: {_iv(p['classes']['honest']['false_positive_rate'])}. "
        f"Coordination over flagged attackers: kind right {_iv(p['coordination']['kind_accuracy'])}, "
        f"exact group {_iv(p['coordination']['group_exact'])}.",
        "",
        "| cell | client-rounds | backdoor recall | noise recall | sign-flip recall | honest FPR |",
        "|---|---|---|---|---|---|",
    ]
    for key, c in res["cells"].items():
        cl = c["classes"]
        out.append(
            f"| {key} | {c['n_client_rounds']} | {_iv(cl['backdoor']['recall'])} "
            f"| {_iv(cl['noise']['recall'])} | {_iv(cl['sign_flip']['recall'])} "
            f"| {_iv(cl['honest']['false_positive_rate'])} |"
        )
    return [*out, ""]


# ----------------------------------------------------------------------------- P2-08 / P2-09


def _arm_table(rows: list[dict[str, Any]], arms: list[str]) -> list[str]:
    from delora_engine.evaluation.stats import bootstrap, fmt_interval, wilson

    out = [
        "| attack | ratio | arm | rounds | CTA | ASR | recall | FPR | aggregate s |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for attack in sorted({r["attack"] for r in rows}):
        for ratio in sorted({float(r["ratio"]) for r in rows if r["attack"] == attack}):
            for arm in arms:
                rs = [
                    r
                    for r in rows
                    if r["attack"] == attack and float(r["ratio"]) == ratio and r["arm"] == arm
                ]
                if not rs:
                    continue
                cta = fmt_interval(bootstrap([float(r["cta"]) for r in rs]))
                asr = (
                    fmt_interval(bootstrap([float(r["asr"]) for r in rs]))
                    if rs[0]["asr"] is not None
                    else "-"
                )
                if rs[0]["recall"] is None:
                    rec = fpr = "not applicable"
                else:
                    ea = sum(int(r["excluded_attackers"]) for r in rs)
                    na = sum(int(r["n_attackers"]) for r in rs)
                    eh = sum(int(r["excluded_honest"]) for r in rs)
                    nh = sum(int(r["n_clients"]) - int(r["n_attackers"]) for r in rs)
                    rec, fpr = fmt_interval(wilson(ea, na)), fmt_interval(wilson(eh, nh))
                secs = sum(float(r["aggregate_seconds"]) for r in rs) / len(rs)
                out.append(
                    f"| {attack} | {ratio:g} | {arm} | {len(rs)} | {cta} | {asr} | {rec} "
                    f"| {fpr} | {secs:.2f} |"
                )
    return out


_P2_08 = ("p2_08_compare_backdoor", "p2_08_compare_untargeted")
_P2_09 = ("p2_09_product_backdoor", "p2_09_product_untargeted")


_RULES_NOTE = (
    "The pre-registration states these expectations in words. The rules that judge them "
    "(`delora_lab.expectations`) were written on 2026-12-22, {when}, and are not part of the frozen "
    "file."
)
_DIRTY_NOTE = (
    '"Dirty tree" here means an uncommitted notebook with Colab outputs and generated result files; '
    "no code, policy or configuration differed from the commit."
)
_TIMING_NOTE = (
    "Timing disclosure: other development work ran on the same laptop during {what}, so the "
    "aggregation times are too high. The other columns do not depend on load."
)


def section_baselines(runs: Path) -> list[str]:
    if (runs / "_p2_08_trust" / "manifest.json").exists():
        _sync(runs, "_p2_08_trust")
    rows = [r for n in _P2_08 for r in (_load(runs / n / "results.json") or [])]
    arms = list(dict.fromkeys(r["arm"] for r in rows))
    return [
        "## P2-08: aggregator baselines on identical rounds (held-out)",
        "",
        f"Pre-registered in [prereg](prereg/p2-08-baselines.md) (ADR-015); "
        f"{_cite(runs, _P2_08)}. Every arm aggregates the same round-000 updates of each held-out "
        "variant (seeds 3-5, 20 clients, alpha 0.5, one round). CTA and ASR: mean over seeds with "
        "a percentile bootstrap 95% interval; recall and FPR: clients an arm dropped (weight 0, or "
        "not ALLOWed), pooled over seeds, Wilson 95%. Coordinate-wise arms drop no client. "
        "Multi-Krum assumes f = 8 of 20 and keeps 12; FoolsGold has one round of history; "
        "FLTrust's server update is the class-reference mean (an adaptation, ADR-015).",
        "",
        *_arm_table(rows, arms),
        "",
        _TIMING_NOTE.format(what="part of the noise and sign-flip runs")
        + " Those runs were interrupted on 2026-12-17 and started again from the first round with "
        "the same configuration; the partial output was not used. " + _DIRTY_NOTE,
        "",
        "**Expectations written down before the runs**",
        "",
        *expectations.table(
            expectations.judge_baselines(rows, _load(runs / "_p2_08_trust" / "trust.json"))
        ),
        "",
        _RULES_NOTE.format(
            when="after the runs had finished but before their rows were read (one FedAvg row had been seen)"
        )
        + " One rule was corrected after the rows had been read and before any weight had been "
        "computed: expectation 2 is about FoolsGold's weights, but its first rule counted dropped "
        'clients. FoolsGold dropped none, so that rule gave "did not hold" for the backdoor and '
        '"held" for noise.'
        + (
            f" Weights and trust scores were recomputed from the stored updates: "
            f"{_cite(runs, ('_p2_08_trust',))}."
            if (runs / "_p2_08_trust" / "manifest.json").exists()
            else ""
        ),
        "",
    ]


def section_product(runs: Path) -> list[str]:
    rows = [r for n in _P2_09 for r in (_load(runs / n / "results.json") or [])]
    ref = [
        r
        for n in _P2_08
        for r in (_load(runs / n / "results.json") or [])
        if r["arm"] in ("fedavg", "firewall_trimmed_mean")
    ]
    drop = [float(r["dropped_energy"]) for r in rows if r.get("dropped_energy") is not None]
    arms = ["fedavg", "product_mean_svd", "firewall_trimmed_mean", "firewall_product_mean_svd"]
    return [
        "## P2-09: product-mean SVD with and without the firewall (held-out)",
        "",
        f"Pre-registered in [prereg](prereg/p2-09-product-arm.md) (ADR-015 section 9); "
        f"{_cite(runs, _P2_09)}; FedAvg and firewall + trimmed mean rows from the P2-08 runs on "
        "the same rounds. Factor averaging misses the mean honest product by 22.3% on DistilBERT "
        "E-1 rounds ([audit](p2_09_factor_averaging.json)); the product arm removes that error and "
        f"drops the energy beyond rank 8: {100 * min(drop):.1f}% to {100 * max(drop):.1f}% of the "
        "mean product here."
        if drop
        else "",
        "",
        *_arm_table(rows + ref, arms),
        "",
        _TIMING_NOTE.format(what="these runs") + " " + _DIRTY_NOTE,
        "",
    ]


# ----------------------------------------------------------------------------- P2-10


def section_ablation(runs: Path) -> list[str]:
    res = _load(runs / "_ablation" / "ablation.json")
    out = ["## P2-10: Stage 1 score ablation (held-out)", ""]
    if res is None:
        return [*out, "_Not run yet._", ""]
    out += [
        f"Pre-registered in [prereg](prereg/p2-10-ablation.md); "
        f"{_cite(runs, ('_ablation', *res))}. Each score is its own detector with its "
        "null-calibrated threshold (policy 0.4.0); `all_scores` = any fires (an analysis device, "
        "not a shipped policy). Recall and FPR pooled over seeds, Wilson 95%.",
        "",
    ]
    for exp, cells in res.items():
        keys = list(cells)
        out += [
            f"**{exp}**",
            "",
            "| detector | " + " | ".join(keys) + " |",
            "|---" * (len(keys) + 1) + "|",
        ]
        for det in next(iter(cells.values()))["detectors"]:
            vals = []
            for k in keys:
                d = cells[k]["detectors"][det]
                honest_only = d["tp"] + d["fn"] == 0
                vals.append(
                    f"FPR {_iv(d['fpr'])}"
                    if honest_only
                    else f"recall {_iv(d['recall'])}; FPR {_iv(d['fpr'])}"
                )
            out.append(f"| `{det}` | " + " | ".join(vals) + " |")
        out.append("")
    return [
        *out,
        "**Hypothesis, part by part** (pooled over seeds and ratios)",
        "",
        *expectations.table(expectations.judge_ablation(res)),
        "",
        _RULES_NOTE.format(when="before the re-scoring started") + " " + _DIRTY_NOTE,
        "",
    ]


# ----------------------------------------------------------------------------- wiring


PLANNED: tuple[Planned, ...] = (
    Planned(
        "p2_05_attribution",
        "P2-05: attack attribution on held-out rounds",
        "p2-05-attribution",
        "make p2-05-heldout",
        ("_attribution_eval", "p2_05_attr_backdoor", "p2_05_attr_untargeted"),
        section_attribution,
    ),
    Planned(
        "p2_08_baselines",
        "P2-08: aggregator baselines on identical rounds (held-out)",
        "p2-08-baselines",
        "make p2-08-compare",
        _P2_08,
        section_baselines,
    ),
    Planned(
        "p2_09_product",
        "P2-09: product-mean SVD with and without the firewall (held-out)",
        "p2-09-product-arm",
        "make p2-09-product",
        _P2_09,
        section_product,
    ),
    Planned(
        "p2_10_ablation",
        "P2-10: Stage 1 score ablation (held-out)",
        "p2-10-ablation",
        "make p2-10-ablation",
        ("_ablation", "p2_10_ablation_e2h"),
        section_ablation,
    ),
)


def guarded(runs: Path) -> list[GuardedSection]:
    """Guarded sections whose every manifest exists (synced into docs/results/manifests)."""
    out: list[GuardedSection] = []
    for p in PLANNED:
        ms = [_sync(runs, n) for n in p.runs]
        if not all(m.is_file() for m in ms):
            continue
        out.append(GuardedSection(p.section_id, ms[0], p.prereg_id, partial(p.render, runs)))
        out += [GuardedSection(f"{p.section_id}_{m.stem}", m, p.prereg_id, list) for m in ms[1:]]
    out += _v3_guarded(runs)
    out += _tinyllama_guarded(runs)
    return out


def _tinyllama_sections() -> list[
    tuple[str, str, str, str, tuple[str, ...], Callable[[Path], list[str]]]
]:
    from delora_lab import tinyllama_results as t

    return [
        ("p1_11_tinyllama_backdoor",
         "P1-11: TinyLlama-1.1B QLoRA, backdoor Sybils at 40% (held-out)", t.BACKDOOR_PREREG,
         "P1-11", t.backdoor_runs(), t.section_backdoor),
        ("p2_06_tinyllama_untargeted",
         "P2-06: TinyLlama-1.1B QLoRA, noise and sign-flip at 40% (held-out)",
         t.UNTARGETED_PREREG, "P2-06", t.untargeted_runs(), t.section_untargeted),
    ]  # fmt: skip


def _tinyllama_guarded(runs: Path) -> list[GuardedSection]:
    """TinyLlama sections render once any held-out run has a manifest (the rest are listed)."""
    from delora_lab import tinyllama_results as t

    out: list[GuardedSection] = []
    for sid, _, prereg, _, names, render in _tinyllama_sections():
        ms = [_sync(runs, n) for n in t.reported(runs, names)]
        if not ms:
            continue
        out.append(GuardedSection(sid, ms[0], prereg, partial(render, runs)))
        out += [GuardedSection(f"{sid}_{m.stem}", m, prereg, list) for m in ms[1:]]
    return out


V3_SECTION = "p2_07_v3_protocol"
V3_TITLE = "P2-07: DistilBERT v3 protocol, five rounds with and without the firewall (held-out)"


def _v3_guarded(runs: Path) -> list[GuardedSection]:
    """P2-07 renders from whichever runs are complete (the rest are listed as not complete)."""
    from delora_lab import v3_protocol

    ms = [_sync(runs, n) for n in v3_protocol.manifests(runs)]
    if not ms:
        return []
    render = partial(v3_protocol.section, runs, Path("docs/results/figures"))
    out = [GuardedSection(V3_SECTION, ms[0], v3_protocol.PREREG_ID, render)]
    return out + [
        GuardedSection(f"{V3_SECTION}_{m.stem}", m, v3_protocol.PREREG_ID, list) for m in ms[1:]
    ]


def pending(ids: set[str]) -> list[str]:
    out: list[str] = []
    for p in PLANNED:
        if p.section_id not in ids:
            out += [
                f"## {p.title}",
                "",
                f"_Not run yet: `{p.make}` (pre-registered in [prereg](prereg/{p.prereg_id}.md))._",
                "",
            ]
    for sid, title, prereg, wp, _, _ in _tinyllama_sections():
        if sid not in ids:
            out += [
                f"## {title}",
                "",
                f"_Not run yet: GPU hand-over [{wp}](../process/handover/{wp}.md) (pre-registered "
                f"in [prereg](prereg/{prereg}.md))._",
                "",
            ]
    if V3_SECTION not in ids:
        out += [
            f"## {V3_TITLE}",
            "",
            "_Not run yet: lab-PC hand-over [H5](../process/handover/P2-07.md) (pre-registered in "
            "[prereg](prereg/p2-07-v3-protocol.md))._",
            "",
        ]
    return out
