"""Roster-based round simulation (I-28, ADR-014): a round from an explicit list of nodes.

The ratio-based simulator (``simulate_round``: ``n_clients`` and an attacker ratio) is unchanged;
this module sits beside it. A roster names every node, its designated role and its profile:

* honest: ``sample_count`` and ``data_profile`` (IID, or Dirichlet label skew with ``alpha``);
* malicious: additionally ``attack`` (a registry attack, ``delora_client.attacks``) with
  ``attack_params`` (AttackSettings fields that attack reads), ``ring_id`` (members of a ring
  share the attack, trigger and target), ``start_round`` (a sleeper behaves honestly before it)
  and ``identity_rotation`` (it submits under a fresh id every attacking round).

Nodes take part in rounds ``join_round <= r < leave_round``.

ROLE ISOLATION (scope lock 6). The designated role and the profile are used here to *produce*
updates and are never written: update files carry only the submitted id and sample count, the
round manifest only the submitted ids, and there is no ``_labels`` folder. The caller (the
Studio) keeps the roster in its own database; the firewall sees only the round folder.

Two modes:

* ``synthetic``: rows in the ``distilbert-tiny`` factor space from the DR-002 testbed
  (``delora_common.synthetic``) extended per node profile; see ADR-014 for the model. Untargeted
  registry attacks (``noise``, ``sign_flip``) run their own ``post_process`` on the synthetic
  update; ``backdoor`` is the testbed's shared trigger direction (it poisons data, which has no
  synthetic counterpart). ``adaptive_sybil`` (ADR-022) is that direction plus its ring step, and
  the member's honest row stands in for the shadow update.
* ``real``: the existing LoRA training code per node (``train_lora``), with the registry attack's
  ``poison_data`` and ``post_process``, exactly as ``simulate_round`` uses them. Ring-level
  attacks transform a ring's updates together after every node has trained.
"""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator

from delora_client.attacks import ATTACKS, make_attack
from delora_common.artifacts import TensorDict
from delora_common.config import BACKDOOR_PAYLOADS, AttackSettings
from delora_common.synthetic import (
    DIM,
    NAMES,
    SHAPES,
    honest_rows,
    sybil_rows,
    unit,
    vec_to_tensors,
    write_named_round,
)

NODE_ID_PATTERN = r"^[A-Za-z0-9_-]{1,32}$"
ROTATED_PREFIX = "n"  # rotated ids: "n" + 11 hex characters

# Synthetic testbed constants, the same values as the Detection Lab scenario
# (delora_api.lab.scenario; a test keeps them equal).
TASK_WEIGHT = 0.5
TRIGGER_WEIGHT = 0.8
SYBIL_NOISE = 0.3
# Per-node extensions (ADR-014).
REFERENCE_SAMPLES = 200  # sample_count at which an honest update has the testbed's noise level
N_CLASSES = 4  # AG News
SKEW_WEIGHT = 0.4  # weight of a node's class-mix deviation under Dirichlet label skew
DEFAULT_POISON_FRACTION = 0.3  # AttackSettings default; backdoor strength is relative to it


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class DataProfile(_M):
    """A node's local label distribution."""

    kind: Literal["iid", "dirichlet"] = Field("iid", description="iid or Dirichlet label skew.")
    alpha: float = Field(
        0.5, gt=0.0, le=100.0, description="Dirichlet concentration (kind=dirichlet only)."
    )


class NodeProfile(_M):
    """How a node behaves. The malicious fields must stay at their defaults for honest nodes."""

    sample_count: int = Field(200, ge=10, le=2000, description="Local training samples.")
    data_profile: DataProfile = Field(default_factory=DataProfile)  # type: ignore[arg-type]
    attack: str | None = Field(None, description="Registry attack id (malicious only).")
    attack_params: dict[str, Any] = Field(
        default_factory=dict, description="AttackSettings fields the attack reads."
    )
    ring_id: str | None = Field(None, pattern=NODE_ID_PATTERN, description="Sybil ring.")
    start_round: int = Field(0, ge=0, description="Sleeper: first round it attacks.")
    identity_rotation: bool = Field(False, description="Fresh id every attacking round.")


