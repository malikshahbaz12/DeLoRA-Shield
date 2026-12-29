"""Builds response models from indexed run artifacts. Routes stay thin; this is what tests hit.

Sources, per response (ADR-008):

* experiments and rounds: round ``manifest.json`` and ``round_result.json``;
* round detail: ``round_result.json`` plus the sha256 of ``manifest.json``;
* clients: the audit log lines of the run named by ``round_result.run_tag``.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Literal, cast

import delora_engine
from delora_api import __version__, chain
from delora_api.db import Database
from delora_api.index import ID_RE, RunEntry, RunIndex, real_folders
from delora_api.measured import federated_rounds
from delora_api.ops.import_run import read_import
from delora_api.origin import model_source
from delora_api.problems import ProblemError, removed
from delora_api.readers import (
    UnreadableError,
    audit_lines,
    audit_table,
    file_sha256,
    read_json,
    read_model,
    read_policy,
    read_policy_hash,
    second_look,
)
from delora_api.schemas import (
    AggregateInfo,
    AttributionLayer,
    ChainStamp,
    ClientAttribution,
    ClientHistory,
    ClientList,
    ClientRow,
    ClientTruth,
    ExperimentList,
    ExperimentSummary,
    HistoryPoint,
    HostStamp,
    PolicyDetail,
    PolicyList,
    PolicyStamp,
    PolicySummary,
    RoundDetail,
    RoundEvaluation,
    RoundList,
    RoundSummary,
    RunMode,
    RunModeEvidence,
    Stage0Result,
    SystemInfo,
)
from delora_api.settings import Settings
from delora_common.policy import FirewallPolicy
from delora_common.schemas import ROUND_RESULT_SCHEMA_VERSION, RoundResult
from delora_engine.evaluation import detection
from delora_engine.firewall.round_result import FILE_NAME, simulated_flag

CHAIN_MILESTONE = "M5"
#: What a Studio or a quick run writes about the merge of a round.
MERGE_RECORD = "lab_aggregate.json"


#: Why a round has no verdicts to show: none yet, no firewall, or a file that cannot be read.
NO_VERDICTS = ("audit-missing", "round-result-missing", "unreadable-artifact")


def _manifest(rdir: Path) -> dict[str, Any]:
    """The round's manifest; empty when it is absent or cannot be read."""
    try:
        m = read_json(rdir / "manifest.json")
    except UnreadableError:
        return {}
    return m if isinstance(m, dict) else {}


def _round_result(rdir: Path) -> RoundResult | None:
    """The round's summary, or None when none can be read; ``round_detail`` says why."""
    try:
        return read_model(rdir / FILE_NAME, RoundResult)
    except UnreadableError:
        return None


def _entry(index: RunIndex, run_id: str, round_id: str | None = None) -> RunEntry:
    entry = index.get(run_id, round_id)
    if entry is None:
        raise ProblemError(404, "unknown-experiment", f"no experiment with id '{run_id[:64]}'")
    return entry


def _round_dir(entry: RunEntry, round_id: str) -> Path:
    rdir = entry.round_dir(round_id)
    if rdir is None:
        raise ProblemError(
            404, "unknown-round", f"experiment '{entry.id}' has no round '{round_id[:64]}'"
        )
    return rdir


# ---------------------------------------------------------------- system


#: The version in ``platform.platform()`` on Linux: "Linux-7.0.0-48-generic-x86_64-with-glibc2.43".
_KERNEL_VERSION = re.compile(r"^(Linux-)\d[\d.]*(?:-\d+)?-?")


def _host_key(environment: dict[str, Any], imported: bool) -> tuple[bool, str, str, str]:
    """What tells one machine from another. The kernel's version is left out: it changes with every
    system update of the same machine. An imported run was made elsewhere, whatever its stamp."""
    platform = _KERNEL_VERSION.sub(r"\1", str(environment.get("platform")))
    return (imported, platform, str(environment.get("processor")), str(environment.get("python")))


