"""How a model was made (IF-API-22): the open-source model, what each round merged, the new adapter.

Everything comes from what the run wrote down itself: the manifest of each round, the record of the
merge, the firewall's verdicts, and the adapter files, whose numbers are hashed again here. No
ground truth is read: neither the labels nor the simulator's notes on an attack (ADR-006).

What "merged" means depends on who made the run:

* a run trained from the command line and a Studio session merge what the firewall allowed and save
  the result, so each round starts from the adapter the one before it made;
* a quick run with real training does the same since 2026-12-23 and says so in its record
  (``saved``); before that, and with generated updates, it recorded the merge and kept no adapter;
* the vulnerability runs (V-1) merge every update, without a firewall, to show what that does;
* a detection experiment judges the updates of one round and merges nothing.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from delora_api import service
from delora_api.index import RunEntry, RunIndex
from delora_api.measured import START, Metrics, federated_rounds, measured
from delora_api.origin import dataset_source, mapping, model_source, text
from delora_api.problems import ProblemError
from delora_api.readers import (
    UnreadableError,
    adapter_content,
    adapter_model,
    read_json,
    update_samples,
)
from delora_api.schemas import (
    AdapterVersion,
    ClientRow,
    LineageNode,
    LineageStep,
    RoundLineage,
)
from delora_engine.firewall.round_result import FILE_NAME

STARTED_FROM = "global_in.safetensors"
MADE = "global_out.safetensors"
#: Kept by the maker of a round while its nodes train (delora_client.simulation).
LIVE_PROGRESS, SIM_PROGRESS = "live_progress.json", "sim_progress.json"


@dataclass(frozen=True)
class _Merge:
    kind: Literal["allowed", "unscreened", "none"]
    method: str | None = None
    #: The clients in the new adapter; None without a merge, or when nobody has written it yet.
    clients: frozenset[str] | None = None
    saved: bool = True


def _allowed(clients: list[Any], method: str | None, *, saved: bool = True) -> _Merge:
    """A merge that let nobody in made no model: it is recorded, and the model stays what it was."""
    merged = frozenset(str(c) for c in clients)
    return _Merge("allowed" if merged else "none", method, merged, saved)


def _ids(manifest: Mapping[str, Any]) -> list[str]:
    ids = manifest.get("client_ids")
    return sorted(str(c) for c in ids) if isinstance(ids, list) else []


def _adapter(path: Path) -> AdapterVersion | None:
    found = adapter_content(path)
    if found is None:
        return None
    content, intact = found
    return AdapterVersion(artifact=path.name, content_sha256=content, intact=intact)


def _merge(entry: RunEntry, rdir: Path, manifest: Mapping[str, Any]) -> _Merge:
    record = read_json(rdir / service.MERGE_RECORD)
    if isinstance(record, dict) and isinstance(record.get("included"), list):
        # Beside the record of an older quick run, global_out is the simulator's own average of
        # every update, which the next round of that simulation started from: not this merge.
        return _allowed(
            record["included"],
            text(record.get("method")),
            saved=manifest.get("studio") is True or record.get("saved") is True,
        )
    if not (rdir / MADE).is_file():
        return _Merge("none")
    method = service.recorded_aggregator(manifest)
    allowed = federated_rounds(entry.path).get(rdir.name, {}).get("allowed")
    if isinstance(allowed, list):
        return _allowed(allowed, method)
    if manifest.get("federated") is True:  # merged and saved; the run is still measuring it
        return _Merge("allowed", method)
    return _Merge("unscreened", method, frozenset(_ids(manifest)))


def _steps(entry: RunEntry) -> list[LineageStep]:
    """Every round so far, without what was measured after it."""
    steps: list[LineageStep] = []
    left_behind: AdapterVersion | None = None
    for rid in entry.rounds:
        rdir = entry.path / rid
        manifest = service._manifest(rdir)
        merge = _merge(entry, rdir, manifest)
        start = _adapter(rdir / STARTED_FROM)
        made = _adapter(rdir / MADE) if merge.kind != "none" and merge.saved else None
        steps.append(
            LineageStep(
                round_id=rid,
                created_utc=text(manifest.get("created_utc")),
                started_from=start,
                made=made,
                continues=None
                if start is None or left_behind is None
                else start.content_sha256 == left_behind.content_sha256,
                merge=merge.kind,
                judged=(rdir / FILE_NAME).is_file(),
                method=merge.method,
                nodes=len(_ids(manifest)),
                merged=None if merge.clients is None else len(merge.clients),
                cta=None,
                asr=None,
            )
        )
        left_behind = start if merge.clients == frozenset() else made
    return steps


@dataclass(frozen=True)
class _Live:
    """What a round under way has written so far."""

    nodes: Mapping[str, Mapping[str, Any]]
    expected: int | None


def _live(entry: RunEntry, rdir: Path) -> _Live:
    """The nodes of a round under way that have trained, from the file its maker keeps while it
    works. The simulator's file also holds its notes on an attack; they are ground truth, and only
    the hash, the samples and the time of a node are ever taken from it (ADR-006)."""
    for name in (LIVE_PROGRESS, SIM_PROGRESS):
        try:
            doc = read_json(rdir / name)
        except UnreadableError:
            continue  # caught while it was written: the next look has it whole
        if not isinstance(doc, dict):
            continue
        nodes = mapping(doc.get("nodes")) if name == LIVE_PROGRESS else doc
        expected = doc.get("expected") if name == LIVE_PROGRESS else None
        if not isinstance(expected, int):
            before = entry.rounds[: entry.rounds.index(rdir.name)]
            known = [len(_ids(service._manifest(entry.path / r))) for r in before]
            expected = next((n for n in reversed(known) if n > 0), None)
        return _Live({str(k): mapping(v) for k, v in nodes.items()}, expected)
    return _Live({}, None)


def _live_nodes(live: _Live) -> list[LineageNode]:
    def number(value: Any) -> float | None:
        return float(value) if isinstance(value, int | float) else None

    return [
        LineageNode(
            client_id=cid,
            update_sha256=text(rec.get("sha256")),
            n_samples=rec["n_samples"] if isinstance(rec.get("n_samples"), int) else None,
            train_seconds=number(rec.get("seconds")),
            verdict=None,
            stage=None,
            reasons=[],
            merged=None,
        )
        for cid, rec in sorted(live.nodes.items())
    ]


def _verdicts(index: RunIndex, entry: RunEntry, rid: str) -> dict[str, ClientRow]:
    try:
        return {r.client_id: r for r in service.clients(index, entry.id, rid).items}
    except ProblemError as exc:
        if exc.slug not in service.NO_VERDICTS:
            raise
        return {}  # no firewall judged it, or not yet


def _nodes(
    index: RunIndex, entry: RunEntry, rdir: Path, manifest: Mapping[str, Any]
) -> list[LineageNode]:
    rows = _verdicts(index, entry, rdir.name)
    merged = _merge(entry, rdir, manifest).clients or None
    declared, samples = (
        mapping(manifest.get("declared_sha256")),
        mapping(manifest.get("n_samples")),
    )
    timing = mapping(manifest.get("timing_s"))
    generated = text(manifest.get("generator")) is not None

    def node(cid: str) -> LineageNode:
        row = rows.get(cid)
        n = samples.get(cid)
        if n is None and not generated:  # a real Studio round leaves it in the update's header
            n = update_samples(rdir / "updates" / f"{cid}.safetensors")
        return LineageNode(
            client_id=cid,
            update_sha256=text(declared.get(cid)),
            n_samples=n if isinstance(n, int) and n > 0 else None,
            train_seconds=timing.get(f"client:{cid}"),
            verdict=row.verdict if row else None,
            stage=row.stage if row else None,
            reasons=row.reasons if row else [],
            merged=None if merged is None else cid in merged,
        )

    return [node(cid) for cid in sorted({*_ids(manifest), *rows})]


def _made_by(entry: RunEntry, rdir: Path) -> Mapping[str, Any]:
    """What a round under way is made of: its run's other rounds say it, or the adapter it started
    from, which names its model."""
    for rid in reversed(entry.rounds):
        manifest = service._manifest(entry.path / rid)
        if _ids(manifest):
            return manifest
    return {"model_spec": adapter_model(rdir / STARTED_FROM)}


def round_lineage(
    index: RunIndex,
    run_id: str,
    round_id: str,
    studio: Mapping[str, Metrics],
    at_work: Callable[[RunEntry, Path], bool],
) -> RoundLineage:
    """``studio``: what a Studio session measured, by round id (its database, not a run file).
    ``at_work``: whether somebody still works on a round without verdicts."""
    entry = service._entry(index, run_id, round_id)
    rdir = service._round_dir(entry, round_id)
    manifest = service._manifest(rdir)
    metrics = {**measured(entry), **studio}
    # The manifest names the nodes only when all of them have trained.
    ids = _ids(manifest)
    live = None if ids else _live(entry, rdir)
    if live is not None:
        manifest = dict(_made_by(entry, rdir))
    lora = mapping(mapping(manifest.get("config")).get("lora"))

    def after(step: str) -> Metrics:
        return metrics.get(step, (None, None))

    # Of the scan it is kept for: this request may have found the run in an older one.
    steps = index.shared(f"steps of {entry.id}", lambda runs: _steps(runs.get(entry.id, entry)))
    start_cta, start_asr = after(START)
    settled = any(s.round_id == rdir.name and (s.judged or s.merge != "none") for s in steps)
    working = not settled and at_work(entry, rdir)
    return RoundLineage(
        experiment_id=entry.id,
        round_id=rdir.name,
        model=model_source(manifest),
        generator=text(manifest.get("generator")),
        dataset=dataset_source(manifest),
        lora_r=lora.get("r"),
        lora_alpha=lora.get("alpha"),
        start_cta=start_cta,
        start_asr=start_asr,
        steps=[
            s.model_copy(update=dict(zip(("cta", "asr"), after(s.round_id), strict=True)))
            for s in steps
        ],
        nodes=_nodes(index, entry, rdir, manifest) if live is None else _live_nodes(live),
        under_way=working,
        abandoned=not settled and not working,
        expected=None if settled else len(ids) if live is None else live.expected,
        live=entry.experiment == "live",
    )
