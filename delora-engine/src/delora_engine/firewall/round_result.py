"""round_result.json writer (I-13, IF-ENGINE-4): the round-level summary the API serves.

The only engine change of the interface plan. It serialises values Stage 0/1 already hold
(spectrum, ratio, gap, the deciding threshold, Stage 1 time, verdict counts, policy identity) plus
the ``simulated`` flag copied from the round manifest. Nothing is recomputed; no decision changes.

Where it is written:

* ``<round>/firewall/<tag>/round_result.json`` for every firewall run (comparison runs included);
* ``<round>/round_result.json`` only for the round's **primary** run: the experiment's own default
  policy. Comparison runs (v1 side by side, E-4 variants) never overwrite it.

Older rounds gain the file through backfill, built from each run's existing ``verdicts.json`` and
``stage1_report.json``; existing files are never modified::

    python -m delora_engine.firewall.round_result --backfill runs/ --primary-policy policies/default.yaml

``simulated``: the manifest's ``simulated`` field (written by the simulator since I-13). Round
manifests written by the simulator before that field existed (``kind: round`` with a
``simulation`` config block) are reported as simulated with ``simulated_source:
legacy_simulator_manifest``; anything else is ``simulated: false`` (``absent``).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from delora_common.schemas import RoundResult, Threshold, Verdict, VerdictRecord

FILE_NAME = "round_result.json"
# Deciding threshold per decision rule: (policy field, compared statistic). ADR-010 / ADR-012.
_DECIDING = {"v1": ("tau_ratio", "spectral_ratio"), "v2": ("tau_projected_peer", "projected_peer")}
THRESHOLD_METHOD = "null p99"  # 99th percentile of all-honest E-1 rounds + 0.02 (ADR-010/012)


def _now() -> str:
    return dt.datetime.now(dt.UTC).isoformat(timespec="seconds")


def read_manifest(round_dir: Path) -> dict[str, Any]:
    p = round_dir / "manifest.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def simulated_flag(manifest: Mapping[str, Any]) -> tuple[bool, str]:
    """(simulated, source) from a round manifest; see the module docstring."""
    if isinstance(manifest.get("simulated"), bool):
        return bool(manifest["simulated"]), "manifest"
    if manifest.get("kind") == "round" and "simulation" in manifest.get("config", {}):
        return True, "legacy_simulator_manifest"
    return False, "absent"


def experiment_name(round_dir: Path, manifest: Mapping[str, Any]) -> str:
    """``<experiment>`` or ``<experiment>/<variant>`` for sweep folders."""
    exp = str(manifest.get("experiment") or round_dir.parent.name)
    return exp if round_dir.parent.name == exp else f"{exp}/{round_dir.parent.name}"


def build(
    records: Iterable[VerdictRecord],
    stage1_report: Mapping[str, Any] | None,
    *,
    round_dir: str | Path,
    run_tag: str | None,
    source: str,
) -> RoundResult:
    """Assemble the round summary from verdict records and the Stage 1 report dict."""
    rdir = Path(round_dir)
    recs = list(records)
    if not recs:
        raise ValueError(f"{rdir}: no verdict records")
    manifest = read_manifest(rdir)
    sim, sim_src = simulated_flag(manifest)
    rep = stage1_report or {}
    rule = rep.get("decision_rule", "v1") if rep else None
    threshold, measured_only = None, None
    if rep and rule in _DECIDING:
        field, statistic = _DECIDING[rule]
        if field in rep.get("thresholds", {}):
            tau = float(rep["thresholds"][field])
            if math.isfinite(tau):
                threshold = Threshold(value=tau, method=THRESHOLD_METHOD, statistic=statistic)
            else:  # a measurement policy (tinyllama.yaml 0.6.0): nothing can pass it
                measured_only = statistic
    gap = rep.get("eigengap")
    return RoundResult(
        experiment=experiment_name(rdir, manifest),
        round_id=rdir.name,
        n_clients=len(recs),
        representation=rep.get("representation"),
        centring=rep.get("centring"),
        decision_rule=rule,
        eigenvalues=[float(v) for v in rep["eigenvalues"]] if rep else None,
        spectral_ratio=float(rep["spectral_ratio"]) if rep else None,
        gap=float(gap) if gap is not None and math.isfinite(float(gap)) else None,
        threshold=threshold,
        measured_only=measured_only,
        stage1_ms=float(rep["seconds"]) * 1000.0 if rep else None,
        policy_version=recs[0].policy_version,
        policy_hash=recs[0].policy_hash,
        verdict_counts={v.value: sum(r.verdict == v for r in recs) for v in Verdict},
        simulated=sim,
        simulated_source=sim_src,  # type: ignore[arg-type]
        run_tag=run_tag,
        source=source,  # type: ignore[arg-type]
        created_utc=_now(),
    )


def write(result: RoundResult, folder: str | Path) -> Path:
    """Write the file in one step: a run that is cut off leaves a whole file or none. A resumed run
    takes the file as the sign that the firewall is done with the round."""
    path = Path(folder) / FILE_NAME
    tmp = path.with_suffix(".tmp")
    tmp.write_text(result.model_dump_json(indent=1) + "\n", encoding="utf-8")
    tmp.replace(path)
    return path


def _from_run_folder(fw_dir: Path) -> RoundResult | None:
    vpath = fw_dir / "verdicts.json"
    if not vpath.exists():
        return None
    records = [VerdictRecord.model_validate(x) for x in json.loads(vpath.read_text())]
    if not records:
        return None
    rpath = fw_dir / "stage1_report.json"
    rep = json.loads(rpath.read_text()) if rpath.exists() else None
    return build(
        records,
        rep,
        round_dir=fw_dir.parent.parent,
        run_tag=fw_dir.name.replace("__", "|"),
        source="backfill",
    )


def backfill(runs_dir: str | Path, *, primary_policy_hash: str | None) -> list[Path]:
    """Write missing round_result.json files under ``runs_dir``; never overwrite or edit.

    Per-run copies go into every ``firewall/<tag>/``. The round-level file is written only when
    exactly one run of that round used ``primary_policy_hash`` (otherwise the round is skipped
    and reported, rather than guessed).
    """
    written: list[Path] = []
    for fw_root in sorted(Path(runs_dir).glob("**/firewall")):
        rdir = fw_root.parent
        primaries: list[RoundResult] = []
        for fw_dir in sorted(p for p in fw_root.iterdir() if p.is_dir()):
            res = _from_run_folder(fw_dir)
            if res is None:
                continue
            if not (fw_dir / FILE_NAME).exists():
                written.append(write(res, fw_dir))
            if primary_policy_hash and res.policy_hash == primary_policy_hash:
                primaries.append(res)
        if len(primaries) == 1 and not (rdir / FILE_NAME).exists():
            written.append(write(primaries[0], rdir))
    return written


def main(argv: list[str] | None = None) -> None:
    from delora_common.policy import load_policy, policy_hash

    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--backfill", required=True, help="runs directory to scan")
    ap.add_argument(
        "--primary-policy",
        default="policies/default.yaml",
        help="policy whose run becomes the round-level round_result.json",
    )
    args = ap.parse_args(argv)
    ph = policy_hash(load_policy(args.primary_policy))
    written = backfill(args.backfill, primary_policy_hash=ph)
    print(f"wrote {len(written)} round_result.json file(s)")


if __name__ == "__main__":
    main()
