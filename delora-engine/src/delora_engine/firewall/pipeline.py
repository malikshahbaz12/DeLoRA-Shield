"""Firewall pipeline (IF-ENGINE-1): Stage 0 -> Stage 1 -> Stage 2 -> verdicts -> audit log.

Later stages only see updates that passed earlier ones. Ground truth is never read here
(ADR-006): the pipeline looks only at ``<round_dir>/updates``, ``manifest.json``,
``global_in.safetensors`` and, for decision rule v2, the coordinator's class references
(``reference_dir``, default ``<round_dir>/reference``; ADR-012).
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from delora_common.artifacts import TensorDict, load_artifact
from delora_common.logging_utils import get_logger
from delora_common.policy import FirewallPolicy, policy_hash
from delora_common.registry import get_spec
from delora_common.schemas import Verdict, VerdictRecord
from delora_engine.audit.log import AuditLog
from delora_engine.firewall import attribution as attribution_mod
from delora_engine.firewall import round_result, stage2_temporal
from delora_engine.firewall.stage0_validate import Stage0Result, validate_update
from delora_engine.firewall.stage1_spectral import Stage1Report, analyse, decide
from delora_engine.firewall.verdicts import make_record

log = get_logger("engine.firewall")

_REF_NAME = re.compile(r"^class-(\d+)-s(\d+)\.safetensors$")


def load_class_references(folder: str | Path, model_spec: str) -> dict[int, list[TensorDict]]:
    """class -> reference deltas from ``class-<c>-s<k>.safetensors`` files (ADR-012).

    Only coordinator-produced files are accepted (metadata kind ``coordinator_reference`` and
    the policy's model spec); anything else in the folder is ignored.
    """
    d = Path(folder)
    if not d.is_dir():
        raise FileNotFoundError(
            f"decision rule v2 needs class references in {d} (ADR-012); create them with "
            "delora_client.training.reference.ensure_class_references"
        )
    out: dict[int, list[TensorDict]] = {}
    for p in sorted(d.iterdir()):
        m = _REF_NAME.match(p.name)
        if not m:
            continue
        tensors, meta = load_artifact(p)
        if meta.kind != "coordinator_reference" or meta.model_spec != model_spec:
            raise ValueError(f"{p} is not a {model_spec} coordinator reference ({meta.kind})")
        out.setdefault(int(m.group(1)), []).append(tensors)
    if not out:
        raise FileNotFoundError(f"no class-<c>-s<k>.safetensors references in {d}")
    return out


@dataclass
class FirewallResult:
    """Verdicts for one round plus the Stage 1 report (None if Stage 1 did not run)."""

    round_id: str
    records: list[VerdictRecord]
    stage1: Stage1Report | None
    timing: dict[str, float] = field(default_factory=dict)
    report_dir: Path | None = None

    def allowed(self) -> list[str]:
        return [r.client_id for r in self.records if r.verdict == Verdict.ALLOW]


def policy_tag(policy: FirewallPolicy) -> str:
    """Short folder-safe tag: <version>-<hash8>."""
    return f"{policy.version}-{policy_hash(policy)[:8]}"


def _read_manifest(round_dir: Path) -> dict[str, Any]:
    p = round_dir / "manifest.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _first_flagged(audit_path: Path, run_tag: str | None) -> dict[str, str]:
    """client -> earliest round in which it was QUARANTINEd or BLOCKed under ``run_tag``."""
    out: dict[str, str] = {}
    if not audit_path.exists():
        return out
    for rec in AuditLog(audit_path).read():
        if rec.get("run_tag") != run_tag or rec.get("verdict") not in ("QUARANTINE", "BLOCK"):
            continue
        cid, rnd = rec["client_id"], rec["round_id"]
        if cid not in out or rnd < out[cid]:
            out[cid] = rnd
    return out


def run(
    round_dir: str | Path,
    policy: FirewallPolicy,
    *,
    audit_log: str | Path | None = None,
    run_tag: str | None = None,
    write_report: bool = True,
    reference_dir: str | Path | None = None,
    primary: bool = True,
    attribution: bool | None = None,
    stage2_root: str | Path | None = None,
) -> FirewallResult:
    """Run every stage on one round folder and append verdicts to the audit log.

    Args:
        round_dir: ``runs/<exp>/<round_id>``.
        audit_log: defaults to ``<round_dir>/../audit.jsonl``.
        run_tag: optional label stored on every audit line (e.g. an E-4 variant).
        reference_dir: coordinator class references for decision rule v2 and the alignment
            check (default ``<round_dir>/reference``).
        primary: this run is the round's primary run, so it also writes
            ``<round_dir>/round_result.json`` (I-13). Comparison runs pass False.
        attribution: write ``extra["attribution"]`` for QUARANTINE and BLOCK verdicts (P2-04,
            ADR-017). None = on exactly when the policy has attribution rules. It never changes a
            verdict, score or reason.
        stage2_root: the run's Stage 2 history folder (``<run>/_stage2``), required when the
            policy has a ``stage2`` block (ADR-019). The state lives in
            ``<stage2_root>/<policy tag>/``; this round starts from the state after the previous
            round and writes its own. Only multi-round runs pass it, so independent single-round
            conditions never share a history.
    """
    attr_pol = policy.attribution
    if attribution is None:
        attribution = attr_pol is not None
    if attribution and attr_pol is None:
        raise ValueError("attribution needs policy.attribution rules (ADR-017)")
    rdir = Path(round_dir)
    rid = rdir.name
    manifest = _read_manifest(rdir)
    declared = manifest.get("declared_sha256")
    spec = get_spec(policy.model)
    t0 = time.perf_counter()

    files = sorted(p for p in (rdir / "updates").iterdir() if p.is_file())
    s0: list[Stage0Result] = [
        validate_update(p, round_id=rid, policy=policy, declared_sha256=declared) for p in files
    ]
    t_s0 = time.perf_counter() - t0
    records: list[VerdictRecord] = []
    for res in s0:
        if not res.ok:
            records.append(
                make_record(
                    client_id=res.client_id,
                    round_id=rid,
                    verdict=Verdict.REJECT,
                    stage="stage0",
                    policy=policy,
                    file_sha256=res.file_sha256,
                    reasons=res.reasons,
                    extra={"file": res.path.name},
                )
            )
    passed = [r for r in s0 if r.ok]
    report: Stage1Report | None = None
    t1 = time.perf_counter()
    s1 = policy.stage1
    if s1.enabled and len(passed) >= s1.min_clients:
        global_adapter: TensorDict | None = None
        if s1.representation == "product" or attribution:
            global_adapter, _ = load_artifact(rdir / "global_in.safetensors")
        meta0 = passed[0].meta
        assert meta0 is not None
        refs = None
        if s1.needs_references or attribution:
            refs = load_class_references(reference_dir or rdir / "reference", spec.name)
        report = analyse(
            [r.client_id for r in passed],
            [r.tensors for r in passed if r.tensors is not None],
            s1,
            spec,
            lora_r=policy.lora_r,
            lora_alpha=meta0.lora_alpha,
            global_adapter=global_adapter,
            references=refs,
        )
        decisions = decide(report, s1)
    else:
        decisions = {r.client_id: (False, []) for r in passed}
        if s1.enabled:
            log.warning(
                "stage 1 skipped: too few validated updates",
                extra={"round": rid, "passed": len(passed), "min_clients": s1.min_clients},
            )
    s2 = policy.stage2
    steps: dict[str, stage2_temporal.ClientStep] = {}
    s2_dir: Path | None = None
    new_hist: stage2_temporal.History | None = None
    loaded: str | None = None
    if s2 is None:
        final = stage2_temporal.apply(decisions)
    else:
        if stage2_root is None:
            raise ValueError(
                "policy has a stage2 block: pass stage2_root, the run's Stage 2 history folder "
                "(ADR-019)"
            )
        s2_dir = Path(stage2_root) / policy_tag(policy)
        earlier = sorted(
            p.name
            for p in rdir.parent.iterdir()
            if p.is_dir() and p.name < rid and (p / "updates").is_dir()
        )
        hist = stage2_temporal.load_before(s2_dir, rid, earlier_rounds=earlier)
        loaded = hist.after_round
        residuals = None
        if report is not None and report.residuals is not None:
            residuals = {c: report.residuals[i] for i, c in enumerate(report.client_ids)}
        final, new_hist, steps = stage2_temporal.step(decisions, residuals, hist, s2, rid)
    t_s1 = time.perf_counter() - t1

    audit_path = Path(audit_log) if audit_log else rdir.parent / "audit.jsonl"
    AuditLog(audit_path).close_half_line()  # left by a run that was cut off and is resumed now
    attributions: dict[str, dict[str, Any]] = {}
    if attribution and report is not None:
        assert attr_pol is not None and global_adapter is not None and refs is not None
        flagged = [c for c, (q, b, _) in final.items() if q or b]
        if flagged:
            meta0 = passed[0].meta
            assert meta0 is not None
            rf = attribution_mod.compute_features(
                [r.client_id for r in passed],
                [r.tensors for r in passed if r.tensors is not None],
                spec,
                lora_r=policy.lora_r,
                lora_alpha=meta0.lora_alpha,
                global_adapter=global_adapter,
                references=refs,
                trim=s1.alignment_trim,
                peer_neighbours=s1.peer_neighbours,
            )
            if new_hist is None:
                attributions = attribution_mod.attribute(
                    flagged,
                    rf,
                    attr_pol,
                    round_id=rid,
                    first_flagged=_first_flagged(audit_path, run_tag),
                )
            else:  # P3-06: first flag and rings over rounds from the Stage 2 history
                attributions = attribution_mod.attribute(
                    flagged,
                    rf,
                    attr_pol,
                    round_id=rid,
                    first_flagged=stage2_temporal.first_flagged(new_hist),
                    ring_history={c: (m.ring_rounds, m.partners) for c, m in hist.clients.items()},
                )
                new_hist = stage2_temporal.record_rings(
                    new_hist, attribution_mod.rings(rf, attr_pol.ring_cos)
                )

    sha = {r.client_id: r.file_sha256 for r in passed}
    for cid in sorted(final):
        quarantine, block, reasons = final[cid]
        verdict = Verdict.BLOCK if block else Verdict.QUARANTINE if quarantine else Verdict.ALLOW
        scores: dict[str, float] = {}
        extra: dict[str, Any] = {}
        if report is not None:
            scores = {
                "spectral": report.spectral[cid],
                "peer": report.peer[cid],
                "combined": report.combined[cid],
            }
            if report.projected_peer:
                scores["projected_peer"] = report.projected_peer[cid]
                scores["class_energy"] = report.class_energy[cid]
            for key in ("norm_z", "align_reference", "align_cohort"):
                values = getattr(report, key)
                if values:
                    scores[key] = values[cid]
            extra = {
                "spectral_ratio": report.spectral_ratio,
                "triggered": report.triggered,
                "stage1_seconds": report.seconds,
                "representation": report.representation,
                "centring": report.centring,
                "decision_rule": report.decision_rule,
            }
            if cid in attributions:
                extra["attribution"] = attributions[cid]
        stage: Literal["stage0", "stage1", "stage2"] = "stage1" if report is not None else "stage0"
        if cid in steps:
            st = steps[cid]
            if st.persistence is not None:
                scores["persistence"] = st.persistence
            extra["stage2"] = st.extra()
            if block or (st.probation and not decisions[cid][0]):
                stage = "stage2"
        records.append(
            make_record(
                client_id=cid,
                round_id=rid,
                verdict=verdict,
                stage=stage,
                policy=policy,
                file_sha256=sha[cid],
                scores=scores,
                reasons=reasons,
                round_evidence=report.round_evidence() if report else None,
                extra=extra,
            )
        )
    records.sort(key=lambda r: r.client_id)
    timing = {"stage0_s": t_s0, "stage1_2_s": t_s1, "total_s": time.perf_counter() - t0}

    AuditLog(audit_path).append(records, run_tag=run_tag)
    if s2_dir is not None and new_hist is not None:
        stage2_temporal.save(s2_dir, new_hist, prune_before=loaded)
    out_dir = None
    if write_report:
        folder = (run_tag or policy_tag(policy)).replace("/", "-").replace("|", "__")
        out_dir = rdir / "firewall" / folder
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "verdicts.json").write_text(
            json.dumps([r.model_dump(mode="json") for r in records], indent=1) + "\n", "utf-8"
        )
        if report is not None:
            (out_dir / "stage1_report.json").write_text(
                json.dumps(report.to_dict(), indent=1) + "\n", "utf-8"
            )
        if records:
            rr = round_result.build(
                records,
                report.to_dict() if report is not None else None,
                round_dir=rdir,
                run_tag=run_tag,
                source="pipeline",
            )
            round_result.write(rr, out_dir)
            if primary:
                round_result.write(rr, rdir)
    log.info(
        "firewall round complete",
        extra={
            "round": rid,
            **{v.value: sum(r.verdict == v for r in records) for v in Verdict},
            **timing,
        },
    )
    return FirewallResult(rid, records, report, timing, out_dir)