def _run_mode(
    entries: dict[str, RunEntry],
) -> tuple[RunMode, RunModeEvidence, HostStamp | None]:
    """What the manifests of all rounds say about how they were produced."""
    scanned = simulated = 0
    #: per host, the stamp of its latest round
    hosts: dict[tuple[bool, str, str, str], tuple[str, HostStamp]] = {}
    for entry in entries.values():
        imported = read_import(entry.path, variant=entry.variant is not None) is not None
        for rid in entry.rounds:
            m = _manifest(entry.path / rid)
            if not m:
                continue
            scanned += 1
            simulated += simulated_flag(m)[0]
            env = m.get("environment") or {}
            key, created = _host_key(env, imported), str(m.get("created_utc") or "")
            if key not in hosts or created > hosts[key][0]:
                stamp = {k: str(env.get(k)) for k in ("platform", "processor", "python")}
                hosts[key] = (created, HostStamp(**stamp))
    mode: RunMode
    if scanned == 0:
        mode = "NO_RUNS"
    elif simulated == scanned and len(hosts) == 1:
        mode = "SINGLE_HOST_SEQUENTIAL_SIMULATION"
    else:
        mode = "MIXED"
    host = next(iter(hosts.values()))[1] if len(hosts) == 1 else None
    evidence = RunModeEvidence(
        rounds_scanned=scanned, simulated_rounds=simulated, distinct_hosts=len(hosts)
    )
    return mode, evidence, host


def system_info(settings: Settings, index: RunIndex, db: Database | None = None) -> SystemInfo:
    mode, evidence, host = index.shared("run mode", _run_mode)
    return SystemInfo(
        api_version=__version__,
        engine_version=delora_engine.__version__,
        round_result_schema=ROUND_RESULT_SCHEMA_VERSION,
        run_mode=mode,
        run_mode_evidence=evidence,
        host=host,
        active_policy=active_policy(settings),
        lab_enabled=settings.LAB_ENABLED,
        chain=ChainStamp(status=chain.status(settings, db).mode, milestone=CHAIN_MILESTONE),
    )


def active_policy(settings: Settings) -> PolicyStamp | None:
    root = settings.policies_root()
    path = (root / settings.ACTIVE_POLICY).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        return None
    pol = read_policy(path)
    return PolicyStamp(
        file=path.relative_to(root).as_posix(),
        version=pol.version,
        hash=read_policy_hash(path),
        decision_rule=pol.stage1.decision_rule,
    )


# ---------------------------------------------------------------- experiments / rounds


def _round_summary(rdir: Path) -> RoundSummary:
    m = _manifest(rdir)
    rr = _round_result(rdir)
    sim, src = (rr.simulated, rr.simulated_source) if rr else simulated_flag(m)
    ids = m.get("client_ids")
    return RoundSummary(
        round_id=rdir.name,
        created_utc=m.get("created_utc"),
        n_clients=rr.n_clients if rr else (len(ids) if isinstance(ids, list) else None),
        result_available=rr is not None,
        decision_rule=rr.decision_rule if rr else None,
        policy_version=rr.policy_version if rr else None,
        verdict_counts=dict(rr.verdict_counts) if rr else None,
        simulated=sim,
        simulated_source=src,
    )


def _lab_mode(manifests: list[dict[str, Any]]) -> Literal["synthetic", "real"] | None:
    for m in manifests:
        if m.get("lab") is True and m.get("mode") in ("synthetic", "real"):
            return cast(Literal["synthetic", "real"], m["mode"])
    return None


def _probe_available(run_dir: Path) -> bool:
    """A causal-LM run with a global adapter (cheap: no prompt set, no torch)."""
    from delora_common.probe import adapter_rounds
    from delora_common.registry import get_spec

    try:
        model = (read_json(run_dir / "manifest.json") or {})["config"]["model"]
        if get_spec(str(model)).task != "causal-lm":
            return False
    except (OSError, ValueError, KeyError, TypeError):
        return False
    return bool(adapter_rounds(run_dir))


def experiments(index: RunIndex) -> ExperimentList:
    return index.shared("experiments", _experiments)


