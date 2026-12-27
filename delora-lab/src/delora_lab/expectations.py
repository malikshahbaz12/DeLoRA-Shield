"""Marks the written expectations of a pre-registration as held or not held (P2-08, P2-10, P7-01).

The pre-registrations ``p2-08-baselines`` and ``p2-10-ablation`` state expectations in words and
promise a mark for each. The rules below turn those words into checks. They were written on
2026-12-22, after the P2-08 runs had finished but before their rows were read (one FedAvg row had been seen), and before the P2-10
re-scoring had started. They are not part of the frozen files, and the report says so.

One rule was corrected after the P2-08 rows had been read and before any FoolsGold weight had been
computed: expectation 2 says FoolsGold *down-weights* attackers, but the first rule counted *dropped*
clients (weight 0). It now compares weights; the outcome of the first rule stays in the evidence.

Two terms are used throughout:

* *pooled*: counts summed over seeds (and over ratios where stated);
* *separates*: the Wilson 95% interval of the attackers' rate lies above that of the honest clients.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

#: "Trust near 0" (P2-08, expectation 3): no client above this trust score in any round.
TRUST_NEAR_ZERO = 0.1
KRUM_DROPPED = 8  # n - m = 20 - 12, fixed in the pre-registration
SCORES = (
    "peer",
    "spectral",
    "projected_peer",
    "norm_bound",
    "ref_alignment",
    "cohort_alignment",
)

Rows = Iterable[Mapping[str, Any]]


@dataclass(frozen=True)
class Mark:
    """One part of an expectation. ``held`` is None when the stored data cannot answer it."""

    text: str
    held: bool | None
    evidence: str


def _pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def _rates(rows: Rows) -> tuple[Any, Any]:
    """(dropped attackers, dropped honest clients) as pooled Wilson intervals."""
    from delora_engine.evaluation.stats import wilson

    rs = list(rows)
    att = sum(int(r["n_attackers"]) for r in rs)
    hon = sum(int(r["n_clients"]) - int(r["n_attackers"]) for r in rs)
    return (
        wilson(sum(int(r["excluded_attackers"]) for r in rs), att),
        wilson(sum(int(r["excluded_honest"]) for r in rs), hon),
    )


def _mean_weights(trust: Mapping[str, Any], attack: str) -> list[tuple[float, float, float]]:
    """(ratio, attackers' mean, honest mean) of the FoolsGold weights, pooled over seeds."""
    cells: dict[float, tuple[list[float], list[float]]] = {}
    for rnd in trust["rounds"]:
        if rnd["attack"] != attack:
            continue
        att, hon = cells.setdefault(float(rnd["ratio"]), ([], []))
        for cid, w in rnd["foolsgold"].items():
            (att if cid in rnd["attackers"] else hon).append(float(w))
    return [(r, sum(a) / len(a), sum(h) / len(h)) for r, (a, h) in sorted(cells.items())]


def judge_baselines(rows: Rows, trust: Mapping[str, Any] | None) -> list[Mark]:
    """Expectations 1 to 3 of ``p2-08-baselines``. ``trust``: output of ``delora_lab.trust``."""
    rows = list(rows)
    by_arm: dict[str, list[Mapping[str, Any]]] = {}
    for r in rows:
        by_arm.setdefault(str(r["arm"]), []).append(r)
    marks: list[Mark] = []

    krum = by_arm.get("krum", [])
    dropped = [int(r["excluded_attackers"]) + int(r["excluded_honest"]) for r in krum]
    at60 = [r for r in krum if float(r["ratio"]) == 0.6]
    at20 = [r for r in krum if float(r["ratio"]) == 0.2]
    full = sum(int(r["excluded_attackers"]) == int(r["n_attackers"]) for r in at60)
    some = sum(int(r["excluded_honest"]) >= 1 for r in at20)
    marks += [
        Mark(
            "1. Multi-Krum keeps 12 of 20 clients every round",
            bool(krum) and set(dropped) == {KRUM_DROPPED},
            f"dropped per round: {sorted(set(dropped))} in {len(krum)} rounds",
        ),
        Mark(
            "1. Multi-Krum cannot drop every attacker at 60%",
            bool(at60) and full == 0,
            f"every attacker dropped in {full} of {len(at60)} rounds",
        ),
        Mark(
            "1. Multi-Krum drops at least one honest client at 20%",
            bool(at20) and some == len(at20),
            f"in {some} of {len(at20)} rounds",
        ),
    ]

    fg = by_arm.get("foolsgold", [])
    for attack, text, lower_expected in (
        ("backdoor", "2. FoolsGold down-weights backdoor attackers more than honest clients", True),
        ("noise", "2. FoolsGold does not separate noise attackers", False),
    ):
        text += " (mean weight lower for attackers at every ratio)" if lower_expected else ""
        if trust is None:
            marks.append(Mark(text, None, "weights not computed yet (`make p2-08-trust`)"))
            continue
        lower, notes = [], []
        for ratio, a, h in _mean_weights(trust, attack):
            lower.append(a < h)
            notes.append(f"{ratio:g}: {a:.3f} against {h:.3f}")
        n_att = sum(int(r["excluded_attackers"]) for r in fg if r["attack"] == attack)
        n_hon = sum(int(r["excluded_honest"]) for r in fg if r["attack"] == attack)
        marks.append(
            Mark(
                text,
                bool(lower) and all(lower) == lower_expected,
                "mean weight of attackers against honest, "
                + "; ".join(notes)
                + f". Dropped (weight 0): {n_att} attackers, {n_hon} honest",
            )
        )

    if trust is None:
        marks.append(
            Mark(
                "3. FLTrust gives trust near 0 to every client",
                None,
                "trust scores not computed yet (`make p2-08-trust`)",
            )
        )
    else:
        values = [float(v) for rnd in trust["rounds"] for v in rnd["trust"].values()]
        marks.append(
            Mark(
                "3. FLTrust gives trust near 0 to every client",
                max(values) <= TRUST_NEAR_ZERO,
                f"highest trust {max(values):.3f}, mean {sum(values) / len(values):.3f}, "
                f"{len(values)} client scores; near 0 means at most {TRUST_NEAR_ZERO:g}",
            )
        )
    ft = by_arm.get("fltrust", [])
    related = []
    cells_ft = sorted({(str(r["attack"]), float(r["ratio"])) for r in ft})
    for attack, ratio in cells_ft:
        a, h = _rates(r for r in ft if r["attack"] == attack and float(r["ratio"]) == ratio)
        if a.low > h.high or h.low > a.high:
            related.append(
                f"{attack} {ratio:g} ({_pct(a.estimate)} against {_pct(h.estimate)} honest)"
            )
    marks.append(
        Mark(
            "3. FLTrust's exclusions are not related to the attack",
            bool(cells_ft) and not related,
            "attackers and honest clients dropped at different rates in: " + ", ".join(related)
            if related
            else f"intervals overlap in all {len(cells_ft)} cells",
        )
    )
    return marks


def _pool(cells: Iterable[Mapping[str, Any]], detector: str) -> dict[str, int]:
    out = {"tp": 0, "fn": 0, "fp": 0, "tn": 0}
    for cell in cells:
        for k in out:
            out[k] += int(cell["detectors"][detector][k])
    return out


def _recall(c: Mapping[str, int]) -> float:
    n = c["tp"] + c["fn"]
    return c["tp"] / n if n else 0.0


def judge_ablation(res: Mapping[str, Mapping[str, Any]]) -> list[Mark]:
    """The hypothesis of ``p2-10-ablation``, part by part, pooled over seeds and ratios."""
    from delora_engine.evaluation.stats import wilson

    by_ratio: dict[str, list[tuple[str, Mapping[str, Any]]]] = {}
    for exp in res.values():
        for key, cell in exp.items():
            attack_name, ratio_name = key.rsplit("-r", 1)
            by_ratio.setdefault(attack_name, []).append((ratio_name, cell))
    cells = {a: [cell for _, cell in rcs] for a, rcs in by_ratio.items()}

    def separates(attack: str, score: str) -> bool:
        c = _pool(cells[attack], f"only_{score}")
        return bool(
            wilson(c["tp"], c["tp"] + c["fn"]).low > wilson(c["fp"], c["fp"] + c["tn"]).high
        )

    marks: list[Mark] = []
    for attack, score, label in (
        ("backdoor", "projected_peer", "backdoor ring"),
        ("noise", "norm_bound", "noise"),
    ):
        if attack not in cells:
            marks.append(Mark(f"`{score}` catches the {label}", None, f"no {attack} rounds"))
            continue
        alone = {s: _recall(_pool(cells[attack], f"only_{s}")) for s in SCORES}
        others = max(v for s, v in alone.items() if s != score)
        marks.append(
            Mark(
                f"`{score}` alone catches the {label}: highest recall of the six scores, and it "
                "separates attackers from honest clients",
                alone[score] > others and separates(attack, score),
                ", ".join(f"{s} {_pct(v)}" for s, v in alone.items())
                + f"; `{score}` by ratio: "
                + ", ".join(
                    f"{ratio} {_pct(_recall(cell['detectors'][f'only_{score}']))}"
                    for ratio, cell in sorted(by_ratio[attack])
                ),
            )
        )
        base = _recall(_pool(cells[attack], "all_scores"))
        loss = {s: base - _recall(_pool(cells[attack], f"without_{s}")) for s in SCORES}
        rest = max(v for s, v in loss.items() if s != score)
        marks.append(
            Mark(
                f"Removing `{score}` lowers {attack} recall the most",
                loss[score] > rest,
                f"recall of all scores {_pct(base)}; loss when removed: "
                + ", ".join(f"{s} {100 * v:.1f} points" for s, v in loss.items()),
            )
        )
    if "sign_flip" in cells:
        hits = [s for s in SCORES if separates("sign_flip", s)]
        marks.append(
            Mark(
                "No score catches sign-flip",
                not hits,
                "separates attackers from honest clients: " + (", ".join(hits) or "none"),
            )
        )
    bad = []
    for exp_name, exp in res.items():
        for key, cell in exp.items():
            d = cell["detectors"]
            bad += [
                f"{exp_name} {key} {s}"
                for s in SCORES
                if d["all_scores"]["fp"] - d[f"without_{s}"]["fp"] > d[f"only_{s}"]["fp"]
            ]
    marks.append(
        Mark(
            "Removing a score never lowers false positives by more than that score's own",
            not bad,
            "true by construction for a union of scores"
            if not bad
            else "fails in " + "; ".join(bad),
        )
    )
    return marks


def judge_matrix(cells: Iterable[Mapping[str, Any]]) -> list[Mark]:
    """Expectations 1 to 5 of ``p7-01-matrix``. These rules are part of what was committed with the
    pre-registration, before the new rounds were measured."""
    cs = list(cells)

    def rows(attack: str, arm: str, **at: float) -> list[Mapping[str, Any]]:
        return [
            r
            for c in cs
            if c["attack"] == attack and all(float(c[k]) == v for k, v in at.items())
            for r in c["arms"]
            if r["arm"] == arm
        ]

    def asr(arm: str, alpha: float) -> float | None:
        found = [float(r["asr"]) for r in rows("backdoor", arm, ratio=0.4, alpha=alpha)]
        return sum(found) / len(found) if found else None

    def lower(alpha: float, other: float | None) -> tuple[bool | None, str]:
        """Is the firewall's attack success at most ``other``?"""
        with_it = asr("firewall_trimmed_mean", alpha)
        if with_it is None or other is None:
            return None, "no rounds"
        return with_it <= other, f"attack success {_pct(with_it)} and {_pct(other)}"

    guarded, plain = rows("none", "firewall_trimmed_mean"), rows("none", "trimmed_mean")
    out = sum(int(r["excluded_honest"]) for r in guarded)
    apart = [abs(float(a["cta"]) - float(b["cta"])) for a, b in zip(guarded, plain, strict=False)]
    krum = [int(r["excluded_honest"]) for r in rows("none", "krum")]
    _, trust = _rates(rows("none", "fltrust"))
    less, passed = lower(0.1, asr("firewall_trimmed_mean", 0.5))
    not_worse, alone = lower(0.1, asr("trimmed_mean", 0.1))
    return [
        Mark(
            "1. Without an attack the firewall leaves nobody out, so its accuracy is that of trimmed mean alone",
            out == 0 and max(apart) == 0 if apart else None,
            f"{out} honest clients left out in {len(guarded)} rounds; largest difference in accuracy "
            f"{_pct(max(apart, default=0.0))}",
        ),
        Mark(
            f"2. Without an attack Multi-Krum leaves out {KRUM_DROPPED} honest clients in every round",
            all(n == KRUM_DROPPED for n in krum) if krum else None,
            f"left out per round: {', '.join(map(str, krum)) or 'no rounds'}",
        ),
        Mark(
            "3. Without an attack FLTrust leaves out at least a quarter of the honest clients",
            trust.estimate >= 0.25 if trust.n else None,
            f"{_pct(trust.estimate)} of {trust.n}" if trust.n else "no rounds",
        ),
        Mark(
            "4. With 40% attackers more of the backdoor passes the firewall at alpha 0.1 than at alpha 0.5",
            None if less is None else not less,
            passed,
        ),
        Mark(
            "5. At alpha 0.1 the firewall with trimmed mean is still not worse than trimmed mean alone",
            not_worse,
            alone,
        ),
    ]


def table(marks: Iterable[Mark]) -> list[str]:
    words = {True: "held", False: "**did not hold**", None: "not judged"}
    return [
        "| Expectation | Outcome | Evidence |",
        "|---|---|---|",
        *(f"| {m.text} | {words[m.held]} | {m.evidence} |" for m in marks),
    ]
