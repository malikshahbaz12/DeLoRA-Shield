"""Round simulator with isolated ground truth (I-08, ADR-005, ADR-006).

Layout written for one experiment::

    runs/<exp>/<round_id>/global_in.safetensors      global adapter at round start
    runs/<exp>/<round_id>/updates/<client_id>.safetensors   adapter DELTAS (what the firewall sees)
    runs/<exp>/<round_id>/manifest.json               config, versions, seeds, DECLARED file hashes
    runs/<exp>/<round_id>/global_out.safetensors      after aggregation (multi-round chains only)
    runs/<exp>/_labels/<round_id>.json                ground truth (honest | attack name)

``_labels`` sits outside the round folder on purpose: the firewall is pointed at a round
folder and never sees who the attackers are. The manifest holds no attacker information.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from torch import nn

from delora_client.attacks import Attack, make_attack
from delora_client.data.partition import cap_partitions, dirichlet_partition, js_distance
from delora_client.training.delta import adapter_delta, apply_delta
from delora_client.training.lora_trainer import train_lora
from delora_common.artifacts import TensorDict, build_metadata, load_artifact, save_artifact
from delora_common.config import ExperimentConfig, attacker_train
from delora_common.hashing import sha256_file
from delora_common.logging_utils import get_logger
from delora_common.manifest import build_manifest, write_manifest
from delora_common.registry import ModelSpec, get_spec
from delora_common.textdata import (
    PROMPT_VERSION,
    TextSplit,
    label_token_ids,
    label_words,
    sample_indices,
)

log = get_logger("client.simulation")

Aggregator = Callable[[list[TensorDict], list[float]], TensorDict]
LABELS_DIR = "_labels"


def client_id(i: int) -> str:
    """Stable client id (ADR-005). Later replaced by a wallet address."""
    return f"client-{i:02d}"


def round_id(r: int) -> str:
    """Round folder name."""
    return f"round-{r:03d}"


def select_attackers(n_clients: int, ratio: float, seed: int) -> list[int]:
    """Deterministically choose ``round(ratio * n_clients)`` attacker indices (sorted)."""
    if not 0.0 <= ratio <= 1.0:
        raise ValueError(f"attacker ratio must be in [0, 1], got {ratio}")
    k = round(ratio * n_clients)
    rng = np.random.default_rng(seed)
    return sorted(int(i) for i in rng.choice(n_clients, size=k, replace=False))


def fedavg_fallback(deltas: list[TensorDict], weights: list[float]) -> TensorDict:
    """Sample-weighted mean; used when no aggregator is injected."""
    w = np.asarray(weights, dtype=np.float64)
    w = w / w.sum()
    return {
        k: np.sum([wi * d[k] for wi, d in zip(w, deltas, strict=True)], axis=0).astype(np.float32)
        for k in deltas[0]
    }


@dataclass
class ClientData:
    """Partitioned local datasets (index arrays into ``train``)."""

    train: TextSplit
    pool: np.ndarray
    parts: list[np.ndarray]


def partition_clients(cfg: ExperimentConfig, train: TextSplit) -> ClientData:
    """Sample the training pool, Dirichlet-partition it and apply the per-client cap."""
    d = cfg.data
    pool = sample_indices(len(train), d.pool_size, d.seed)
    parts_rel = dirichlet_partition(
        train.labels[pool], d.n_clients, d.dirichlet_alpha, d.seed, d.min_samples
    )
    parts_rel = cap_partitions(parts_rel, d.max_samples_per_client, d.seed + 1)
    return ClientData(train=train, pool=pool, parts=[pool[p] for p in parts_rel])


@dataclass
class SimContext:
    """Everything a round needs that stays fixed across rounds."""

    cfg: ExperimentConfig
    exp_dir: Path
    spec: ModelSpec
    tokenizer: Any
    base_with_head: nn.Module
    data: ClientData
    attackers: list[int]
    attack: Attack
    skew: dict[str, float] = field(default_factory=dict)
    extra_manifest: dict[str, Any] = field(default_factory=dict)
    #: Causal LMs only (ADR-018): label words of the prompt task; empty for seq-cls models.
    label_words: tuple[str, ...] = ()

    @classmethod
    def create(
        cls,
        cfg: ExperimentConfig,
        exp_dir: Path,
        tokenizer: Any,
        base_with_head: nn.Module,
        data: ClientData,
    ) -> SimContext:
        a = cfg.attack
        attackers = (
            []
            if a.name == "none"
            else select_attackers(cfg.data.n_clients, a.attacker_ratio, a.selection_seed)
        )
        y = data.train.labels
        n_classes = int(y.max()) + 1
        global_mix = np.bincount(y[data.pool], minlength=n_classes).astype(np.float64)
        skew = {
            client_id(i): js_distance(
                np.bincount(y[p], minlength=n_classes).astype(np.float64) + 1e-12, global_mix
            )
            for i, p in enumerate(data.parts)
        }
        spec = get_spec(cfg.model)
        words: tuple[str, ...] = ()
        extra: dict[str, Any] = {}
        if spec.task == "causal-lm":
            words = label_words(cfg.data.dataset)
            extra["prompt_task"] = {
                "version": PROMPT_VERSION,
                "label_words": list(words),
                "label_scoring": label_token_ids(tokenizer, words).mode,
            }
        return cls(
            cfg,
            exp_dir,
            spec,
            tokenizer,
            base_with_head,
            data,
            attackers,
            make_attack(a),
            skew,
            extra,
            words,
        )


@dataclass(frozen=True)
class RoundResult:
    """Paths and per-client info of one simulated round."""

    round_dir: Path
    round_id: str
    deltas: dict[str, TensorDict]
    n_samples: dict[str, int]
    manifest_path: Path
    labels_path: Path


ATTACK_DIR = "_attack"  # ring-level attacks: members' plain updates (ground-truth side, ADR-022)


def _client_seed(base: int, r: int, i: int) -> int:
    return (base * 1_000_003 + r * 1009 + i) % (2**31)


def delta_norm(delta: TensorDict) -> float:
    return float(np.sqrt(sum(float((v.astype(np.float64) ** 2).sum()) for v in delta.values())))


@dataclass
class _Submission:
    delta: TensorDict
    n_samples: int
    stats: dict[str, Any]
    seconds: float


@dataclass
class _RingRound:
    """One round of a ring-level attack (ADR-022 decision 5): every member's plain update is kept
    in ``<run>/_attack/<round>/`` until the whole ring has trained, then the ring transforms and
    submits them together. An interrupted round resumes from the kept updates."""

    ctx: SimContext
    folder: Path
    round_id: str
    records: dict[str, dict[str, Any]]
    plain: dict[str, TensorDict] = field(default_factory=dict)
    #: every member's submitted update is already in the round folder
    done: bool = False

    @classmethod
    def open(cls, ctx: SimContext, rid: str, upd_dir: Path, progress: dict[str, Any]) -> _RingRound:
        folder = ctx.exp_dir / ATTACK_DIR / rid
        folder.mkdir(parents=True, exist_ok=True)
        p = folder / "ring.json"
        ring = cls(ctx, folder, rid, json.loads(p.read_text()) if p.exists() else {})
        paths = {c: upd_dir / f"{c}.safetensors" for c in map(client_id, ctx.attackers)}
        ring.done = all(
            c in progress and f.exists() and sha256_file(f) == progress[c]["sha256"]
            for c, f in paths.items()
        )
        return ring

    def _save(self) -> None:
        p = self.folder / "ring.json"
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.records, indent=1) + "\n", encoding="utf-8")
        tmp.replace(p)

    def load_plain(self, cid: str) -> bool:
        rec, path = self.records.get(cid), self.folder / f"{cid}.safetensors"
        if rec is None or not path.exists() or sha256_file(path) != rec["sha256"]:
            return False
        self.plain[cid], _ = load_artifact(path)
        return True

    def add_plain(
        self,
        cid: str,
        delta: TensorDict,
        n_samples: int,
        seed: int,
        stats: dict[str, Any],
        seconds: float,
        shadow_norm: float | None,
    ) -> None:
        path = self.folder / f"{cid}.safetensors"
        meta = build_metadata(
            delta,
            client_id=cid,
            round_id=self.round_id,
            model_spec=self.ctx.spec.name,
            lora_r=self.ctx.cfg.lora.r,
            lora_alpha=self.ctx.cfg.lora.alpha,
            n_samples=n_samples,
        )
        save_artifact(path, delta, meta)
        self.plain[cid] = delta
        self.records[cid] = {
            "sha256": sha256_file(path),
            "n_samples": n_samples,
            "seed": seed,
            "stats": stats,
            "seconds": seconds,
            "shadow_norm": shadow_norm,
        }
        self._save()

    def stats(self, cid: str) -> dict[str, Any]:
        return dict(self.records.get(cid, {}).get("stats", {}))

    def submit(self) -> dict[str, _Submission]:
        recs = self.records
        shadow = (
            {c: float(recs[c]["shadow_norm"]) for c in self.plain}
            if self.ctx.attack.needs_shadow
            else None
        )
        out, stats = self.ctx.attack.ring_post(
            self.plain, seeds={c: int(recs[c]["seed"]) for c in self.plain}, shadow_norms=shadow
        )
        for c, extra in stats.items():
            recs[c]["stats"] = {**recs[c]["stats"], **extra}
        self._save()
        return {
            c: _Submission(d, int(recs[c]["n_samples"]), self.stats(c), float(recs[c]["seconds"]))
            for c, d in out.items()
        }


def simulate_round(ctx: SimContext, r: int, global_in: TensorDict) -> RoundResult:
    """Train every client for round ``r`` starting from ``global_in``; write the round folder.

    Resume: a client whose update file exists and matches the recorded sha256 is skipped.
    """
    cfg = ctx.cfg
    rid = round_id(r)
    rdir = ctx.exp_dir / rid
    upd_dir = rdir / "updates"
    upd_dir.mkdir(parents=True, exist_ok=True)
    gmeta = build_metadata(
        global_in,
        client_id="coordinator",
        round_id=rid,
        model_spec=ctx.spec.name,
        lora_r=cfg.lora.r,
        lora_alpha=cfg.lora.alpha,
        kind="global_adapter",
    )
    save_artifact(rdir / "global_in.safetensors", global_in, gmeta)

    progress_path = rdir / "sim_progress.json"
    progress: dict[str, Any] = (
        json.loads(progress_path.read_text()) if progress_path.exists() else {}
    )
    attackers = set(ctx.attackers)
    same_data_src = ctx.attackers[0] if ctx.attackers else None
    deltas: dict[str, TensorDict] = {}
    n_samples: dict[str, int] = {}
    labels: dict[str, str] = {}
    attack_stats: dict[str, Any] = {}
    timing: dict[str, float] = {}

    active = ctx.attack.active(r)
    ring = (
        _RingRound.open(ctx, rid, upd_dir, progress) if ctx.attack.ring_level and active else None
    )

    for i in range(cfg.data.n_clients):
        cid = client_id(i)
        is_attacker = i in attackers and active  # a dormant attacker trains like an honest client
        in_ring = is_attacker and ring is not None
        labels[cid] = cfg.attack.name if i in attackers else "honest"
        path = upd_dir / f"{cid}.safetensors"
        if in_ring and ring is not None and not ring.done and ring.load_plain(cid):
            log.info("resume: attacker already trained", extra={"client_id": cid, "round": rid})
            continue
        rec = None if in_ring and ring is not None and not ring.done else progress.get(cid)
        if rec and path.exists() and sha256_file(path) == rec["sha256"]:
            tensors, meta = load_artifact(path)
            deltas[cid], n_samples[cid] = tensors, meta.n_samples
            attack_stats[cid] = (
                ring.stats(cid) if in_ring and ring is not None else rec.get("attack_stats", {})
            )
            timing[cid] = rec.get("seconds", 0.0)
            log.info("resume: skipping completed client", extra={"client_id": cid, "round": rid})
            continue

        seed = _client_seed(cfg.train.seed, r, i)
        rng = np.random.default_rng(seed)
        src = i
        if is_attacker and cfg.attack.sybil_mode == "same_data" and same_data_src is not None:
            src = same_data_src
        local = ctx.data.train.subset(ctx.data.parts[src])
        texts, ys = local.texts, local.labels
        stats: dict[str, Any] = {}
        if is_attacker:
            texts, ys, stats = ctx.attack.poison_data(texts, ys, rng)

        res = train_lora(
            ctx.base_with_head,
            ctx.spec,
            ctx.tokenizer,
            texts,
            ys,
            global_adapter=global_in,
            lora=cfg.lora,
            train=attacker_train(cfg.train, cfg.attack) if is_attacker else cfg.train,
            seed=seed,
            label_words=ctx.label_words,
        )
        delta = adapter_delta(res.adapter, global_in)
        if in_ring and ring is not None:  # submitted after the whole ring has trained
            shadow, extra_s = None, 0.0
            if ctx.attack.needs_shadow:
                own = ctx.data.train.subset(ctx.data.parts[i])
                clean = train_lora(
                    ctx.base_with_head,
                    ctx.spec,
                    ctx.tokenizer,
                    own.texts,
                    own.labels,
                    global_adapter=global_in,
                    lora=cfg.lora,
                    train=cfg.train,
                    seed=seed,
                    label_words=ctx.label_words,
                )
                shadow = delta_norm(adapter_delta(clean.adapter, global_in))
                extra_s = clean.seconds
            ring.add_plain(cid, delta, res.n_samples, seed, stats, res.seconds + extra_s, shadow)
            continue
        if is_attacker:
            delta = ctx.attack.post_process(delta, rng)
        meta = build_metadata(
            delta,
            client_id=cid,
            round_id=rid,
            model_spec=ctx.spec.name,
            lora_r=cfg.lora.r,
            lora_alpha=cfg.lora.alpha,
            n_samples=res.n_samples,
        )
        save_artifact(path, delta, meta)
        deltas[cid], n_samples[cid] = delta, res.n_samples
        attack_stats[cid] = stats
        timing[cid] = res.seconds
        progress[cid] = {"sha256": sha256_file(path), "seconds": res.seconds, "attack_stats": stats}
        progress_path.write_text(json.dumps(progress, indent=1), encoding="utf-8")
        log.info(
            "client trained",
            extra={
                "client_id": cid,
                "round": rid,
                "n": res.n_samples,
                "sps": round(res.samples_per_second, 1),
                "loss": round(res.final_loss, 4),
            },
        )

    if ring is not None and not ring.done:
        for cid, sub in ring.submit().items():
            meta = build_metadata(
                sub.delta,
                client_id=cid,
                round_id=rid,
                model_spec=ctx.spec.name,
                lora_r=cfg.lora.r,
                lora_alpha=cfg.lora.alpha,
                n_samples=sub.n_samples,
            )
            path = upd_dir / f"{cid}.safetensors"
            save_artifact(path, sub.delta, meta)
            deltas[cid], n_samples[cid] = sub.delta, sub.n_samples
            attack_stats[cid], timing[cid] = sub.stats, sub.seconds
            # The round folder never says who attacks: ring stats stay under _attack/ and _labels/.
            progress[cid] = {
                "sha256": sha256_file(path),
                "seconds": sub.seconds,
                "attack_stats": {},
            }
        progress_path.write_text(json.dumps(progress, indent=1), encoding="utf-8")

    declared = {cid: sha256_file(upd_dir / f"{cid}.safetensors") for cid in sorted(deltas)}
    manifest = build_manifest(
        kind="round",
        # attack/sweep settings reveal who attacks: they go to _labels only (ADR-006)
        config=cfg.model_dump(mode="json", exclude={"attack", "sweep", "name"}),
        seeds={"train": cfg.train.seed, "data": cfg.data.seed, "round": r},
        artifacts={"global_in": rdir / "global_in.safetensors"},
        timing={
            "clients_total": float(sum(timing.values())),
            **{f"client:{k}": v for k, v in timing.items()},
        },
    )
    manifest.update(
        {
            "round_id": rid,
            "simulated": True,  # produced by this simulator, not by real clients (ADR-006, I-13)
            "experiment": cfg.name.split(".", 1)[0],
            "model_spec": ctx.spec.name,
            "client_ids": sorted(deltas),
            "declared_sha256": declared,
            "n_samples": n_samples,
            **ctx.extra_manifest,
        }
    )
    manifest_path = write_manifest(rdir / "manifest.json", manifest)

    labels_path = ctx.exp_dir / LABELS_DIR / f"{rid}.json"
    labels_path.parent.mkdir(parents=True, exist_ok=True)
    labels_path.write_text(
        json.dumps(
            {
                "round_id": rid,
                "labels": labels,
                "attack": cfg.attack.model_dump(),
                "attack_stats": attack_stats,
                "client_skew": ctx.skew,
                # ring-level attacks may be dormant in a round (ADR-022)
                **(
                    {"active": sorted(client_id(i) for i in attackers) if active else []}
                    if ctx.attack.ring_level
                    else {}
                ),
            },
            indent=1,
        )
        + "\n",
        encoding="utf-8",
    )
    return RoundResult(rdir, rid, deltas, n_samples, manifest_path, labels_path)


def simulate_rounds(
    ctx: SimContext,
    global0: TensorDict,
    *,
    aggregator: Aggregator | None = None,
    on_round_end: Callable[[int, RoundResult, TensorDict], None] | None = None,
) -> list[RoundResult]:
    """Run ``cfg.simulation.n_rounds`` rounds; each starts from the previous aggregate."""
    agg = aggregator or fedavg_fallback
    global_adapter = global0
    results: list[RoundResult] = []
    for r in range(ctx.cfg.simulation.n_rounds):
        t0 = time.perf_counter()
        res = simulate_round(ctx, r, global_adapter)
        ids = sorted(res.deltas)
        agg_delta = agg([res.deltas[c] for c in ids], [float(res.n_samples[c]) for c in ids])
        global_adapter = apply_delta(global_adapter, agg_delta)
        gmeta = build_metadata(
            global_adapter,
            client_id="coordinator",
            round_id=res.round_id,
            model_spec=ctx.spec.name,
            lora_r=ctx.cfg.lora.r,
            lora_alpha=ctx.cfg.lora.alpha,
            kind="global_adapter",
        )
        save_artifact(res.round_dir / "global_out.safetensors", global_adapter, gmeta)
        log.info(
            "round complete", extra={"round": res.round_id, "seconds": time.perf_counter() - t0}
        )
        if on_round_end is not None:
            on_round_end(r, res, global_adapter)
        results.append(res)
    return results