def _experiments(entries: dict[str, RunEntry]) -> ExperimentList:
    items = []
    for entry in entries.values():
        manifests = [_manifest(entry.path / r) for r in entry.rounds]
        results = [_round_result(entry.path / r) for r in entry.rounds]
        times = [m["created_utc"] for m in manifests if m.get("created_utc")]
        simulated = [
            rr.simulated if rr else simulated_flag(m)[0]
            for m, rr in zip(manifests, results, strict=True)
        ]
        imp = read_import(entry.path, variant=entry.variant is not None)
        items.append(
            ExperimentSummary(
                id=entry.id,
                experiment=entry.experiment,
                variant=entry.variant,
                round_count=len(entry.rounds),
                rounds_with_result=sum(rr is not None for rr in results),
                last_run_utc=max(times) if times else None,
                simulated=any(simulated),
                lab=any(m.get("lab") is True for m in manifests),
                lab_mode=_lab_mode(manifests),
                source="imported" if imp else "local",
                imported_utc=str(imp["imported_utc"]) if imp and imp.get("imported_utc") else None,
                probe_available=_probe_available(entry.path),
                model=next((m.name for m in map(model_source, manifests) if m), None),
            )
        )
    return ExperimentList(items=items)


def rounds(index: RunIndex, run_id: str) -> RoundList:
    entry = _entry(index, run_id)
    return RoundList(
        experiment_id=entry.id, items=[_round_summary(entry.path / r) for r in entry.rounds]
    )


def round_detail(index: RunIndex, run_id: str, round_id: str) -> RoundDetail:
    entry = _entry(index, run_id, round_id)
    rdir = _round_dir(entry, round_id)
    try:
        rr = read_model(rdir / FILE_NAME, RoundResult)
    except UnreadableError as exc:
        raise ProblemError(
            500, "unreadable-artifact", f"{exc.name} of {rdir.name} cannot be read: {exc.reason}"
        ) from exc
    if rr is None:
        raise ProblemError(
            404,
            "round-result-missing",
            f"round '{round_id}' of '{entry.id}' has no round_result.json yet; run "
            "`python -m delora_engine.firewall.round_result --backfill runs/`",
        )
    return RoundDetail(
        experiment_id=entry.id,
        round_id=rdir.name,
        manifest_sha256=file_sha256(rdir / "manifest.json"),
        result=rr,
        aggregate=_aggregate(rdir),
    )


def recorded_aggregator(manifest: Mapping[str, Any]) -> str | None:
    """The aggregation method in the config of a round that the simulator made."""
    config = manifest.get("config")
    sim = config.get("simulation") if isinstance(config, dict) else None
    method = sim.get("aggregator") if isinstance(sim, dict) else None
    return method if isinstance(method, str) else None


def _aggregate(rdir: Path) -> AggregateInfo | None:
    """Evidence of a merge: the lab's aggregate record or the simulator's global_out adapter."""
    lab = rdir / MERGE_RECORD
    if lab.is_file():
        data = read_json(lab)
        if not isinstance(data, dict):
            return None
        method = data.get("method")
        inc, exc = data.get("included"), data.get("excluded")
        return AggregateInfo(
            artifact=lab.name,
            method=method if isinstance(method, str) else None,
            included=len(inc) if isinstance(inc, list) else None,
            excluded=len(exc) if isinstance(exc, list) else None,
        )
    out = rdir / "global_out.safetensors"
    if out.is_file():
        manifest = _manifest(rdir)
        ids = manifest.get("client_ids")
        allowed = federated_rounds(rdir.parent).get(rdir.name, {}).get("allowed")
        included = excluded = None
        if isinstance(ids, list) and isinstance(allowed, list):
            included, excluded = len(allowed), len(ids) - len(allowed)
        return AggregateInfo(
            artifact=out.name,
            method=recorded_aggregator(manifest),
            included=included,
            excluded=excluded,
        )
    return None


# ---------------------------------------------------------------- clients


def _audit_candidates(index: RunIndex, entry: RunEntry, rdir: Path) -> list[Path]:
    """The pipeline writes ``<round>/../audit.jsonl``; sweeps write one per experiment."""
    out = []
    for folder in (rdir.parent, entry.path.parent):
        p = folder / "audit.jsonl"
        real = folder.resolve()
        if real.is_relative_to(index.root) and real != index.root and p.is_file() and p not in out:
            out.append(p)
    return out


def _attribution(rec: dict[str, Any]) -> ClientAttribution | None:
    """The record's attribution without its raw features (those stay in the audit record)."""
    a = (rec.get("extra") or {}).get("attribution")
    if not isinstance(a, dict):
        return None
    ring = a["coordination"]
    return ClientAttribution(
        payload=a["payload"],
        coordination=ring["kind"],
        ring_id=ring["ring_id"],
        ring_size=ring["ring_size"],
        first_flagged_round=a["first_flagged_round"],
        confidence=a["confidence"],
        layers=[AttributionLayer(layer=x["layer"], share=x["share"]) for x in a["layers"]],
    )


