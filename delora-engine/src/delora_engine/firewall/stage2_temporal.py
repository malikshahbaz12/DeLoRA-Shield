"""Firewall Stage 2: temporal direction memory and BLOCK (P3-01, P3-02, FR-7, ADR-019).

Pure NumPy; torch is never imported here.

For each client, keyed by stable ``client_id`` (ADR-005) and never by list position (A6):

* ``x_i(t)`` is the client's unit label-skew-projected residual, the row that Stage 1's decision
  rule v2 scores (ADR-012). Honest label skew lives in the projected-out class subspace, so it
  does not look persistent (ADR-019 decision 3).
* memory ``H_i(t) = beta H_i(t-1) + (1 - beta) x_i(t)``, ``H_i = 0`` before the first observed
  round;
* persistence ``p_i(t) = cos(H_i(t-1), x_i(t))`` (0 while ``H_i(t-1) = 0``) and the counter
  ``c_i(t) = c_i(t-1) + 1`` if ``p_i(t) > tau_persist`` else 0;
* BLOCK only when BOTH hold: Stage 1 QUARANTINEd the client this round AND ``c_i(t) >= k``.
  Otherwise Stage 1's decision stands; Stage 2 never clears a QUARANTINE.
* Probation (P3-02): the founding cohort (every identity that passed Stage 0 in the first round
  of the history) is exempt; an identity first seen later is QUARANTINEd for its first ``k``
  observed rounds, so a fresh ``client_id`` cannot shed a blocked history. BLOCK still applies to
  it.

A round in which a client is absent or REJECTed (no residual) leaves its memory and counter
unchanged. History is a per-run file set (:func:`load_before`, :func:`save`); a round always starts
from the state written after the previous round, so running a round again gives the same result.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt

from delora_common.hashing import sha256_file
from delora_common.policy import Stage2Policy

F64 = npt.NDArray[np.float64]

# Reported through delora_engine.capabilities() (I-27).
IMPLEMENTED = True

_EPS = 1e-12
STATE_PREFIX = "after-"
STATE_FORMAT = 1


@dataclass
class ClientMemory:
    """One client's Stage 2 state after a round."""

    h: F64
    count: int
    seen: int
    first_round: str
    last_round: str
    #: first round Stage 1 QUARANTINEd or Stage 2 BLOCKed it (probation alone does not count)
    first_flagged: str | None = None
    #: P3-06: rounds in which attribution placed it in a ring, and per partner how many of them
    ring_rounds: int = 0
    partners: dict[str, int] = field(default_factory=dict)


@dataclass
class History:
    """A run's Stage 2 state: the founding cohort and every client's memory."""

    founding: list[str] | None = None
    clients: dict[str, ClientMemory] = field(default_factory=dict)
    after_round: str | None = None


@dataclass(frozen=True)
class ClientStep:
    """What Stage 2 computed for one client in one round (verdict record fields)."""

    persistence: float | None
    count: int
    seen: int
    founding: bool
    probation: bool

    def extra(self) -> dict[str, Any]:
        return {
            "count": self.count,
            "rounds_seen": self.seen,
            "founding": self.founding,
            "probation": self.probation,
        }


def apply(
    stage1: Mapping[str, tuple[bool, list[str]]],
    history: Mapping[str, Sequence[Mapping[str, Any]]] | None = None,
) -> dict[str, tuple[bool, bool, list[str]]]:
    """Stage 2 off: client_id -> (quarantine, block, reasons) with Stage 1's decisions unchanged.

    Used by every policy without a ``stage2`` block, so their verdicts stay byte-identical.
    """
    del history
    return {cid: (q, False, list(reasons)) for cid, (q, reasons) in stage1.items()}


def _cos(a: F64, b: F64) -> float:
    na, nb = float(np.linalg.norm(a)), float(np.linalg.norm(b))
    if na <= _EPS or nb <= _EPS:
        return 0.0
    return float(np.dot(a, b) / (na * nb))


