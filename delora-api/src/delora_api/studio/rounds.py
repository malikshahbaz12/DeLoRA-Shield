"""One Studio round as a normal run (I-28): roster -> round folder -> firewall -> aggregate.

``simulate_round_from_roster`` writes ``runs/studio/<session>/round-NNN`` (run id
``studio--<session>``) with ``lab``, ``studio`` and ``simulated`` set in the manifest. The
firewall (``delora_engine.firewall.pipeline.run``) is given only that folder and the policy: the
updates and their submitted ids. The roster, and with it every designated role, stays with the
caller, which stores it in the studio database and joins verdicts back to nodes through
``submissions`` (scope lock 6). No ``_labels`` folder is written.

Aggregator comparison (I-32) adds two keyword arguments, both defaulting to the behaviour above:
``aggregator`` (any engine aggregator, applied to the updates the firewall allowed) and
``firewall=False`` for a baseline arm, in which every update is aggregated unscreened. A baseline
round records no verdicts (it never ran the firewall, so it has nothing to say about any update)
and is written under ``runs/studio/_baseline/<session>``: folders starting with ``_`` are not runs
in the read API's index, so a baseline round is never mistaken for a firewall run.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from delora_client.simulation.roster import RealRosterContext, Roster, simulate_round_from_roster
from delora_common.artifacts import TensorDict, build_metadata, load_artifact, save_artifact
from delora_common.manifest import environment
from delora_common.policy import FirewallPolicy
from delora_common.sources import run_sources
from delora_engine.aggregation import (
    CONTEXT_AGGREGATORS,
    FoolsGold,
    RoundContext,
    aggregate,
    aggregate_round,
    get_aggregator,
    root_update_from_references,
)
from delora_engine.firewall import pipeline

STUDIO_DIR = "studio"
#: baseline (no-firewall) comparison arms, hidden from the run index by the leading underscore
BASELINE_DIR = "_baseline"
#: the session's Stage 2 history (ADR-019); a leading underscore, so it is never read as a round
STAGE2_DIR = "_stage2"


def _foolsgold_history(out_dir: Path, round_index: int) -> FoolsGold:
    """FoolsGold with the histories of this arm's earlier rounds, keyed by submitted id."""
    fg = FoolsGold()
    for i in range(round_index):
        files = sorted((out_dir / f"round-{i:03d}" / "updates").glob("*.safetensors"))
        if files:
            loaded = [load_artifact(p) for p in files]
            fg([t for t, _ in loaded], [m.client_id for _, m in loaded])
    return fg


def _sources(real: RealRosterContext) -> dict[str, Any]:
    """The exact open-source model and data set every node of a real round trains (N-12)."""
    return run_sources({"model": real.spec.name, "data": {"dataset": real.cfg.data.dataset}})


def experiment_id(session_id: str) -> str:
    return f"{STUDIO_DIR}--{session_id}"


@dataclass(frozen=True)
class NodeVerdict:
    submitted_id: str
    verdict: str
    stage: str
    reasons: list[str]
    scores: dict[str, float]