def _row(rec: dict[str, Any]) -> ClientRow:
    stage = rec["stage"]
    reasons = [str(r) for r in rec.get("reasons", [])]
    verdict = rec["verdict"]
    refused = stage == "stage0" and verdict == "REJECT"
    return ClientRow(
        client_id=rec["client_id"],
        verdict=verdict,
        stage=stage,
        # Without Stage 1 an allowed update is also decided by Stage 0: it passed.
        stage0=Stage0Result(passed=not refused, rules=reasons if refused else []),
        # Stage 1 flagged it: an S1 reason (a Stage 2 BLOCK carries Stage 1's reasons too)
        spectral_flag=None if stage == "stage0" else any(r.startswith("S1:") for r in reasons),
        temporal_flag=(
            any(r.startswith("S2:") for r in reasons)
            if "stage2" in (rec.get("extra") or {})
            else None
        ),
        scores={k: float(v) for k, v in (rec.get("scores") or {}).items()},
        reasons=reasons,
        policy_version=rec["policy_version"],
        policy_hash=rec["policy_hash"],
        evidence_hash=rec["evidence_hash"],
        timestamp=rec.get("timestamp"),
        attribution=_attribution(rec),
    )


def verdict_records(
    index: RunIndex, run_id: str, round_id: str
) -> tuple[RoundResult, dict[str, dict[str, Any]], Path]:
    """What the firewall decided in a round: its result, the audit line of every client, and the
    audit log they are in. Raises unless the lines and the result say the same."""
    rr = round_detail(index, run_id, round_id).result
    entry = _entry(index, run_id, round_id)
    rdir = _round_dir(entry, round_id)
    for path in _audit_candidates(index, entry, rdir):
        lines = audit_table(path).get((rr.run_tag, rdir.name))
        if not lines:
            continue
        verdicts = [rec["verdict"] for rec in lines.values()]
        counts = {v: verdicts.count(v) for v in rr.verdict_counts}
        same_policy = all(rec["policy_hash"] == rr.policy_hash for rec in lines.values())
        if len(lines) != rr.n_clients or counts != rr.verdict_counts or not same_policy:
            raise ProblemError(
                409,
                "audit-mismatch",
                f"audit log lines for run '{rr.run_tag}' disagree with round_result.json",
            )
        return rr, lines, path
    raise ProblemError(
        404, "audit-missing", f"no audit log lines for run '{rr.run_tag}' of round '{round_id}'"
    )


def clients(index: RunIndex, run_id: str, round_id: str) -> ClientList:
    rr, lines, path = verdict_records(index, run_id, round_id)
    entry = _entry(index, run_id)
    return ClientList(
        experiment_id=entry.id,
        round_id=round_id,
        run_tag=rr.run_tag,
        audit_log=index.relative(path),
        items=[_row(lines[c]) for c in sorted(lines)],
    )


# ---------------------------------------------------------------- I-14: history


def history(index: RunIndex, run_id: str, client_id: str) -> ClientHistory:
    entry = _entry(index, run_id)
    if not ID_RE.match(client_id):
        raise ProblemError(404, "unknown-client", "invalid client id")
    items = []
    for rid in entry.rounds:
        rdir = entry.path / rid
        rr = _round_result(rdir)
        if rr is None:
            continue
        for path in _audit_candidates(index, entry, rdir):
            rec = audit_table(path).get((rr.run_tag, rid), {}).get(client_id)
            if rec is None:
                continue
            t = rr.threshold
            statistic = t.statistic if t else rr.measured_only
            items.append(
                HistoryPoint(
                    round_id=rid,
                    verdict=rec["verdict"],
                    stage=rec["stage"],
                    scores={k: float(v) for k, v in (rec.get("scores") or {}).items()},
                    reasons=[str(r) for r in rec.get("reasons", [])],
                    threshold=t.value if t else None,
                    threshold_statistic=statistic,
                    policy_version=rec["policy_version"],
                    timestamp=rec.get("timestamp"),
                )
            )
            break
    if not items:
        raise ProblemError(
            404, "unknown-client", f"no audit records for '{client_id}' in '{entry.id}'"
        )
    return ClientHistory(experiment_id=entry.id, client_id=client_id, items=items)


