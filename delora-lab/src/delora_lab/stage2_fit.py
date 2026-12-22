"""Stage 2 parameter fit on development runs (P3-05, ADR-019 decision 6).

    python -m delora_lab.stage2_fit --runs runs --write-policy policies/stage2.yaml --version 0.9.0

Procedure (fixed in ADR-019 before any run):

1. The development runs are the 12 federated DistilBERT runs ``p3_05_s2dev_r{0,0.2,0.4,0.6}-s{20,
   21,22}`` (P2-07 ``fw`` setup, policy 0.3.0 online). Every one must be complete.
2. For each ``beta`` in {0.5, 0.7, 0.9} re-score every run offline, in round order, with a
   measurement policy: the base policy plus ``stage2: {beta, k: 1, tau_persist: 1.0}``. A
   threshold of 1.0 never BLOCKs, so the records carry each client's persistence ``p_i(t)`` and
   Stage 1 decision. The memory depends only on ``beta``, so k and the threshold are applied
   afterwards to the recorded sequences.
3. ``tau_persist(beta)`` = 99th percentile of the honest clients' ``p_i(t)`` over rounds t >= 1
   and all ratios, + 0.02, capped at 0.99.
4. For each ``beta`` and k in {1, 2, 3}: honest false BLOCKs (client-rounds) and the share of
   attacker identities BLOCKed by the last round.
5. Choose the pair with zero development false BLOCKs and the highest attacker BLOCK share. Break
   ties with the smaller k, then the larger beta. If none has zero, choose the fewest false BLOCKs
   (then the same order) and report it.

Ground truth (``_labels``) is read here, in evaluation code, never by the engine (ADR-006).
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np

PREREG_ID = "p3-05-stage2"
BETAS = (0.5, 0.7, 0.9)
KS = (1, 2, 3)
RATIOS = (0.0, 0.2, 0.4, 0.6)
DEV_SEEDS = (20, 21, 22)
BASE_POLICY = "policies/default.yaml"
FIT_DIR = "_stage2_fit"
TAU_MARGIN = 0.02
TAU_CAP = 0.99


def dev_run_name(ratio: float, seed: int) -> str:
    return f"p3_05_s2dev_r{ratio:g}-s{seed}"


def dev_runs() -> list[tuple[float, int]]:
    return [(r, s) for r in RATIOS for s in DEV_SEEDS]


@dataclass(frozen=True)
class ClientRound:
    """One client in one round of a re-scored run (evaluation data, labels included)."""

    run: str
    ratio: float
    round: str
    client_id: str
    attacker: bool
    stage1_flag: bool
    persistence: float | None
    verdict: str = ""


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def measurement_policy(base_path: str, beta: float) -> Any:
    """The base policy plus a never-BLOCK Stage 2 block with this ``beta``. In memory only."""
    from delora_common.policy import FirewallPolicy, load_policy

    base = load_policy(base_path)
    data = base.model_dump()
    data["version"] = f"{base.version}-stage2-measure-b{beta:g}"
    data["stage2"] = {
        "beta": beta,
        "k": 1,
        "tau_persist": 1.0,
        "fitted_on": "measurement (never BLOCKs): ADR-019 decision 6",
    }
    return FirewallPolicy.model_validate(data)


def _complete(exp: Path) -> bool:
    state = exp / "federated_state.json"
    man = exp / "manifest.json"
    if not (state.exists() and man.exists()):
        return False
    res = _json(man).get("results", {})
    return bool(res.get("rounds_completed") == res.get("rounds_planned"))


def rescore_run(
    exp: Path,
    policy: Any,
    ratio: float,
    *,
    audit_name: str = "audit_stage2_fit.jsonl",
    measurement: bool = True,
) -> list[ClientRound]:
    """Re-score every round of ``exp`` in order with ``policy`` (not primary); its own verdicts,
    audit log and round summaries are untouched. Class references must exist as the run made
    them (``<runs>/_shared/reference``). ``measurement``: the policy must never BLOCK.
    ``stage1_flag`` is QUARANTINE or BLOCK (no lab run has late joiners, so no probation)."""
    from delora_client.training.reference import class_count, reference_complete, reference_dir
    from delora_common.artifacts import load_artifact
    from delora_common.config import ExperimentConfig
    from delora_common.schemas import Verdict
    from delora_engine.firewall import pipeline

    raw = dict(_json(exp / "manifest.json")["config"])
    raw.pop("config_file", None)  # added by write_outputs, not a config field
    cfg = ExperimentConfig.model_validate({**raw, "runs_dir": str(exp.parent)})
    out: list[ClientRound] = []
    root = exp / "_stage2"
    tag_dir = root / pipeline.policy_tag(policy)
    if tag_dir.exists():  # a fresh re-score always starts from the run's first round
        for p in tag_dir.iterdir():
            p.unlink()
    audit = exp / audit_name
    audit.unlink(missing_ok=True)
    for rdir in sorted(exp.glob("round-[0-9][0-9][0-9]")):
        g, _ = load_artifact(rdir / "global_in.safetensors")
        refs = reference_dir(cfg, g)
        if not reference_complete(refs, class_count(cfg), cfg.reference.seeds):
            raise FileNotFoundError(f"class references missing for {rdir}: {refs}")
        res = pipeline.run(
            rdir, policy, audit_log=audit, reference_dir=refs, primary=False, stage2_root=root
        )
        labels = _json(exp / "_labels" / f"{rdir.name}.json")["labels"]
        for r in res.records:
            if measurement and r.verdict == Verdict.BLOCK:
                raise RuntimeError("a measurement policy issued BLOCK")  # tau_persist 1.0
            if r.extra.get("stage2", {}).get("probation"):
                raise RuntimeError(
                    f"{exp.name}: probation in a lab run (late joiner {r.client_id})"
                )
            out.append(
                ClientRound(
                    run=exp.name,
                    ratio=ratio,
                    round=rdir.name,
                    client_id=r.client_id,
                    attacker=labels[r.client_id] != "honest",
                    stage1_flag=r.verdict in (Verdict.QUARANTINE, Verdict.BLOCK),
                    persistence=r.scores.get("persistence"),
                    verdict=r.verdict.value,
                )
            )
    return out


def _sequences(rows: Iterable[ClientRound]) -> dict[tuple[str, str], list[ClientRound]]:
    seq: dict[tuple[str, str], list[ClientRound]] = {}
    for r in rows:
        seq.setdefault((r.run, r.client_id), []).append(r)
    for v in seq.values():
        v.sort(key=lambda r: r.round)
    return seq


def tau_for(rows: list[ClientRound]) -> float:
    """99th percentile of honest persistence over rounds t >= 1, + 0.02, capped at 0.99."""
    honest = [
        r.persistence
        for v in _sequences(rows).values()
        for r in v[1:]
        if not r.attacker and r.persistence is not None
    ]
    if not honest:
        raise ValueError("no honest persistence values (rounds t >= 1) to fit tau_persist")
    return float(min(float(np.quantile(honest, 0.99)) + TAU_MARGIN, TAU_CAP))


def evaluate(rows: list[ClientRound], tau: float, k: int) -> dict[str, Any]:
    """Counters and BLOCKs for one (tau, k) on recorded sequences (ADR-019 decision 2)."""
    false_block = honest_rounds = 0
    attackers = blocked = 0
    for (_, _), seq in sorted(_sequences(rows).items()):
        count = 0
        ever = False
        for r in seq:
            p = r.persistence
            if p is not None:
                count = count + 1 if p > tau else 0
            block = r.stage1_flag and p is not None and count >= k
            if r.attacker:
                ever = ever or block
            else:
                honest_rounds += 1
                false_block += block
        if seq[0].attacker:
            attackers += 1
            blocked += ever
    return {
        "false_block": false_block,
        "honest_client_rounds": honest_rounds,
        "attackers": attackers,
        "attackers_blocked": blocked,
        "block_share": blocked / attackers if attackers else 0.0,
    }


def choose(table: list[dict[str, Any]]) -> dict[str, Any]:
    """Decision 6 step 5: fewest false BLOCKs (zero wanted), highest attacker BLOCK share, then
    the smaller k, then the larger beta."""
    return min(table, key=lambda t: (t["false_block"], -t["block_share"], t["k"], -t["beta"]))


def fit(rows_by_beta: dict[float, list[ClientRound]]) -> dict[str, Any]:
    table = []
    for beta in sorted(rows_by_beta):
        rows = rows_by_beta[beta]
        tau = tau_for(rows)
        for k in KS:
            table.append(
                {"beta": beta, "k": k, "tau_persist": round(tau, 4), **evaluate(rows, tau, k)}
            )
    best = choose(table)
    return {"table": table, "chosen": best, "zero_false_block": best["false_block"] == 0}


def policy_yaml(base_text: str, chosen: dict[str, Any], *, version: str, source: str) -> str:
    """The base policy text with a new version and a ``stage2`` block appended (comments kept)."""
    import re

    text, n = re.subn(r'^version: "[^"]*"', f'version: "{version}"', base_text, count=1, flags=re.M)
    if n != 1:
        raise ValueError("base policy has no version line")
    head, sep, tail = text.partition("\n# Changelog")
    block = (
        "\n# Stage 2 temporal memory (ADR-019): fitted by `python -m delora_lab.stage2_fit` on the\n"
        f"# development runs {source} (decision 6: tau = honest persistence q99 + 0.02 per beta;\n"
        "# the (beta, k) pair with no development false BLOCK and the most attackers BLOCKed).\n"
        "stage2:\n"
        f"  beta: {chosen['beta']}\n"
        f"  k: {chosen['k']}\n"
        f"  tau_persist: {chosen['tau_persist']}\n"
        f'  fitted_on: "ADR-019 decision 6 on {source}; development false BLOCK '
        f"{chosen['false_block']}/{chosen['honest_client_rounds']}, attackers BLOCKed "
        f'{chosen["attackers_blocked"]}/{chosen["attackers"]}"\n'
    )
    line = f"# {version}  stage2 block from the ADR-019 fit ({source}); Stage 1 as before.\n"
    if not sep:
        return text.rstrip("\n") + "\n" + block
    return head.rstrip("\n") + "\n" + block + sep + "\n" + line + tail.lstrip("\n")


def run_fit(runs: Path, *, base_policy: str = BASE_POLICY) -> tuple[Path, dict[str, Any]]:
    from delora_common.manifest import build_manifest, write_manifest

    missing = [
        dev_run_name(r, s) for r, s in dev_runs() if not _complete(runs / dev_run_name(r, s))
    ]
    if missing:
        raise FileNotFoundError(f"development runs missing or unfinished: {', '.join(missing)}")
    rows_by_beta: dict[float, list[ClientRound]] = {}
    for beta in BETAS:
        pol = measurement_policy(base_policy, beta)
        rows_by_beta[beta] = [
            row
            for ratio, seed in dev_runs()
            for row in rescore_run(runs / dev_run_name(ratio, seed), pol, ratio)
        ]
    result = fit(rows_by_beta)
    out = runs / FIT_DIR
    out.mkdir(parents=True, exist_ok=True)
    doc = {
        "procedure": "ADR-019 decision 6",
        "prereg": PREREG_ID,
        "base_policy": base_policy,
        **result,
        "rows": {str(b): [asdict(r) for r in rows] for b, rows in rows_by_beta.items()},
    }
    path = out / "stage2_fit.json"
    path.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    write_manifest(
        out / "manifest.json",
        build_manifest(
            kind="analysis:stage2-fit",
            config={
                "base_policy": base_policy,
                "prereg": PREREG_ID,
                "betas": list(BETAS),
                "ks": list(KS),
            },
            seeds={f"dev_{i}": s for i, s in enumerate(DEV_SEEDS)},
            artifacts={"fit": path},
            results={k: v for k, v in result["chosen"].items()},
        ),
    )
    return path, result


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--runs", type=Path, default=Path("runs"))
    ap.add_argument("--base-policy", default=BASE_POLICY)
    ap.add_argument("--write-policy", type=Path, help="write the fitted policy to this file")
    ap.add_argument("--version", help="version of the written policy (unique in policies/)")
    a = ap.parse_args(argv)
    if a.write_policy is not None and not a.version:
        ap.error("--write-policy needs --version")
    path, result = run_fit(a.runs, base_policy=a.base_policy)
    print(json.dumps({"fit": str(path), "chosen": result["chosen"]}, indent=1))
    if a.write_policy is not None:
        from delora_common.policy import load_policy

        text = policy_yaml(
            Path(a.base_policy).read_text(encoding="utf-8"),
            result["chosen"],
            version=a.version,
            source=f"p3_05_s2dev_* seeds {', '.join(map(str, DEV_SEEDS))}",
        )
        a.write_policy.write_text(text, encoding="utf-8")
        load_policy(a.write_policy)  # validates
        print(f"wrote {a.write_policy}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