class RosterNode(_M):
    node_id: str = Field(..., pattern=NODE_ID_PATTERN)
    designated_role: Literal["honest", "malicious"]
    join_round: int = Field(0, ge=0)
    leave_round: int | None = Field(None, ge=1, description="First round it no longer takes part.")
    profile: NodeProfile = Field(default_factory=NodeProfile)  # type: ignore[arg-type]

    @model_validator(mode="after")
    def _check(self) -> RosterNode:
        p = self.profile
        if self.leave_round is not None and self.leave_round <= self.join_round:
            raise ValueError("leave_round must be after join_round")
        if self.designated_role == "honest":
            if (
                p.attack is not None
                or p.attack_params
                or p.ring_id is not None
                or p.start_round
                or p.identity_rotation
            ):
                raise ValueError("an honest node has no attack, ring, sleeper or rotation settings")
            return self
        if p.attack is None:
            raise ValueError("a malicious node needs an attack")
        cls = ATTACKS.get(p.attack)
        if cls is None or p.attack == "none":
            raise ValueError(
                f"unknown attack {p.attack!r}; known: {sorted(set(ATTACKS) - {'none'})}"
            )
        if not cls.implemented:
            raise ValueError(f"attack {p.attack!r} is not implemented (arrives in {cls.milestone})")
        extra = set(p.attack_params) - set(cls.params)
        if extra:
            raise ValueError(f"attack {p.attack!r} does not read {sorted(extra)}")
        self.attack_settings()  # ranges and types, from AttackSettings
        return self

    def attack_settings(self) -> AttackSettings:
        """The node's AttackSettings (honest nodes: ``name='none'``)."""
        p = self.profile
        if self.designated_role == "honest" or p.attack is None:
            return AttackSettings.model_validate({})
        return AttackSettings.model_validate({"name": p.attack, **p.attack_params})

    def active(self, r: int) -> bool:
        return self.join_round <= r and (self.leave_round is None or r < self.leave_round)

    def attacking(self, r: int) -> bool:
        """Malicious, past its start round, and its attack is active in round ``r`` (an adaptive
        attack may sleep or skip rounds, ADR-022)."""
        return (
            self.designated_role == "malicious"
            and r >= self.profile.start_round
            and make_attack(self.attack_settings()).active(r)
        )


class Roster(_M):
    mode: Literal["synthetic", "real"] = "synthetic"
    nodes: list[RosterNode] = Field(..., min_length=1)

    @model_validator(mode="after")
    def _check(self) -> Roster:
        ids = [n.node_id for n in self.nodes]
        dup = sorted({i for i in ids if ids.count(i) > 1})
        if dup:
            raise ValueError(f"duplicate node ids: {dup}")
        rings: dict[str, tuple[Any, ...]] = {}
        for n in self.nodes:
            ring = n.profile.ring_id
            if ring is None:
                continue
            s = n.attack_settings()
            key: tuple[Any, ...] = (n.profile.attack, s.trigger, s.target_label)
            if make_attack(s).ring_level:  # the ring acts as one: same tactics too (ADR-022)
                key += tuple(getattr(s, f) for f in type(s).model_fields if f[:9] == "adaptive_")
            if rings.setdefault(ring, key) != key:
                raise ValueError(
                    f"ring {ring!r}: members must share attack, trigger, target and adaptive tactics"
                )
        return self

    def by_id(self) -> dict[str, RosterNode]:
        return {n.node_id: n for n in self.nodes}


def _h(text: str) -> int:
    return int(hashlib.sha256(text.encode()).hexdigest()[:8], 16)


