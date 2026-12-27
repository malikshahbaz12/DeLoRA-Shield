"""RESULTS section of phase P7: the evaluation matrix (P7-01), guarded by ``p7-01-matrix``.

It renders from ``runs/_matrix/<profile>/matrix.json``: the full profile once it is complete,
otherwise the reduced one.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from functools import partial
from pathlib import Path
from typing import Any

from delora_lab.expectations import judge_matrix, table
from delora_lab.prereg import GuardedSection
from delora_lab.report_p2 import MANIFESTS
from delora_lab.report_p3 import FIGURES

SECTION_ID = "p7_01_matrix"
PREREG_ID = "p7-01-matrix"
TITLE = "P7-01: every attack against every aggregation method (held-out)"
METHODS = {
    "fedavg": "FedAvg",
    "median": "median",
    "trimmed_mean": "trimmed mean",
    "krum": "Multi-Krum",
    "foolsgold": "FoolsGold",
    "fltrust": "FLTrust",
    "product_mean_svd": "product mean",
    "firewall_trimmed_mean": "firewall, trimmed mean",
    "firewall_product_mean_svd": "firewall, product mean",
}
ATTACKS = {
    "none": "no attack",
    "backdoor": "backdoor",
    "noise": "noise",
    "sign_flip": "reversed updates",
    "adaptive_sybil": "adaptive ring",
}

#: The label mix that every earlier experiment used; the others are shown beside it.
USUAL_ALPHA = 0.5

Condition = tuple[str, float, float]
Cells = list[dict[str, Any]]


def _short(iv: Any) -> str:
    if not iv.n:
        return "-"
    return f"{100 * iv.estimate:.1f}% [{100 * iv.low:.1f}, {100 * iv.high:.1f}]"


def _name(c: Condition) -> str:
    attack, ratio, alpha = c
    share = f" {ratio:.0%}," if ratio else ","
    return f"{ATTACKS[attack]}{share} alpha {alpha:g}"


def _table(
    first: str, columns: Iterable[str], rows: Iterable[tuple[Condition, Iterable[str]]]
) -> list[str]:
    head = [first, *columns]
    out = ["| " + " | ".join(head) + " |", "|---" * len(head) + "|"]
    return [*out, *(f"| {_name(c)} | " + " | ".join(cells) + " |" for c, cells in rows), ""]


def _left_out(rows: list[dict[str, Any]], *, attackers: bool) -> Any:
    from delora_engine.evaluation.stats import wilson

    if attackers:
        k, n = (sum(int(r[f]) for r in rows) for f in ("excluded_attackers", "n_attackers"))
    else:
        k = sum(int(r["excluded_honest"]) for r in rows)
        n = sum(int(r["n_clients"]) - int(r["n_attackers"]) for r in rows)
    return wilson(k, n)


def figures(cells: Cells, fig_dir: Path, draw: Callable[..., Path] | None = None) -> list[Path]:
    """The two sides of each method: what gets through, and which honest clients it costs."""
    from delora_engine.evaluation import plots
    from delora_engine.evaluation.stats import bootstrap

    draw = draw or plots.dot_chart
    present = {r["arm"] for c in cells for r in c["arms"]}
    arms = sorted((a for a in METHODS if a in present), key=lambda a: "firewall" not in a)
    strong = [METHODS[a] for a in arms if "firewall" in a]

    def panel(
        at: list[dict[str, Any]], of: Callable[[list[dict[str, Any]]], Any]
    ) -> dict[str, Any]:
        out = {}
        for arm in arms:
            rows = [r for c in at for r in c["arms"] if r["arm"] == arm]
            if rows and (iv := of(rows)) is not None:
                out[METHODS[arm]] = (iv.estimate, iv.low, iv.high)
        return out

    def success(rows: list[dict[str, Any]]) -> Any:
        return bootstrap([float(r["asr"]) for r in rows])

    def honest(rows: list[dict[str, Any]]) -> Any:
        whole_clients = rows[0]["excluded_honest"] is not None
        # both firewall methods share one set of verdicts, so one row stands for them
        if not whole_clients or rows[0]["arm"] == "firewall_product_mean_svd":
            return None
        return _left_out(rows, attackers=False)

    ring: dict[tuple[bool, float, float], Cells] = {}
    for c in cells:
        alpha, ratio = float(c["alpha"]), float(c["ratio"])
        if c["attack"] == "backdoor" and (alpha == USUAL_ALPHA or ratio == 0.4):
            ring.setdefault((alpha != USUAL_ALPHA, alpha, ratio), []).append(c)
    plain = [c for c in cells if c["attack"] == "none" and float(c["alpha"]) == USUAL_ALPHA]
    names = {
        k: f"{k[2]:.0%} attackers" + (f",\nalpha {k[1]:g}" if k[0] else "") for k in sorted(ring)
    }
    usual = [k for k in names if not k[0]]
    return [
        draw(
            [(names[k], panel(ring[k], success)) for k in names],
            fig_dir / "matrix_attack_success.png",
            title="Success of the backdoor after one round",
            xlabel="triggered texts put into the attacker's class (mean of the seeds, 95% interval)",
            strong=strong,
        ),
        draw(
            [
                ("no attack", panel(plain, honest)),
                *((names[k], panel(ring[k], honest)) for k in usual),
            ],
            fig_dir / "matrix_honest_left_out.png",
            title="Honest clients left out",
            xlabel="share of the honest clients (pooled over the seeds, 95% interval)",
            strong=strong,
        ),
    ]


def section_matrix(runs: Path, profile: str, fig_dir: Path | None = None) -> list[str]:
    from delora_engine.evaluation.attribution import class_metrics, true_class
    from delora_engine.evaluation.stats import bootstrap, wilson

    whole = json.loads((runs / "_matrix" / profile / "matrix.json").read_text(encoding="utf-8"))
    cells: Cells = whole["cells"]
    arms: list[str] = whole["arms"]
    by: dict[Condition, Cells] = {}
    for c in sorted(
        cells, key=lambda c: (list(ATTACKS).index(c["attack"]), c["alpha"], c["ratio"])
    ):
        by.setdefault((c["attack"], float(c["ratio"]), float(c["alpha"])), []).append(c)

    def rows_of(cs: Cells, arm: str) -> list[dict[str, Any]]:
        return [r for c in cs for r in c["arms"] if r["arm"] == arm]

    def mean(key: str) -> Callable[[Cells, str], str]:
        return lambda cs, arm: _short(bootstrap([float(r[key]) for r in rows_of(cs, arm)]))

    def dropped(attackers: bool) -> Callable[[Cells, str], str]:
        def cell(cs: Cells, arm: str) -> str:
            return _short(_left_out(rows_of(cs, arm), attackers=attackers))

        return cell

    def grid(
        first: str, of: Callable[[Cells, str], str], conditions: list[Condition], which: list[str]
    ) -> list[str]:
        rows = ((c, [of(by[c], a) for a in which]) for c in conditions)
        return _table(first, (METHODS[a] for a in which), rows)

    # both firewall methods share one set of verdicts, so one column stands for them
    dropping = [a for a in arms if rows_of(cells, a)[0]["excluded_honest"] is not None]
    seen_firewall = [a for a in dropping if a.startswith("firewall_")]
    dropping = [a for a in dropping if a not in seen_firewall[1:]]
    backdoors = [c for c in by if true_class(c[0]) == "backdoor"]
    attacked = [c for c in by if c[0] != "none"]
    earlier = sum(len(c["rows_from"]) for c in cells)
    seeds = sorted({int(c["seed"]) for c in cells})
    versions = {
        str(r["policy_version"]) for c in cells for r in c["arms"] if r.get("policy_version")
    }
    drawn = [f"![{p.name}](figures/{p.name})" for p in figures(cells, fig_dir)] if fig_dir else []
    pictures = {i: [link, ""] for i, link in enumerate(drawn)}
    out = [
        f"## {TITLE}",
        "",
        f"Pre-registered in [prereg](prereg/{PREREG_ID}.md); profile `{profile}`: {len(cells)} rounds "
        f"(seeds {', '.join(map(str, seeds))}) under {len(arms)} methods, "
        f"[manifest](manifests/matrix_{profile}.json), which holds the hash of the manifest of every "
        f"round. Of the {len(cells) * len(arms)} figures {earlier} were measured before, under their own "
        "pre-registrations (P2-08, P2-09), and are taken over unchanged. In each round every method gets "
        f"the same updates. The firewall is policy {', '.join(sorted(versions)) or 'n/a'}. One round per "
        "cell, so nothing here says what happens over many rounds. Accuracy and attack success: mean over "
        "the seeds with a percentile bootstrap 95% interval; shares of clients: pooled, Wilson 95%.",
        "",
        "**Success of the backdoor (lower is better)**",
        "",
        *grid("round", mean("asr"), backdoors, arms),
        *pictures.get(0, []),
        "**Accuracy of the merged model on clean texts (higher is better)**",
        "",
        *grid("round", mean("cta"), list(by), arms),
        "**Attackers left out (higher is better).** FedAvg, median, trimmed mean and product mean leave "
        "nobody out.",
        "",
        *grid("round", dropped(True), attacked, dropping),
        "**Honest clients left out (lower is better)**",
        "",
        *grid("round", dropped(False), list(by), dropping),
        *pictures.get(1, []),
    ]
    policy = cells[0]["attribution"]["policy_version"]
    rows = []
    for condition in attacked:
        total: dict[str, dict[str, int]] = {}
        for cell in by[condition]:
            for truth, said in cell["attribution"]["confusion"].items():
                for name, n in said.items():
                    total.setdefault(truth, {}).setdefault(name, 0)
                    total[truth][name] += n
        m, honest = class_metrics(total), class_metrics(total)["honest"]
        own = m[true_class(condition[0])]
        kinds = [cell["attribution"]["coordination"]["kind_accuracy"] for cell in by[condition]]
        ring = wilson(sum(k["right"] for k in kinds), sum(k["of"] for k in kinds))
        rows.append(
            (
                condition,
                [
                    *(_short(own[k]) for k in ("flag_recall", "recall", "precision")),
                    _short(ring),
                    _short(honest["false_positive_rate"]),
                ],
            )
        )
    out += [
        f"**What the firewall says about the attack (policy {policy})**, which has the two extra checks and "
        "the rules that name an attack. Named right: the attackers whose attack it named, of all "
        "attackers. Ring or lone: of the flagged attackers.",
        "",
        *_table(
            "round",
            ("attackers flagged", "named right", "of those named so, right", "ring or lone right",
             "honest clients flagged"),
            rows,
        ),
        "**Expectations written down before the new rounds were measured**",
        "",
        *table(judge_matrix(cells)),
        "",
    ]  # fmt: skip
    return out


def _profile(runs: Path) -> str | None:
    whole = (n for n in ("full", "reduced") if (runs / "_matrix" / n / "manifest.json").is_file())
    return next(whole, None)


def guarded(runs: Path) -> list[GuardedSection]:
    name = _profile(runs)
    if name is None:
        return []
    src, dst = runs / "_matrix" / name / "manifest.json", MANIFESTS / f"matrix_{name}.json"
    dst.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    return [
        GuardedSection(SECTION_ID, dst, PREREG_ID, partial(section_matrix, runs, name, FIGURES))
    ]


def pending(ids: set[str]) -> list[str]:
    if SECTION_ID in ids:
        return []
    link = f"[prereg](prereg/{PREREG_ID}.md)"
    return [f"## {TITLE}", "", f"_Not run yet: `make matrix` (pre-registered in {link})._", ""]