def step(
    stage1: Mapping[str, tuple[bool, list[str]]],
    residuals: Mapping[str, F64] | None,
    history: History,
    policy: Stage2Policy,
    round_id: str,
) -> tuple[dict[str, tuple[bool, bool, list[str]]], History, dict[str, ClientStep]]:
    """Run Stage 2 for one round.

    Args:
        stage1: Stage 1 decisions of every client that passed Stage 0.
        residuals: client -> unit residual row (None when Stage 1 did not run this round).
        history: the state after the previous round (not modified).

    Returns:
        (client -> (quarantine, block, reasons), the new history, client -> step details).
    """
    founding = history.founding
    if founding is None:
        founding = sorted(stage1)
    founders = set(founding)
    clients = dict(history.clients)
    out: dict[str, tuple[bool, bool, list[str]]] = {}
    steps: dict[str, ClientStep] = {}
    beta, k = policy.beta, policy.k
    for cid in sorted(stage1):
        q1, reasons = stage1[cid]
        mem = clients.get(cid)
        seen_before = mem.seen if mem is not None else 0
        x = None if residuals is None else residuals.get(cid)
        persistence: float | None = None
        count = mem.count if mem is not None else 0
        seen = seen_before
        if x is not None:
            x = np.asarray(x, dtype=np.float64)
            h_prev = mem.h if mem is not None else np.zeros_like(x)
            if h_prev.shape != x.shape:
                raise ValueError(
                    f"stage 2 memory of {cid} has dimension {h_prev.shape}, this round's residual "
                    f"{x.shape}: the run's representation changed"
                )
            persistence = _cos(h_prev, x)
            count = count + 1 if persistence > policy.tau_persist else 0
            seen = seen_before + 1
            clients[cid] = ClientMemory(
                h=beta * h_prev + (1.0 - beta) * x,
                count=count,
                seen=seen,
                first_round=mem.first_round if mem is not None else round_id,
                last_round=round_id,
                first_flagged=mem.first_flagged if mem is not None else None,
                ring_rounds=mem.ring_rounds if mem is not None else 0,
                partners=dict(mem.partners) if mem is not None else {},
            )
        founder = cid in founders
        probation = not founder and seen_before < k
        block = bool(q1 and x is not None and count >= k)
        if q1 and cid in clients and clients[cid].first_flagged is None:
            clients[cid] = replace(clients[cid], first_flagged=round_id)
        rs = list(reasons)
        if block:
            assert persistence is not None
            rs.append(
                f"S2:PERSISTENT cos={persistence:.4f}>{policy.tau_persist} count={count}>={k}"
            )
        if probation:
            rs.append(f"S2:PROBATION {seen_before + 1}/{k}")
        out[cid] = (bool(q1) or probation, block, rs)
        steps[cid] = ClientStep(persistence, count, seen, founder, probation)
    return out, History(founding=founding, clients=clients, after_round=round_id), steps


def first_flagged(history: History) -> dict[str, str]:
    """client -> first round it was flagged, from the history (P3-06)."""
    return {c: m.first_flagged for c, m in history.clients.items() if m.first_flagged is not None}


def record_rings(history: History, groups: Mapping[str, Sequence[str]]) -> History:
    """History with this round's attribution rings added (P3-06): for every client in a group of
    at least two, one more ring round and one more round with each partner."""
    clients = dict(history.clients)
    for cid, members in groups.items():
        if len(members) < 2 or cid not in clients:
            continue
        m = clients[cid]
        partners = dict(m.partners)
        for other in members:
            if other != cid:
                partners[other] = partners.get(other, 0) + 1
        clients[cid] = replace(m, ring_rounds=m.ring_rounds + 1, partners=partners)
    return replace(history, clients=clients)


# ----------------------------------------------------------------------------- state files


def _states(folder: Path) -> list[str]:
    """Round ids that have a complete state file, sorted."""
    if not folder.is_dir():
        return []
    return sorted(
        p.name[len(STATE_PREFIX) : -len(".json")] for p in folder.glob(f"{STATE_PREFIX}*.json")
    )