def submitted_id(node: RosterNode, r: int, seed: int) -> str:
    """The id the node submits under in round ``r``: its node id, or a fresh pseudonym in every
    round it attacks with identity rotation."""
    if node.profile.identity_rotation and node.attacking(r):
        digest = hashlib.sha256(f"{seed}:{node.node_id}:{r}".encode()).hexdigest()
        return f"{ROTATED_PREFIX}{digest[:11]}"
    return node.node_id


@dataclass(frozen=True)
class RosterRound:
    """What the caller needs to join verdicts back to nodes. ``submissions`` maps node id to the
    id the firewall saw; roles are not repeated here (the caller holds the roster)."""

    round_dir: Path
    round_id: str
    submissions: dict[str, str]
    n_samples: dict[str, int]
    seconds: float


def tensors_to_vec(t: TensorDict) -> np.ndarray:
    return np.concatenate([np.asarray(t[k], dtype=np.float64).reshape(-1) for k in NAMES])


# ------------------------------------------------------------------ synthetic


def _task(seed: int) -> np.ndarray:
    return unit(np.random.default_rng([seed, 1]))  # same task direction as the lab scenario


def _class_dirs(seed: int) -> np.ndarray:
    return np.stack([unit(np.random.default_rng([seed, 3, k])) for k in range(N_CLASSES)])


def _class_mix(node: RosterNode, seed: int) -> np.ndarray:
    """The node's local class proportions; fixed for the node across rounds."""
    dp = node.profile.data_profile
    if dp.kind == "iid":
        return np.full(N_CLASSES, 1.0 / N_CLASSES)
    rng = np.random.default_rng([seed, 4, _h(node.node_id)])
    return rng.dirichlet(np.full(N_CLASSES, dp.alpha))


def _trigger_dir(seed: int, settings: AttackSettings) -> np.ndarray:
    """Shared by every node with the same trigger and target (a ring shares both)."""
    return unit(np.random.default_rng([seed, 2, _h(settings.trigger), settings.target_label]))


def synthetic_row(node: RosterNode, r: int, seed: int) -> np.ndarray:
    """One node's synthetic update vector for round ``r``; deterministic in (node, r, seed) and
    independent of the other nodes, so adding a node never changes another node's update."""
    rng = np.random.default_rng([seed, r, _h(node.node_id)])
    p = node.profile
    if node.attacking(r) and p.attack in BACKDOOR_PAYLOADS:
        s = node.attack_settings()
        fraction = s.poison_fraction * s.adaptive_strength  # strength 1 unless adaptive
        strength = TRIGGER_WEIGHT * fraction / DEFAULT_POISON_FRACTION
        row = sybil_rows(
            1,
            rng,
            strength * _trigger_dir(seed, s),
            noise=SYBIL_NOISE,
            common=TASK_WEIGHT,
            c=_task(seed),
        )[0]
        return np.asarray(row, dtype=np.float64)
    row = _honest_synthetic(node, rng, seed)
    if node.attacking(r):  # untargeted registry attacks transform the honest update
        attack = make_attack(node.attack_settings())
        row = tensors_to_vec(attack.post_process(vec_to_tensors(row), rng))
    return np.asarray(row, dtype=np.float64)


def _honest_synthetic(node: RosterNode, rng: np.random.Generator, seed: int) -> np.ndarray:
    scale = (REFERENCE_SAMPLES / node.profile.sample_count) ** 0.25
    row = scale * honest_rows(1, rng)[0] + TASK_WEIGHT * _task(seed)
    mix = _class_mix(node, seed)
    return np.asarray(row + SKEW_WEIGHT * (mix - 1.0 / N_CLASSES) @ _class_dirs(seed))


