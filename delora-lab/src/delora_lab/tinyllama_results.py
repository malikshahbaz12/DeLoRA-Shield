"""TinyLlama results sections (P2-11): the P1-11 backdoor runs and the P2-06 noise and sign-flip runs.

Pre-registrations ``docs/results/prereg/p1-tinyllama-backdoor.md`` and
``p2-tinyllama-untargeted.md``. The runs come from the lab PC or Colab (hand-overs P1-11 and
P2-06), are imported into ``runs/`` with ``delora-admin import-run`` and are only read here.

A run is complete when its manifest exists and it finished every planned round
(``results.rounds_completed == results.rounds_planned``). Incomplete and missing runs are listed
with the rounds they completed; their rounds are reported per seed but left out of the pooled
numbers. The development run (seed 0) is shown separately and labelled as such. Ground truth comes
from each run's ``_labels/`` folder (ADR-006: read by the evaluation only).
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

HELD_OUT = (101, 102, 103)
BACKDOOR_PREREG = "p1-tinyllama-backdoor"
UNTARGETED_PREREG = "p2-tinyllama-untargeted"
CALIBRATION_RUN = "p1_tinyllama_calibration"
REASONS = ("S1:NORM_BOUND", "S1:REF_ALIGNMENT", "S1:COHORT_ALIGNMENT", "S1:SKEW_PROJECTED_PEER")
RECALL_CRITERION = 0.8


def backdoor_run(seed: int) -> str:
    return f"p1_tinyllama_attack-s{seed}"


def untargeted_run(attack: str, seed: int) -> str:
    return f"p2_tinyllama_{attack}-s{seed}"


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


@dataclass(frozen=True)
class RunSummary:
    name: str
    status: str  # complete | unfinished | missing
    rounds_done: int
    rounds_planned: int | None
    tp: int
    fn: int
    fp: int
    tn: int
    rows: tuple[dict[str, Any], ...]  # results rows, one per completed round
    reasons: dict[str, dict[str, int]]  # reason code -> {"attacker": n, "honest": n}
    policy: str | None  # "version (hash12)"
    gpu: str | None
    wall_s: float | None


def summarise(runs: Path, name: str) -> RunSummary:
    exp = runs / name
    state_p = exp / "federated_state.json"
    state = _json(state_p) if state_p.exists() else {"rounds": []}
    man = _json(exp / "manifest.json") if (exp / "manifest.json").exists() else None
    res = (man or {}).get("results", {})
    planned = res.get("rounds_planned")
    done = len(state["rounds"])
    if not exp.exists():
        status = "missing"
    elif man is not None and planned is not None and res.get("rounds_completed") == planned:
        status = "complete"
    else:
        status = "unfinished"
    tp = fn = fp = tn = 0
    labels_by_round: dict[str, dict[str, str]] = {}
    for rd in state["rounds"]:
        rid = rd["row"]["round_id"]
        labels = _json(exp / "_labels" / f"{rid}.json")["labels"]
        labels_by_round[rid] = labels
        ok = set(rd["allowed"])
        for c, lab in labels.items():
            att = lab != "honest"
            tp += att and c not in ok
            fn += att and c in ok
            fp += (not att) and c not in ok
            tn += (not att) and c in ok
    reasons: dict[str, Counter[str]] = {r: Counter() for r in REASONS}
    audit = exp / "audit.jsonl"
    if audit.exists():
        for line in audit.read_text(encoding="utf-8").splitlines():
            rec = json.loads(line)
            lab = labels_by_round.get(rec["round_id"], {}).get(rec["client_id"])
            if lab is None:
                continue  # a round that did not complete
            who = "honest" if lab == "honest" else "attacker"
            for code in {str(x).split(" ")[0] for x in rec.get("reasons", [])}:
                if code in reasons:
                    reasons[code][who] += 1
    pol = None
    if res.get("policy_version"):
        pol = f"{res['policy_version']} (`{str(res.get('policy_hash', ''))[:12]}`)"
    env = res.get("environment") or {}
    return RunSummary(
        name, status, done, planned, tp, fn, fp, tn,
        tuple(dict(rd["row"]) for rd in state["rounds"]),
        {k: dict(v) for k, v in reasons.items()}, pol, env.get("gpu"),
        ((man or {}).get("timing_s") or {}).get("wall"),
    )  # fmt: skip


def _wilson(k: int, n: int) -> str:
    from delora_engine.evaluation.stats import fmt_interval, wilson

    return fmt_interval(wilson(k, n)) if n else "n/a"


def _pct(x: Any) -> str:
    return f"{float(x):.1%}" if x is not None else "n/a"


def _run_table(summaries: list[RunSummary], *, asr: bool) -> list[str]:
    head = "| run | status | rounds | policy | recall | honest FPR | final CTA |"
    head += " final ASR |" if asr else ""
    sep = "|---" * (8 if asr else 7) + "|"
    out = [head, sep]
    for s in summaries:
        last = s.rows[-1] if s.rows else {}
        rounds = f"{s.rounds_done}/{s.rounds_planned if s.rounds_planned is not None else '?'}"
        line = (
            f"| `{s.name}` | {s.status} | {rounds} | {s.policy or 'n/a'} | "
            f"{_wilson(s.tp, s.tp + s.fn)} | {_wilson(s.fp, s.fp + s.tn)} | {_pct(last.get('cta'))} |"
        )
        out.append(line + (f" {_pct(last.get('asr'))} |" if asr else ""))
    return out


def _pooled(summaries: list[RunSummary]) -> tuple[int, int, int, int]:
    done = [s for s in summaries if s.status == "complete"]
    return (sum(s.tp for s in done), sum(s.fn for s in done), sum(s.fp for s in done),
            sum(s.tn for s in done))  # fmt: skip


def _criterion(summaries: list[RunSummary]) -> str:
    tp, fn, fp, tn = _pooled(summaries)
    n_done = sum(s.status == "complete" for s in summaries)
    if tp + fn == 0:
        return "- Recall of at least 80% (pooled held-out seeds): not evaluable (no complete run)."
    rec = tp / (tp + fn)
    verdict = "met" if rec >= RECALL_CRITERION else "NOT MET"
    return (
        f"- Pooled over {n_done} complete held-out run(s): recall {_wilson(tp, tp + fn)}, honest "
        f"FPR {_wilson(fp, fp + tn)}. Recall of at least 80%: {verdict}."
    )


def _per_round(summaries: list[RunSummary], *, asr: bool) -> list[str]:
    out = ["| run | round | CTA | " + ("ASR | " if asr else "") + "false-trigger rate | "
           "simulate s | firewall s | peak GPU memory |",
           "|---|---|---|" + ("---|" if asr else "") + "---|---|---|---|"]  # fmt: skip
    for s in summaries:
        for row in s.rows:
            mem = row.get("peak_gpu_bytes")
            out.append(
                f"| `{s.name}` | {int(row['round']) + 1} | {_pct(row.get('cta'))} | "
                + (f"{_pct(row.get('asr'))} | " if asr else "")
                + f"{_pct(row.get('ftr'))} | {float(row.get('simulate_s', 0)):.0f} | "
                f"{float(row.get('firewall_s', 0)):.1f} | "
                f"{'n/a' if mem is None else f'{mem / 2**30:.2f} GiB'} |"
            )
    return out


def _hardware(summaries: list[RunSummary]) -> str:
    gpus = sorted({s.gpu for s in summaries if s.gpu})
    walls = [f"`{s.name}` {s.wall_s / 3600:.1f} h" for s in summaries if s.wall_s]
    return f"GPU: {', '.join(gpus) or 'n/a'}. Wall time: {', '.join(walls) or 'n/a'}."


def section_backdoor(runs: Path) -> list[str]:
    held = [summarise(runs, backdoor_run(s)) for s in HELD_OUT]
    dev = summarise(runs, backdoor_run(0))
    out = [
        "## P1-11: TinyLlama-1.1B QLoRA, backdoor Sybils at 40% (held-out)",
        "",
        f"Pre-registered in [prereg](prereg/{BACKDOOR_PREREG}.md). Thresholds from the clean "
        f"calibration run `{CALIBRATION_RUN}` only; held-out seeds {', '.join(map(str, HELD_OUT))}, "
        "each run once. Client rates pooled over rounds (and over complete runs for the pooled "
        "line) with 95% Wilson intervals; an incomplete run is shown but not pooled.",
        "",
        *_run_table(held, asr=True),
        "",
        _criterion(held),
        "",
        *_per_round(held, asr=True),
        "",
        _hardware(held),
        "",
    ]
    if dev.status != "missing":
        out += ["Development run (seed 0, used only to check the pipeline; not a result):", ""]
        out += [*_run_table([dev], asr=True), ""]
    return out


def section_untargeted(runs: Path) -> list[str]:
    out = [
        "## P2-06: TinyLlama-1.1B QLoRA, noise and sign-flip at 40% (held-out)",
        "",
        f"Pre-registered in [prereg](prereg/{UNTARGETED_PREREG}.md). Calibrated TinyLlama policy "
        "with the ADR-021 checks; held-out seeds "
        f"{', '.join(map(str, HELD_OUT))} per attack, each run once; 95% Wilson intervals.",
        "",
    ]
    for attack in ("noise", "sign_flip"):
        sums = [summarise(runs, untargeted_run(attack, s)) for s in HELD_OUT]
        out += [f"### {attack}", "", *_run_table(sums, asr=False), "", _criterion(sums), ""]
        out += ["| reason | attackers | honest |", "|---|---|---|"]
        for code in REASONS:
            a = sum(s.reasons[code].get("attacker", 0) for s in sums)
            h = sum(s.reasons[code].get("honest", 0) for s in sums)
            out.append(f"| `{code}` | {a} | {h} |")
        out += ["", *_per_round(sums, asr=False), "", _hardware(sums), ""]
    return out


def backdoor_runs() -> tuple[str, ...]:
    return tuple(backdoor_run(s) for s in HELD_OUT)


def untargeted_runs() -> tuple[str, ...]:
    return tuple(untargeted_run(a, s) for a in ("noise", "sign_flip") for s in HELD_OUT)


def reported(runs: Path, names: tuple[str, ...]) -> list[str]:
    """Runs of ``names`` that have a manifest (complete or not), in order."""
    return [n for n in names if (runs / n / "manifest.json").exists()]