# ---------------------------------------------------------------- I-14: policies

_SEMVER = re.compile(r"^\d+\.\d+\.\d+$")


def _first_use(index: RunIndex) -> dict[str, str]:
    """policy hash -> earliest audit timestamp citing it, over every audit log in RUNS_DIR."""
    first: dict[str, str] = {}
    folders = [index.root / name for name in real_folders(index.root)]
    folders += [folder / name for folder in folders for name in real_folders(folder)]
    for folder in folders:
        try:
            records = audit_lines(folder / "audit.jsonl")
        except (FileNotFoundError, NotADirectoryError):
            continue  # it has none, or the run was removed since the folders were listed
        for rec in records:
            h, ts = rec.get("policy_hash"), rec.get("timestamp")
            if isinstance(h, str) and isinstance(ts, str) and (h not in first or ts < first[h]):
                first[h] = ts
    return first


def _policies(settings: Settings) -> list[tuple[str, Path, FirewallPolicy]]:
    root = settings.policies_root()
    out: list[tuple[str, Path, FirewallPolicy]] = []
    seen: set[str] = set()
    if not root.is_dir():
        return out
    for p in sorted(root.glob("*.yaml")):
        if p.is_symlink() or not p.resolve().is_relative_to(root):
            continue
        pol = read_policy(p)
        if pol.version in seen:
            continue  # one entry per version; the first file name wins (sorted)
        seen.add(pol.version)
        out.append((pol.version, p, pol))
    return out


def _synthetic_policy(settings: Settings) -> tuple[Path, FirewallPolicy] | None:
    """The policy of rounds from the synthetic generator, which stands outside the catalogue."""
    path = settings.LAB_SYNTHETIC_POLICY.expanduser().resolve()
    return (path, read_policy(path)) if path.is_file() else None


def _policy_summary(
    active: PolicyStamp | None,
    path: Path,
    pol: FirewallPolicy,
    first: dict[str, str],
    *,
    synthetic: bool = False,
) -> PolicySummary:
    h = read_policy_hash(path)
    return PolicySummary(
        version=pol.version,
        file=path.name,
        hash=h,
        decision_rule=pol.stage1.decision_rule,
        active=active is not None and active.hash == h,
        effective_since=first.get(h),
        can_quarantine=can_quarantine(pol),
        synthetic=synthetic,
    )


def _semver_key(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in v.split("."))


def can_quarantine(policy: FirewallPolicy) -> bool:
    """Whether any value a client can have passes the policy's thresholds. A measurement policy for
    a calibration run sets them so that none does."""
    s = policy.stage1

    def passable(on: bool, tau: float | None, never: float) -> bool:
        return on and tau is not None and tau != never

    rule = (
        s.tau_projected_peer < math.inf
        if s.decision_rule == "v2"
        # rule v1 needs all three; the ratio and the spectral score are shares, never above 1
        else s.tau_ratio < 1.0 and s.tau_peer < math.inf and s.tau_spectral < 1.0
    )
    stage1 = s.enabled and (
        rule
        or passable(s.norm_bound, s.tau_norm_z, math.inf)
        or passable(s.alignment, s.tau_align_reference, -math.inf)
        or passable(s.alignment, s.tau_align_cohort, -math.inf)
    )
    return stage1 or policy.stage2 is not None  # Stage 2 keeps newcomers on probation


def _infinite(value: Any, path: str = "") -> dict[str, Literal["inf", "-inf"]]:
    if isinstance(value, dict):
        found: dict[str, Literal["inf", "-inf"]] = {}
        for key, v in value.items():
            found |= _infinite(v, f"{path}.{key}" if path else str(key))
        return found
    if isinstance(value, float) and math.isinf(value):
        return {path: "inf" if value > 0 else "-inf"}
    return {}


def policies(settings: Settings, index: RunIndex) -> PolicyList:
    first = index.shared("first use", lambda _: _first_use(index))
    active = active_policy(settings)
    items = [_policy_summary(active, p, pol, first) for _, p, pol in _policies(settings)]
    lab = _synthetic_policy(settings)
    return PolicyList(
        items=sorted(items, key=lambda s: _semver_key(s.version), reverse=True),
        synthetic=_policy_summary(active, *lab, first, synthetic=True) if lab else None,
    )


