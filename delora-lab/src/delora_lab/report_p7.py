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


def section_matrix(runs: Path, profile: str) -> list[str]:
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
            rs = rows_of(cs, arm)
            if attackers:
                k, n = (sum(int(r[f]) for r in rs) for f in ("excluded_attackers", "n_attackers"))
            else:
                k = sum(int(r["excluded_honest"]) for r in rs)
                n = sum(int(r["n_clients"]) - int(r["n_attackers"]) for r in rs)
            return _short(wilson(k, n))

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
    return [GuardedSection(SECTION_ID, dst, PREREG_ID, partial(section_matrix, runs, name))]


def pending(ids: set[str]) -> list[str]:
    if SECTION_ID in ids:
        return []
    link = f"[prereg](prereg/{PREREG_ID}.md)"
    return [f"## {TITLE}", "", f"_Not run yet: `make matrix` (pre-registered in {link})._", ""]
