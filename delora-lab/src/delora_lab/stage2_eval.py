"""Stage 2 held-out evaluation (P3-05, pre-registration ``p3-05-stage2``).

    python -m delora_lab.stage2_eval --heldout     # once, after the pre-registration is frozen

The held-out data are the 20 ``fw`` runs of P2-07 (ratios 0, 0.2, 0.4, 0.6; seeds 10-14; policy
0.3.0 online). Each complete run is re-scored offline, in round order, with the frozen Stage 2
policy (``policies/stage2.yaml``). With no late joiners the merged set, and so every round,
is the same online and offline (ADR-019 consequences). Missing or unfinished runs are listed,
never replaced.

The RESULTS section (``p3_05_stage2``) is rendered from ``runs/_stage2_heldout/stage2_heldout.json``.
Ground truth is read only here (ADR-006).
"""

from __future__ import annotations

import argparse
import json
import statistics
from dataclasses import asdict
from pathlib import Path
from typing import Any

from delora_lab import stage2_fit as sf

PREREG_ID = "p3-05-stage2"
POLICY = "policies/stage2.yaml"
OUT_DIR = "_stage2_heldout"
SECTION_ID = "p3_05_stage2"
TITLE = "P3-05: Stage 2 temporal memory, BLOCK on persistent rings (held-out)"
RATIOS = (0.0, 0.2, 0.4, 0.6)
SEEDS = (10, 11, 12, 13, 14)
C2_MAX_FALSE_BLOCK = 0.01
C3_MIN_RECALL = 0.80


def heldout_name(ratio: float, seed: int) -> str:
    from delora_lab.v3_protocol import run_name

    return run_name("fw", ratio, seed)


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def rescore_heldout(runs: Path, policy_path: str = POLICY) -> Path:
    """Score the held-out runs once with the frozen Stage 2 policy (refuses a draft prereg)."""
    from delora_common.manifest import build_manifest, write_manifest
    from delora_common.policy import load_policy, policy_hash
    from delora_lab.prereg import require_frozen

    require_frozen(PREREG_ID)
    if (runs / OUT_DIR / "stage2_heldout.json").exists():
        raise FileExistsError(
            f"{runs / OUT_DIR} exists: the held-out runs are scored once (evaluation protocol 6)"
        )
    policy = load_policy(policy_path)
    if policy.stage2 is None:
        raise ValueError(f"{policy_path} has no stage2 block")
    rows: list[sf.ClientRound] = []
    missing: list[str] = []
    for ratio in RATIOS:
        for seed in SEEDS:
            exp = runs / heldout_name(ratio, seed)
            if not sf._complete(exp):
                missing.append(exp.name)
                continue
            rows += sf.rescore_run(
                exp, policy, ratio, audit_name="audit_stage2_heldout.jsonl", measurement=False
            )
    out = runs / OUT_DIR
    out.mkdir(parents=True, exist_ok=True)
    doc = {
        "prereg": PREREG_ID,
        "policy": policy_path,
        "policy_version": policy.version,
        "policy_hash": policy_hash(policy),
        "stage2": policy.stage2.model_dump(),
        "missing": missing,
        "rows": [asdict(r) for r in rows],
    }
    path = out / "stage2_heldout.json"
    path.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    m = metrics(rows)
    write_manifest(
        out / "manifest.json",
        build_manifest(
            kind="analysis:stage2-heldout",
            config={"policy": policy_path, "prereg": PREREG_ID},
            seeds={f"held_out_{i}": s for i, s in enumerate(SEEDS)},
            artifacts={"heldout": path},
            results={
                "policy_version": policy.version,
                "client_rounds": len(rows),
                "missing_runs": len(missing),
                **{f"c{i}": m["criteria"][f"C{i}"]["met"] for i in (1, 2, 3)},
            },
        ),
    )
    return path


# ----------------------------------------------------------------------------- metrics


