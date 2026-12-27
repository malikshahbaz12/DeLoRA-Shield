"""Attack read model (IF-API-21, P5-08): what was attempted in a run and what the firewall saw.

Joins, on the API side only (ADR-006), each round's verdicts and attribution (audit log) with the
ground truth: the simulator's labels, or the roles designated in the Studio database. The engine
never sees either. Nothing is computed with new formulas: a simulator run uses the engine's
evaluation module through :func:`service.evaluation`, a Studio run its session's scoreboard. A run
without ground truth still lists its verdicts and suspected attacks.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from delora_api import service
from delora_api.counted import counted
from delora_api.index import RunEntry, RunIndex
from delora_api.measured import measured
from delora_api.problems import ProblemError
from delora_api.schemas import (
    AttackCell,
    AttackConfig,
    AttackRound,
    AttributionOutcome,
    ClientRow,
    RateCount,
    RunAttacks,
    RunStake,
)
from delora_common.config import BACKDOOR_PAYLOADS
from delora_engine.evaluation import detection
from delora_engine.evaluation.attribution import ATTACK_TO_PAYLOAD, true_class

LABEL_DEFINITION = (
    "Ground truth from the simulator's labels. Recall = attackers quarantined or blocked / all"
    " attackers; honest FPR = honest clients quarantined or blocked / all honest clients. Clients"
    " rejected at Stage 0 are counted in neither."
)
# What to draw for a client when the threshold is on the whole round (decision rule v1), best first.
_CLIENT_SCORES = ("spectral", "combined", "peer")
_ONLY_FOR = {"noise_sigma": ("noise",), "flip_scale": ("sign_flip",)}
_BACKDOOR_KEYS = (
    "trigger",
    "trigger_placement",
    "poison_fraction",
    "target_label",
    "sybil_mode",
    "poison_source",
    "local_epochs",
    "local_batch_size",
)


@dataclass(frozen=True)
class StudioRoundTruth:
    """One Studio round as the session's database and scoreboard give it."""

    attackers: Mapping[str, str]  # submitted id -> attack name (designated malicious)
    attacking: frozenset[str]  # those past their start round
    recall: float | None
    honest_fpr: float | None
    cta: float | None
    asr: float | None
    recall_count: RateCount | None = None
    honest_fpr_count: RateCount | None = None


@dataclass(frozen=True)
class StudioTruth:
    definition: str
    rounds: Mapping[str, StudioRoundTruth]
    settings: Sequence[Mapping[str, Any]] = ()  # each malicious node's AttackSettings


@dataclass(frozen=True)
class _Truth:
    roles: Mapping[str, str]  # client id -> "honest" or the attack name
    attacking: frozenset[str]
    recall: float | None
    honest_fpr: float | None
    recall_count: RateCount | None
    honest_fpr_count: RateCount | None


def _applies(key: str, attack: str) -> bool:
    if key.startswith("adaptive_"):
        return attack == "adaptive_sybil"
    if key in _BACKDOOR_KEYS:
        return attack in BACKDOOR_PAYLOADS
    return attack in _ONLY_FOR.get(key, (attack,))


def _config(attack: Mapping[str, Any]) -> AttackConfig | None:
    """The configured attack with only the settings that attack uses."""
    name = str(attack.get("name", "none"))
    if name == "none":
        return None
    return AttackConfig(
        name=name,
        settings={
            k: v
            for k, v in attack.items()
            if k != "name"
            and _applies(k, name)
            and (v is None or isinstance(v, str | int | float | bool))
        },
    )


def _outcome(row: ClientRow, role: str | None) -> AttributionOutcome | None:
    """Suspected against actual attack; None when either side is missing."""
    if row.attribution is None or role is None:
        return None
    if role == "honest":
        return "false_alarm"
    if row.attribution.payload == "unknown":
        return "not_identified"
    expected = ATTACK_TO_PAYLOAD.get(true_class(role))
    return "correct" if row.attribution.payload == expected else "incorrect"


def _label_truth(index: RunIndex, run_id: str, round_id: str) -> _Truth | None:
    try:
        ev = service.evaluation(index, run_id, round_id)
    except ProblemError as exc:
        if exc.slug == "evaluation-unavailable":
            return None
        raise
    roles = {c.client_id: c.role for c in ev.clients}
    return _Truth(
        roles=roles,
        attacking=frozenset(c for c, r in roles.items() if r != "honest"),
        recall=ev.recall,
        honest_fpr=ev.honest_fpr,
        recall_count=counted(ev.tp, ev.tp + ev.fn),
        honest_fpr_count=counted(ev.fp, ev.fp + ev.tn),
    )


def _unjudged(roles: Mapping[str, str] | None) -> _Truth | None:
    """A round without verdicts: who attacked is known, but nothing was caught or missed."""
    if roles is None:
        return None
    attacking = frozenset(c for c, role in roles.items() if role != "honest")
    return _Truth(roles, attacking, None, None, None, None)


def _score_key(compared: str | None, rows: list[ClientRow]) -> str | None:
    """``compared``: the score the round's rule compares with its threshold."""
    names = [] if compared is None else [compared]
    return next((k for k in (*names, *_CLIENT_SCORES) if any(k in r.scores for r in rows)), None)