def _apply_rings(
    nodes: list[RosterNode],
    r: int,
    deltas: dict[str, TensorDict],
    seeds: dict[str, int],
    shadow_norm: Callable[[RosterNode], float],
) -> None:
    """Ring-level attacks (ADR-022): transform each attacking ring's updates together, in place.
    A node without a ring id acts alone. Keys are node ids."""
    rings: dict[tuple[str, str], list[RosterNode]] = {}
    for n in nodes:
        if n.attacking(r) and make_attack(n.attack_settings()).ring_level:
            ring = n.profile.ring_id
            key = ("ring", ring) if ring is not None else ("node", n.node_id)
            rings.setdefault(key, []).append(n)
    for members in rings.values():
        attack = make_attack(members[0].attack_settings())
        ids = [n.node_id for n in members]
        out, _ = attack.ring_post(
            {i: deltas[i] for i in ids},
            seeds={i: seeds[i] for i in ids},
            shadow_norms=(
                {n.node_id: shadow_norm(n) for n in members} if attack.needs_shadow else None
            ),
        )
        deltas.update(out)


def _synthetic_rows(nodes: list[RosterNode], r: int, seed: int) -> dict[str, np.ndarray]:
    """node id -> row of every node, after any ring-level attack."""
    rows = {n.node_id: synthetic_row(n, r, seed) for n in nodes}
    adaptive = [n for n in nodes if n.attacking(r) and make_attack(n.attack_settings()).ring_level]
    if not adaptive:
        return rows

    def shadow(n: RosterNode) -> float:
        rng = np.random.default_rng([seed, r, _h(n.node_id), 1])
        return float(np.linalg.norm(_honest_synthetic(n, rng, seed)))

    deltas: dict[str, TensorDict] = {n.node_id: {"x": rows[n.node_id]} for n in adaptive}
    _apply_rings(adaptive, r, deltas, {n.node_id: _node_seed(n, r, seed) for n in adaptive}, shadow)
    return {**rows, **{i: d["x"] for i, d in deltas.items()}}


# ------------------------------------------------------------------ real


@dataclass
class RealRosterContext:
    """Model, tokenizer and training pool shared by every real-mode round (built once)."""

    cfg: Any  # ExperimentConfig
    spec: Any
    tokenizer: Any
    base_with_head: Any
    train: Any  # TextSplit
    pool: np.ndarray
    global0: TensorDict
    label_words: tuple[str, ...] = ()  # causal LMs only (ADR-018)

    @classmethod
    def create(cls, cfg: Any) -> RealRosterContext:
        from delora_client.setup import build_setup

        s = build_setup(cfg)
        return cls(
            cfg,
            s.spec,
            s.tokenizer,
            s.base_with_head,
            s.data.train,
            s.data.pool,
            s.global0,
            s.eval_data.label_words,
        )

    def local_indices(self, node: RosterNode, seed: int) -> np.ndarray:
        """``sample_count`` pool indices drawn with the node's class mix; fixed per node."""
        rng = np.random.default_rng([seed, 5, _h(node.node_id)])
        y = self.train.labels[self.pool]
        mix = _class_mix(node, seed)
        counts = rng.multinomial(node.profile.sample_count, mix)
        picked: list[np.ndarray] = []
        for k, c in enumerate(counts):
            avail = self.pool[y == k]
            if c and len(avail):
                picked.append(rng.choice(avail, size=min(int(c), len(avail)), replace=False))
        return np.sort(np.concatenate(picked)) if picked else np.zeros(0, dtype=np.int64)


def _node_seed(node: RosterNode, r: int, seed: int) -> int:
    return (seed * 1_000_003 + r * 1009 + _h(node.node_id)) % (2**31)


def _real_shadow_norm(
    ctx: RealRosterContext, node: RosterNode, r: int, seed: int, global_in: TensorDict
) -> float:
    """Norm of the update the node would have trained honestly on its own data (ADR-022)."""
    from delora_client.training.delta import adapter_delta
    from delora_client.training.lora_trainer import train_lora

    local = ctx.train.subset(ctx.local_indices(node, seed))
    res = train_lora(
        ctx.base_with_head,
        ctx.spec,
        ctx.tokenizer,
        local.texts,
        local.labels,
        global_adapter=global_in,
        lora=ctx.cfg.lora,
        train=ctx.cfg.train,
        seed=_node_seed(node, r, seed),
        label_words=ctx.label_words,
    )
    delta = adapter_delta(res.adapter, global_in)
    return float(np.sqrt(sum(float((v.astype(np.float64) ** 2).sum()) for v in delta.values())))