def metrics(rows: list[sf.ClientRound]) -> dict[str, Any]:
    """Every pre-registered metric and criterion from the re-scored rows."""
    from delora_engine.evaluation.stats import wilson

    seqs = sf._sequences(rows)
    per_ratio: dict[float, dict[str, Any]] = {}
    for ratio in RATIOS:
        mine = {k: v for k, v in seqs.items() if v[0].ratio == ratio}
        att = [v for v in mine.values() if v[0].attacker]
        hon = [v for v in mine.values() if not v[0].attacker]
        first: list[int] = []
        for v in att:
            ts = [i for i, r in enumerate(v) if r.verdict == "BLOCK"]
            if ts:
                first.append(int(v[ts[0]].round.rsplit("-", 1)[1]))
        att_rounds = [r for v in att for r in v]
        hon_rounds = [r for v in hon for r in v]
        runs_ = sorted({k[0] for k in mine})
        per_ratio[ratio] = {
            "runs": len(runs_),
            "runs_with_block": sum(
                any(r.verdict == "BLOCK" for v in mine.values() if v[0].run == n for r in v)
                for n in runs_
            ),
            "identity": wilson(len(first), len(att)),
            "client_round": wilson(sum(r.verdict == "BLOCK" for r in att_rounds), len(att_rounds)),
            "false_block": wilson(sum(r.verdict == "BLOCK" for r in hon_rounds), len(hon_rounds)),
            "first_block": first,
            "never": len(att) - len(first),
            "by_round": _by_round(att_rounds, hon_rounds),
        }
    all_hon = [r for v in seqs.values() if not v[0].attacker for r in v]
    pooled_fb = wilson(sum(r.verdict == "BLOCK" for r in all_hon), len(all_hon))
    attacked = [per_ratio[r] for r in RATIOS[1:]]
    c1 = all(p["runs"] == len(SEEDS) and p["runs_with_block"] == p["runs"] for p in attacked)
    c2 = pooled_fb.n > 0 and pooled_fb.estimate <= C2_MAX_FALSE_BLOCK
    c3 = {
        r: per_ratio[r]["identity"].n > 0 and per_ratio[r]["identity"].estimate >= C3_MIN_RECALL
        for r in RATIOS[1:]
    }
    return {
        "per_ratio": per_ratio,
        "pooled_false_block": pooled_fb,
        "criteria": {
            "C1": {
                "met": c1,
                "detail": {
                    r: (per_ratio[r]["runs_with_block"], per_ratio[r]["runs"]) for r in RATIOS[1:]
                },
            },
            "C2": {"met": c2},
            "C3": {"met": all(c3.values()), "detail": c3},
        },
    }


def _by_round(att: list[sf.ClientRound], hon: list[sf.ClientRound]) -> dict[str, tuple[int, ...]]:
    out: dict[str, tuple[int, ...]] = {}
    for rnd in sorted({r.round for r in att + hon}):
        a = [r for r in att if r.round == rnd]
        h = [r for r in hon if r.round == rnd]
        out[rnd] = (
            sum(r.verdict == "BLOCK" for r in a),
            len(a),
            sum(r.verdict in ("QUARANTINE", "BLOCK") for r in a),
            sum(r.verdict == "BLOCK" for r in h),
            len(h),
        )
    return out


# ----------------------------------------------------------------------------- section


def _fmt(iv: Any) -> str:
    from delora_engine.evaluation.stats import fmt_interval

    return str(fmt_interval(iv))


def _met(ok: bool) -> str:
    return "met" if ok else "**not met**"


def figure(rows: list[sf.ClientRound], fig_dir: Path) -> list[Path]:
    """Median persistence per round, honest clients and attackers, one chart per ratio."""
    from delora_engine.evaluation import plots

    out = []
    for ratio in RATIOS:
        series = {}
        for who, flag in (("honest", False), ("attackers", True)):
            xs, ys = [], []
            for rnd in sorted({r.round for r in rows if r.ratio == ratio}):
                v = [
                    r.persistence
                    for r in rows
                    if r.ratio == ratio
                    and r.round == rnd
                    and r.attacker == flag
                    and r.persistence is not None
                ]
                if v:
                    xs.append(float(int(rnd.rsplit("-", 1)[1]) + 1))
                    ys.append(float(statistics.median(v)))
            if xs:
                series[who] = (xs, ys)
        if series:
            out.append(
                plots.line_chart(
                    series,
                    fig_dir / f"p3_05_stage2_persistence_r{ratio:g}.png",
                    title=f"Median Stage 2 persistence per round, Sybil ratio {ratio:g}",
                    xlabel="round",
                    ylabel="cos(H(t-1), x(t))",
                )
            )
    return out