def _studio_truth(t: StudioRoundTruth, rows: list[ClientRow]) -> _Truth:
    return _Truth(
        # without rows the round is still under way: the roster says who attacks in it
        roles={r.client_id: t.attackers.get(r.client_id, "honest") for r in rows}
        if rows
        else t.attackers,
        attacking=t.attacking,
        recall=t.recall,
        honest_fpr=t.honest_fpr,
        recall_count=t.recall_count,
        honest_fpr_count=t.honest_fpr_count,
    )


def run_attacks(
    index: RunIndex, run_id: str, studio: StudioTruth | None, stake: RunStake | None = None
) -> RunAttacks:
    """Worked out once for all viewers until the runs folder is scanned again. What comes from the
    database may change in between: a session's roles and rates are part of the question, and the
    stake is added to each answer."""
    answer = index.shared(
        f"attacks of {run_id} with {studio!r}", lambda _: _run_attacks(index, run_id, studio)
    )
    return answer.model_copy(update={"stake": stake})


def _run_attacks(index: RunIndex, run_id: str, studio: StudioTruth | None) -> RunAttacks:
    entry = service._entry(index, run_id)
    metrics = measured(entry)
    rounds: list[AttackRound] = []
    sources: set[str] = set()
    names: set[str] = set()
    labels: dict[str, dict[str, str]] | None = None
    for rid in entry.rounds:
        try:
            rows = service.clients(index, run_id, rid).items
        except ProblemError as exc:
            if exc.slug not in service.NO_VERDICTS:
                raise
            rows = []  # a round still running, or one no firewall judged
        result = service._round_result(entry.path / rid)
        threshold = result.threshold if result is not None else None
        compared = threshold.statistic if threshold else result.measured_only if result else None
        cta, asr = metrics.get(rid, (None, None))
        truth: _Truth | None = None
        if studio is not None and rid in studio.rounds:
            t = studio.rounds[rid]
            truth, cta, asr = _studio_truth(t, rows), t.cta, t.asr
            sources.add("studio_roles")
        elif studio is None:
            if rows:
                truth = _label_truth(index, run_id, rid)
            else:
                labels = service.attack_labels(index, run_id) if labels is None else labels
                truth = _unjudged(labels.get(rid))
            if truth is not None:
                sources.add("simulator_labels")
        attacks = [] if truth is None else [r for r in truth.roles.values() if r != "honest"]
        names.update(attacks)
        key = _score_key(compared, rows)
        cells = []
        for r in rows:
            role = truth.roles.get(r.client_id) if truth is not None else None
            cells.append(
                AttackCell(
                    client_id=r.client_id,
                    verdict=r.verdict,
                    actual=role,
                    attacking=None if truth is None else r.client_id in truth.attacking,
                    attribution=r.attribution,
                    # a sleeper that has not attacked yet has no actual attack to compare with
                    attribution_outcome=None
                    if role not in (None, "honest")
                    and truth is not None
                    and r.client_id not in truth.attacking
                    else _outcome(r, role),
                    score=r.scores.get(key) if key is not None else None,
                )
            )
        rounds.append(
            AttackRound(
                round_id=rid,
                clients=cells,
                threshold=threshold,
                score_key=key,
                attackers=None if truth is None else len(attacks),
                recall=truth.recall if truth is not None else None,
                honest_fpr=truth.honest_fpr if truth is not None else None,
                recall_count=truth.recall_count if truth is not None else None,
                honest_fpr_count=truth.honest_fpr_count if truth is not None else None,
                cta=cta,
                asr=asr,
            )
        )

    first_attack = next((i for i, r in enumerate(rounds) if any(c.attacking for c in r.clients)), 0)
    detected = next(
        (
            i
            for i, r in enumerate(rounds)
            if any(c.attacking and c.verdict.value in detection.FLAGGED for c in r.clients)
        ),
        None,
    )
    return RunAttacks(
        experiment_id=entry.id,
        truth="studio_roles"
        if "studio_roles" in sources
        else "simulator_labels"
        if sources
        else "none",
        definition=studio.definition
        if "studio_roles" in sources and studio is not None
        else LABEL_DEFINITION
        if sources
        else None,
        attacks=_attacks(entry, sorted(names), studio),
        rounds=rounds,
        first_detection_round=None if detected is None else rounds[detected].round_id,
        rounds_to_detection=None if detected is None else detected - first_attack + 1,
        stake=None,
    )


def _attacks(
    entry: RunEntry, names: Sequence[str], studio: StudioTruth | None
) -> list[AttackConfig]:
    """The attacks present, with settings where the simulator recorded them."""
    recorded: dict[str, AttackConfig] = {}
    if studio is not None:
        # nodes may differ: keep only the settings every node running that attack shares
        for node in studio.settings:
            cfg = _config(node)
            if cfg is None:
                continue
            seen = recorded.get(cfg.name)
            shared = cfg.settings if seen is None else seen.settings
            recorded[cfg.name] = AttackConfig(
                name=cfg.name,
                settings={k: v for k, v in cfg.settings.items() if k in shared and shared[k] == v},
            )
    elif names:
        for doc in detection.load_labels(entry.path).values():
            raw = doc.get("attack")
            cfg = _config(raw) if isinstance(raw, dict) else None
            if cfg is not None:
                recorded.setdefault(cfg.name, cfg)
    return [recorded.get(n, AttackConfig(name=n, settings={})) for n in names]