def policy_detail(settings: Settings, index: RunIndex, version: str) -> PolicyDetail:
    if _SEMVER.match(version):
        known = [(p, pol, False) for _, p, pol in _policies(settings)]
        if lab := _synthetic_policy(settings):
            known.append((*lab, True))
        for p, pol, synthetic in known:
            if pol.version == version:
                first = index.shared("first use", lambda _: _first_use(index))
                s = _policy_summary(active_policy(settings), p, pol, first, synthetic=synthetic)
                return PolicyDetail(
                    **s.model_dump(),
                    content=pol.model_dump(mode="json"),
                    infinite=_infinite(pol.model_dump()),
                )
    raise ProblemError(404, "unknown-policy", f"no policy with version '{version[:32]}'")


# ---------------------------------------------------------------- I-14: evaluation (ADR-006)


def _nan_none(v: Any) -> float | None:
    f = float(v)
    return None if math.isnan(f) else f


def evaluation(index: RunIndex, run_id: str, round_id: str) -> RoundEvaluation:
    """Ground truth overlay. Together with :func:`attack_labels` and the attack read model, which
    calls both, the only code that reaches ``_labels``: only through the engine's evaluation
    module, and only for rounds whose manifest says simulated (ADR-006)."""
    entry = _entry(index, run_id, round_id)
    rdir = _round_dir(entry, round_id)
    return index.shared(
        f"evaluation of {entry.id} {rdir.name}", lambda _: _evaluation(index, entry, rdir)
    )


def attack_labels(index: RunIndex, run_id: str) -> dict[str, dict[str, str]]:
    """Round id -> client id -> role, for rounds that no firewall judged and that have therefore
    no evaluation. The same rule: only rounds whose manifest says simulated (ADR-006)."""
    entry = _entry(index, run_id)
    return {
        rid: doc["labels"]
        for rid, doc in detection.load_labels(entry.path).items()
        if rid in entry.rounds and simulated_flag(_manifest(entry.path / rid))[0]
    }


def _evaluation(index: RunIndex, entry: RunEntry, rdir: Path) -> RoundEvaluation:
    # simulated: the manifest's own flag, or a simulator manifest written before the flag
    # existed (IF-ENGINE-4). Anything else, including a missing manifest, is never overlaid.
    sim, _source = simulated_flag(_manifest(rdir))
    if not sim:
        raise ProblemError(
            404,
            "evaluation-unavailable",
            "ground truth is served only for rounds whose manifest says simulated=true",
        )
    rows = clients(index, entry.id, rdir.name)
    labels_doc = detection.load_labels(entry.path).get(rdir.name)
    if labels_doc is None:
        raise ProblemError(404, "evaluation-unavailable", "no ground truth for this round")
    labels: dict[str, str] = labels_doc["labels"]
    audit_path = next(
        p for p in _audit_candidates(index, entry, rdir) if index.relative(p) == rows.audit_log
    )

    def evaluate(*, cut_off: bool = False) -> dict[str, Any]:
        return detection.evaluate_experiment(
            entry.path,
            audit_path=audit_path,
            run_tag=rows.run_tag,
            rounds=[rdir.name],
            cut_off=cut_off,
        )

    try:
        ev = second_look(evaluate)
    except ValueError:  # half a line that stays: the run was cut off there, its whole lines count
        ev = evaluate(cut_off=True)
    if rdir.name not in ev["per_round"] and not rdir.is_dir():
        raise removed()
    m = ev["per_round"][rdir.name]
    verdicts = {r.client_id: r.verdict for r in rows.items}
    return RoundEvaluation(
        overlay="simulation_ground_truth",
        experiment_id=entry.id,
        round_id=rdir.name,
        run_tag=rows.run_tag,
        clients=[
            ClientTruth(client_id=c, role=str(labels[c]), verdict=verdicts[c])
            for c in sorted(labels)
            if c in verdicts
        ],
        precision=_nan_none(m["precision"]),
        recall=_nan_none(m["recall"]),
        f1=_nan_none(m["f1"]),
        honest_fpr=_nan_none(m["honest_fpr"]),
        tp=m["tp"],
        fp=m["fp"],
        fn=m["fn"],
        tn=m["tn"],
        rejected=m["rejected"],
    )