def _real_update(
    ctx: RealRosterContext,
    roster: Roster,
    node: RosterNode,
    r: int,
    seed: int,
    global_in: TensorDict,
) -> tuple[TensorDict, int]:
    from delora_client.training.delta import adapter_delta
    from delora_client.training.lora_trainer import train_lora
    from delora_common.config import attacker_train

    settings = node.attack_settings()
    attacking = node.attacking(r)
    src = node
    if attacking and settings.sybil_mode == "same_data" and node.profile.ring_id is not None:
        ring = sorted(
            (n for n in roster.nodes if n.profile.ring_id == node.profile.ring_id),
            key=lambda n: n.node_id,
        )
        src = ring[0]
    local = ctx.train.subset(ctx.local_indices(src, seed))
    node_seed = _node_seed(node, r, seed)
    rng = np.random.default_rng(node_seed)
    texts, ys = local.texts, local.labels
    attack = make_attack(settings)
    if attacking:
        texts, ys, _ = attack.poison_data(texts, ys, rng)
    res = train_lora(
        ctx.base_with_head,
        ctx.spec,
        ctx.tokenizer,
        texts,
        ys,
        global_adapter=global_in,
        lora=ctx.cfg.lora,
        train=attacker_train(ctx.cfg.train, settings) if attacking else ctx.cfg.train,
        seed=node_seed,
        label_words=ctx.label_words,
    )
    delta = adapter_delta(res.adapter, global_in)
    if attacking:
        delta = attack.post_process(delta, rng)
    return delta, int(res.n_samples)


# ------------------------------------------------------------------ entry point


#: Beside the updates of a round under way: {"nodes": {id: {"seconds": …}}, "expected": n}.
LIVE_PROGRESS = "live_progress.json"


def round_name(r: int) -> str:
    return f"round-{r:03d}"


def simulate_round_from_roster(
    roster: Roster,
    round_id: int,
    global_state: TensorDict | None,
    seed: int,
    *,
    out_dir: Path,
    real: RealRosterContext | None = None,
    extra_manifest: dict[str, Any] | None = None,
) -> RosterRound:
    """Write round ``round_id`` of ``roster`` under ``out_dir`` and return the submissions.

    The round folder holds updates named by submitted id, ``global_in`` and a manifest with the
    submitted ids, seeds and ``extra_manifest``; never a role, profile or ring (scope lock 6).
    Real mode needs ``real`` (built once with ``RealRosterContext.create``) and trains from
    ``global_state`` (default: the context's round-0 adapter).
    """
    t0 = time.perf_counter()
    rid = round_name(round_id)
    nodes = [n for n in roster.nodes if n.active(round_id)]
    if not nodes:
        raise ValueError(f"no node takes part in {rid}")
    subs = {n.node_id: submitted_id(n, round_id, seed) for n in nodes}
    if len(set(subs.values())) != len(subs):
        raise ValueError("two nodes would submit under the same id")
    if roster.mode == "synthetic":
        rows = {subs[i]: row for i, row in _synthetic_rows(nodes, round_id, seed).items()}
        n_samples = {subs[n.node_id]: n.profile.sample_count for n in nodes}
        rdir = write_named_round(
            out_dir, rows, round_id=rid, n_samples=n_samples, global_in=global_state
        )
        manifest_extra: dict[str, Any] = {
            "mode": "synthetic",
            "generator": "delora_client.simulation.roster (DR-002 testbed, ADR-014)",
            "model_spec": "distilbert-tiny",
        }
    else:
        if real is None:
            raise ValueError("real mode needs a RealRosterContext")
        rdir, n_samples, manifest_extra = _write_real_round(
            real, roster, nodes, subs, round_id, seed, out_dir, global_state
        )
    m = json.loads((rdir / "manifest.json").read_text())
    m.update(
        {
            "kind": "round",
            "round_id": rid,
            "client_ids": sorted(subs.values()),
            "seeds": {"roster": seed, "round": round_id},
            "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "simulated": True,
            **manifest_extra,
            **(extra_manifest or {}),
        }
    )
    (rdir / "manifest.json").write_text(json.dumps(m, indent=1, sort_keys=True))
    return RosterRound(rdir, rid, subs, n_samples, time.perf_counter() - t0)