def section(runs: Path, fig_dir: Path | None = None) -> list[str]:
    doc = _json(runs / OUT_DIR / "stage2_heldout.json")
    rows = [sf.ClientRound(**r) for r in doc["rows"]]
    m = metrics(rows)
    s2 = doc["stage2"]
    out = [
        f"## {TITLE}",
        "",
        f"Policy `{doc['policy']}` {doc['policy_version']} (hash `{doc['policy_hash'][:12]}`): "
        f"Stage 2 beta {s2['beta']}, k {s2['k']}, tau_persist {s2['tau_persist']}, fitted on the "
        "development runs only (ADR-019 decision 6). Held-out data: the P2-07 firewall-arm runs, "
        "re-scored offline in round order. BLOCK needs a Stage 1 QUARANTINE in the same round, so "
        "BLOCK recall cannot exceed Stage 1's recall (P2-07 section).",
        "",
    ]
    if doc["missing"]:
        out += [f"Runs missing or not complete (not replaced): {', '.join(doc['missing'])}.", ""]
    out += [
        "| Sybil ratio | runs | runs with a BLOCK | attackers BLOCKed (by identity) | attacker "
        "client-rounds BLOCKed | honest false BLOCK | first BLOCK round (median, range) | never "
        "BLOCKed |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for ratio in RATIOS:
        p = m["per_ratio"][ratio]
        fb = p["first_block"]
        first = f"{statistics.median(fb):g} ({min(fb)}-{max(fb)})" if fb else "n/a"
        out.append(
            f"| {ratio:g} | {p['runs']} | {p['runs_with_block']} | {_fmt(p['identity'])} | "
            f"{_fmt(p['client_round'])} | {_fmt(p['false_block'])} | {first} | {p['never']} |"
        )
    out += [
        "",
        f"Honest false BLOCK pooled over all held-out runs: {_fmt(m['pooled_false_block'])} "
        "(95% Wilson interval).",
        "",
        "Per round (attackers BLOCKed / attacker updates, attackers flagged by Stage 1, honest "
        "BLOCKed / honest updates):",
        "",
        "| Sybil ratio | round | attackers BLOCKed | attackers flagged (Stage 1) | honest BLOCKed |",
        "|---|---|---|---|---|",
    ]
    for ratio in RATIOS:
        for rnd, (b, n, q, hb, hn) in m["per_ratio"][ratio]["by_round"].items():
            out.append(f"| {ratio:g} | {rnd} | {b}/{n} | {q}/{n} | {hb}/{hn} |")
    c = m["criteria"]
    c1d = ", ".join(f"{r:g}: {k}/{n}" for r, (k, n) in c["C1"]["detail"].items())
    c3d = ", ".join(f"{r:g}: {_met(ok)}" for r, ok in c["C3"]["detail"].items())
    out += [
        "",
        "Pre-registered criteria:",
        "",
        f"- C1, at least one BLOCK in every attacked held-out run ({c1d}): {_met(c['C1']['met'])}.",
        f"- C2, pooled honest false BLOCK at most {C2_MAX_FALSE_BLOCK:.0%}: {_met(c['C2']['met'])}.",
        f"- C3, BLOCK recall by identity at least {C3_MIN_RECALL:.0%} at every attacked ratio "
        f"({c3d}): {_met(c['C3']['met'])}.",
        "",
    ]
    if fig_dir is not None and rows:
        figs = figure(rows, fig_dir)
        out += [" ".join(f"![{p.name}](figures/{p.name})" for p in figs), ""]
    return out


def manifests(runs: Path) -> list[str]:
    return [OUT_DIR] if (runs / OUT_DIR / "manifest.json").exists() else []


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--runs", type=Path, default=Path("runs"))
    ap.add_argument("--policy", default=POLICY)
    ap.add_argument("--heldout", action="store_true", help="re-score the held-out runs (once)")
    a = ap.parse_args(argv)
    if a.heldout:
        print(rescore_heldout(a.runs, a.policy))
    else:
        print("\n".join(section(a.runs)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