def _read(folder: Path, rid: str) -> History:
    index = json.loads((folder / f"{STATE_PREFIX}{rid}.json").read_text(encoding="utf-8"))
    if index.get("format") != STATE_FORMAT:
        raise ValueError(f"unknown stage 2 state format in {folder}")
    names: list[str] = [c["client_id"] for c in index["clients"]]
    clients: dict[str, ClientMemory] = {}
    if names:
        arr_path = folder / f"{STATE_PREFIX}{rid}.npy"
        if sha256_file(arr_path) != index["memory_sha256"]:
            raise ValueError(f"{arr_path} does not match its index (sha256)")
        mem = np.load(arr_path, allow_pickle=False)
        if mem.shape[0] != len(names):
            raise ValueError(f"{arr_path} has {mem.shape[0]} rows, the index {len(names)}")
        for i, c in enumerate(index["clients"]):
            clients[c["client_id"]] = ClientMemory(
                h=np.asarray(mem[i], dtype=np.float64),
                count=int(c["count"]),
                seen=int(c["seen"]),
                first_round=str(c["first_round"]),
                last_round=str(c["last_round"]),
                first_flagged=c["first_flagged"],
                ring_rounds=int(c["ring_rounds"]),
                partners={str(p): int(n) for p, n in c["partners"].items()},
            )
    return History(founding=list(index["founding"]), clients=clients, after_round=rid)


def load_before(folder: str | Path, round_id: str, *, earlier_rounds: Sequence[str]) -> History:
    """The state written after the newest round before ``round_id``.

    Args:
        earlier_rounds: ids of the run's rounds before ``round_id`` that carry updates. When none
            has a state the history may only be empty if this list is empty (the run's first
            round); otherwise the earlier state was pruned or never written, which is an error,
            never an empty history.
    """
    d = Path(folder)
    before = [r for r in _states(d) if r < round_id]
    if not before:
        if earlier_rounds:
            raise FileNotFoundError(
                f"stage 2 history before {round_id} is missing in {d}; run the run's rounds in "
                "order from its first round (ADR-019)"
            )
        return History()
    return _read(d, before[-1])


def save(folder: str | Path, history: History, *, prune_before: str | None = None) -> Path:
    """Write ``after-<round>.{npy,json}`` atomically (array first, index last) and delete states
    older than ``prune_before`` (the round whose state was loaded)."""
    if history.after_round is None:
        raise ValueError("history.after_round is not set")
    d = Path(folder)
    d.mkdir(parents=True, exist_ok=True)
    rid = history.after_round
    names = sorted(history.clients)
    arr = d / f"{STATE_PREFIX}{rid}.npy"
    entries: list[dict[str, Any]] = []
    sha = None
    if names:
        tmp = d / f".{STATE_PREFIX}{rid}.npy.tmp"
        with tmp.open("wb") as f:
            np.save(f, np.stack([history.clients[c].h for c in names]), allow_pickle=False)
        tmp.replace(arr)
        sha = sha256_file(arr)
        for c in names:
            m = history.clients[c]
            entries.append(
                {
                    "client_id": c,
                    "count": m.count,
                    "seen": m.seen,
                    "first_round": m.first_round,
                    "last_round": m.last_round,
                    "first_flagged": m.first_flagged,
                    "ring_rounds": m.ring_rounds,
                    "partners": dict(sorted(m.partners.items())),
                }
            )
    elif arr.exists():
        arr.unlink()
    index = {
        "format": STATE_FORMAT,
        "after_round": rid,
        "founding": list(history.founding or []),
        "clients": entries,
        "memory_sha256": sha,
    }
    out = d / f"{STATE_PREFIX}{rid}.json"
    tmp_json = d / f".{STATE_PREFIX}{rid}.json.tmp"
    tmp_json.write_text(json.dumps(index, indent=1) + "\n", encoding="utf-8")
    tmp_json.replace(out)
    if prune_before is not None:
        for old in _states(d):
            if old < prune_before:
                for ext in (".json", ".npy"):
                    (d / f"{STATE_PREFIX}{old}{ext}").unlink(missing_ok=True)
    return out