@dataclass(frozen=True)
class StudioRoundOutcome:
    #: None for a baseline arm (not a run: no firewall, no verdicts)
    experiment_id: str | None
    round_id: str
    round_dir: Path
    #: node id -> verdict (joined through the submitted id)
    verdicts: dict[str, NodeVerdict]
    #: node ids whose update was merged
    merged: list[str]
    global_out: TensorDict | None
    timing_ms: dict[str, float] = field(default_factory=dict)
    #: node id -> the id it submitted under this round
    submitted: dict[str, str] = field(default_factory=dict)

    def summary(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for v in self.verdicts.values():
            out[v.verdict] = out.get(v.verdict, 0) + 1
        return out


def run_round(
    roster: Roster,
    *,
    session_id: str,
    round_index: int,
    seed: int,
    runs_root: Path,
    policy: FirewallPolicy,
    global_state: TensorDict | None = None,
    real: RealRosterContext | None = None,
    reference_dir: Path | None = None,
    aggregator: str = "fedavg",
    firewall: bool = True,
    trimmed_beta: float | None = None,
) -> StudioRoundOutcome:
    t0 = time.perf_counter()
    out_dir = (
        runs_root / STUDIO_DIR / session_id
        if firewall
        else runs_root / STUDIO_DIR / BASELINE_DIR / session_id
    )
    sim = simulate_round_from_roster(
        roster,
        round_index,
        global_state,
        seed,
        out_dir=out_dir,
        real=real,
        extra_manifest={
            "experiment": STUDIO_DIR,
            "lab": True,
            "studio": True,
            "studio_session": session_id,
            "environment": environment(),
            **({} if real is None else {"sources": _sources(real)}),
        },
    )
    t1 = time.perf_counter()
    node_of = {sub: node for node, sub in sim.submissions.items()}
    verdicts: dict[str, NodeVerdict] = {}
    if firewall:
        res = pipeline.run(
            sim.round_dir,
            policy,
            reference_dir=reference_dir,
            primary=True,
            stage2_root=out_dir / STAGE2_DIR if policy.stage2 is not None else None,
        )
        verdicts = {
            node_of[r.client_id]: NodeVerdict(
                r.client_id, r.verdict.value, r.stage, list(r.reasons), dict(r.scores)
            )
            for r in res.records
        }
        allowed = sorted(res.allowed())
        submitted = {r.client_id for r in res.records}
    else:
        allowed = sorted(node_of)
        submitted = set(allowed)
    t2 = time.perf_counter()
    g_in, meta = load_artifact(sim.round_dir / "global_in.safetensors")
    method = (
        "fedavg (engine aggregator, equal weights)"
        if aggregator == "fedavg"
        else f"{aggregator} (engine aggregator"
        + (f", beta {trimmed_beta}" if aggregator == "trimmed_mean" else "")
        + ")"
    )
    agg: dict[str, Any] = {
        "method": method
        if firewall
        else f"{method}, no firewall, client weights in 'weights'"
        if aggregator in ("krum", "foolsgold", "fltrust")
        else f"{method}, every update, no firewall",
        "included": allowed,
        "excluded": sorted(submitted - set(allowed)),
    }
    global_out: TensorDict | None = None
    merged_ids = list(allowed)
    if allowed:
        ups = [load_artifact(sim.round_dir / "updates" / f"{c}.safetensors")[0] for c in allowed]
        if aggregator in CONTEXT_AGGREGATORS:
            # P2-08 client-level baselines: a client with weight 0 is not merged
            ctx = RoundContext(allowed, global_adapter=g_in)
            if aggregator == "foolsgold":
                ctx.foolsgold = _foolsgold_history(out_dir, round_index)
            if aggregator == "fltrust":
                if reference_dir is None:
                    raise ValueError(
                        "FLTrust needs the coordinator's class references (real mode, ADR-012)"
                    )
                ctx.root_update = root_update_from_references(
                    pipeline.load_class_references(reference_dir, meta.model_spec)
                )
            mean, weights = aggregate_round(aggregator, ups, ctx)
            if weights is not None:  # client-level selection (P2-08)
                agg["weights"] = weights
                merged_ids = [c for c in allowed if weights[c] > 0]
                agg["included"] = merged_ids
                agg["excluded"] = sorted(submitted - set(merged_ids))
            agg.update(ctx.info)  # product_mean_svd: dropped_energy (P2-09)
        elif aggregator == "fedavg":
            mean = aggregate("fedavg", ups)
        else:
            kw = {} if trimmed_beta is None else {"beta": trimmed_beta}
            mean = get_aggregator(aggregator, **kw)(ups, None)
        agg["norm"] = float(
            sum(float((v.astype(np.float64) ** 2).sum()) for v in mean.values()) ** 0.5
        )
        global_out = {k: (g_in[k] + mean[k]).astype(np.float32) for k in g_in}
        save_artifact(
            sim.round_dir / "global_out.safetensors",
            global_out,
            build_metadata(
                global_out,
                client_id="coordinator",
                round_id=sim.round_id,
                model_spec=meta.model_spec,
                lora_r=meta.lora_r,
                lora_alpha=meta.lora_alpha,
                kind="global_adapter",
            ),
        )
    (sim.round_dir / "lab_aggregate.json").write_text(json.dumps(agg, indent=1))
    t3 = time.perf_counter()
    return StudioRoundOutcome(
        experiment_id=experiment_id(session_id) if firewall else None,
        round_id=sim.round_id,
        round_dir=sim.round_dir,
        verdicts=verdicts,
        merged=sorted(node_of[c] for c in merged_ids),
        global_out=global_out,
        submitted=dict(sim.submissions),
        timing_ms={
            "simulate": (t1 - t0) * 1000,
            **({"firewall": (t2 - t1) * 1000} if firewall else {}),
            "aggregate": (t3 - t2) * 1000,
            "total": (t3 - t0) * 1000,
        },
    )