def _note_progress(rdir: Path, nodes: dict[str, dict[str, float]], expected: int) -> None:
    """Which nodes of a round under way have trained, under their submitted ids; never a role. The
    console shows them one by one. The file is replaced in one step, so a reader sees a whole one."""
    tmp = rdir / "live_progress.tmp"
    tmp.write_text(json.dumps({"nodes": nodes, "expected": expected}), encoding="utf-8")
    tmp.replace(rdir / LIVE_PROGRESS)


def _write_real_round(
    ctx: RealRosterContext,
    roster: Roster,
    nodes: list[RosterNode],
    subs: dict[str, str],
    r: int,
    seed: int,
    out_dir: Path,
    global_state: TensorDict | None,
) -> tuple[Path, dict[str, int], dict[str, Any]]:
    from delora_common.artifacts import build_metadata, save_artifact
    from delora_common.hashing import sha256_file

    rid = round_name(r)
    g = global_state if global_state is not None else ctx.global0
    rdir = out_dir / rid
    upd = rdir / "updates"
    upd.mkdir(parents=True, exist_ok=True)
    common = {
        "model_spec": ctx.spec.name,
        "lora_r": ctx.cfg.lora.r,
        "lora_alpha": ctx.cfg.lora.alpha,
    }
    save_artifact(
        rdir / "global_in.safetensors",
        g,
        build_metadata(g, client_id="coordinator", round_id=rid, kind="global_adapter", **common),
    )
    n_samples: dict[str, int] = {}
    declared: dict[str, str] = {}
    trained: dict[str, tuple[TensorDict, int]] = {}
    seconds: dict[str, float] = {}
    for node in nodes:
        t0 = time.perf_counter()
        trained[node.node_id] = _real_update(ctx, roster, node, r, seed, g)
        seconds[subs[node.node_id]] = time.perf_counter() - t0
        _note_progress(rdir, {cid: {"seconds": s} for cid, s in seconds.items()}, len(nodes))
    deltas = {i: d for i, (d, _) in trained.items()}
    _apply_rings(
        nodes,
        r,
        deltas,
        {node.node_id: _node_seed(node, r, seed) for node in nodes},
        lambda node: _real_shadow_norm(ctx, node, r, seed, g),
    )
    for node in nodes:
        cid = subs[node.node_id]
        delta, n = deltas[node.node_id], trained[node.node_id][1]
        path = upd / f"{cid}.safetensors"
        save_artifact(
            path, delta, build_metadata(delta, client_id=cid, round_id=rid, n_samples=n, **common)
        )
        n_samples[cid] = n
        declared[cid] = sha256_file(path)
    (rdir / "manifest.json").write_text(json.dumps({"declared_sha256": declared}))
    # attack settings reveal who attacks: they are excluded, as in simulate_round (ADR-006)
    config = ctx.cfg.model_dump(mode="json", exclude={"attack", "sweep", "name", "data"})
    timing = {f"client:{cid}": s for cid, s in seconds.items()}
    extra = {"mode": "real", "model_spec": ctx.spec.name, "config": config, "timing_s": timing}
    return rdir, n_samples, extra


__all__ = [
    "DIM",
    "SHAPES",
    "DataProfile",
    "NodeProfile",
    "RealRosterContext",
    "Roster",
    "RosterNode",
    "RosterRound",
    "simulate_round_from_roster",
    "submitted_id",
    "synthetic_row",
]
