"""The evaluation matrix in one command (P7-01, FR-13).

    python -m delora_lab.matrix --profile reduced --dry-run    # what is there, what is missing, how long
    python -m delora_lab.matrix --profile reduced              # run what is missing, then collect
    python -m delora_lab.matrix --profile reduced --part 1/2   # every second cell, for two terminals
    python -m delora_lab.matrix --profile full --only backdoor-r0.4-a0.5-s3    # one cell

A cell is one simulated round: an attack, a share of attackers, a Dirichlet alpha and a seed. Every
aggregation method of the profile gets the same updates of that round (``runner.run_comparison``),
and the attribution policy says what each flagged client did. A cell has a folder
``runs/_matrix/<profile>/<cell>/`` with its rows and a manifest. The manifest holds a hash of
everything that decides the numbers, so a cell runs again only when some of that has changed.

Nothing is made twice. A round that an earlier experiment trained with the same settings is used, and
so are rows that an earlier comparison measured on that round with the same policy; the manifest
names both. A round that is missing is trained into ``runs/matrix_rounds/``. Ground truth is read
here only to score (ADR-006).
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from dataclasses import dataclass
from itertools import product
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field

from delora_common.config import ExperimentConfig
from delora_common.hashing import sha256_file, sha256_json
from delora_common.logging_utils import get_logger
from delora_common.manifest import build_manifest, write_manifest
from delora_common.policy import load_policy, policy_hash
from delora_lab.prereg import require_frozen
from delora_lab.runner import run_comparison, variant_config, variant_id

log = get_logger("lab.matrix")
PROFILES = Path("experiments/configs/matrix")
ROUNDS = "matrix_rounds"
OUT = "_matrix"
#: part of a cell's hash; a new number runs every cell again
FORMAT = 1


class MatrixError(ValueError):
    """Something on disk is not what its name says."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Grid(_Strict):
    """Every combination of these is a cell. ``none`` has no attackers, whatever ``ratios`` says."""

    attacks: list[str] = Field(min_length=1)
    ratios: list[float] = Field(default_factory=lambda: [0.0])
    alphas: list[float] = Field(min_length=1)
    seeds: list[int] = Field(min_length=1)


class Profile(_Strict):
    profile: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    prereg: str | None = None  #: None: the numbers are never a result
    arms: list[str] = Field(min_length=1)
    attribution_policy: str
    base: dict[str, Any]
    attacks: dict[str, dict[str, Any]]
    grid: list[Grid] = Field(min_length=1)
    rounds_from: list[str] = Field(default_factory=list)
    rows_from: list[str] = Field(default_factory=list)

    @property
    def config(self) -> ExperimentConfig:
        return ExperimentConfig.model_validate({"name": "matrix", **self.base})

    @property
    def runs(self) -> Path:
        return Path(self.config.runs_dir)

    @property
    def out(self) -> Path:
        return self.runs / OUT / self.profile


@dataclass(frozen=True, order=True)
class Cell:
    attack: str
    ratio: float
    alpha: float
    seed: int

    @property
    def id(self) -> str:
        return variant_id(self.attack, self.ratio, self.alpha, self.seed)


def load_profile(name: str) -> Profile:
    path = Path(name) if name.endswith(".yaml") else PROFILES / f"{name}.yaml"
    return Profile.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def cells(p: Profile) -> list[Cell]:
    found: dict[str, Cell] = {}
    for g in p.grid:
        for attack, ratio, alpha, seed in product(g.attacks, g.ratios, g.alphas, g.seeds):
            if attack not in p.attacks:
                raise ValueError(f"the grid names {attack!r}, but `attacks` has no settings for it")
            cell = Cell(attack, 0.0 if attack == "none" else ratio, alpha, seed)
            found[cell.id] = cell
    return list(found.values())


def share(todo: list[Cell], part: tuple[int, int]) -> list[Cell]:
    """Part i of n: every n-th cell, so that each part gets some of the slow ones."""
    i, n = part
    if not 1 <= i <= n:
        raise ValueError(f"part {i}/{n} does not exist")
    return todo[i - 1 :: n]


def cell_config(p: Profile, cell: Cell) -> ExperimentConfig:
    """The round of one cell, with the same seeds as every sweep (``runner.variant_config``)."""
    base = p.config.with_overrides(attack={**p.attacks[cell.attack], "name": cell.attack})
    v = {"attack": cell.attack, "ratio": cell.ratio, "alpha": cell.alpha, "seed": cell.seed}
    return variant_config(base, v, ROUNDS)


# ----------------------------------------------------------------------------- what is there


def _makes_the_round(cfg: ExperimentConfig) -> dict[str, Any]:
    """The settings that decide the updates of the round."""
    raw = cfg.model_dump(mode="json")
    train = {k: v for k, v in raw["train"].items() if k not in ("device", "num_threads")}
    attack = raw["attack"] if cfg.attack.name != "none" else {"name": "none"}
    same = {k: raw[k] for k in ("model", "lora", "global_model", "data")}
    return {**same, "train": train, "attack": attack}


def _measures_it(cfg: ExperimentConfig) -> dict[str, Any]:
    """The settings that decide the figures of an aggregation method on a given round."""
    keep = ("trimmed_beta", "eval_trigger_samples")
    sim = {k: v for k, v in cfg.simulation.model_dump(mode="json").items() if k in keep}
    return {"simulation": sim, "reference": cfg.reference.model_dump(mode="json")}


def cell_hash(p: Profile, cell: Cell) -> str:
    cfg = cell_config(p, cell)
    return sha256_json(
        {
            "format": FORMAT,
            "round": _makes_the_round(cfg),
            "measured": _measures_it(cfg),
            "arms": sorted(p.arms),
            "policy": policy_hash(load_policy(cfg.policy)),
            "attribution_policy": policy_hash(load_policy(p.attribution_policy)),
        }
    )


def _differences(want: dict[str, Any], have: dict[str, Any], at: str = "") -> list[str]:
    out = []
    for key in sorted(set(want) | set(have)):
        a, b, name = want.get(key), have.get(key), f"{at}{key}"
        if isinstance(a, dict) and isinstance(b, dict):
            out += _differences(a, b, f"{name}.")
        elif a != b:
            out.append(f"{name} is {b!r}, not {a!r}")
    return out


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def find_round(p: Profile, cell: Cell) -> str | None:
    """The experiment whose folder holds this cell's round, or None when it has to be trained.
    A round under the right name that was made with other settings stops everything."""
    want = _makes_the_round(cell_config(p, cell))
    for experiment in [*p.rounds_from, ROUNDS]:
        folder = p.runs / experiment / cell.id
        made = folder / "round-000" / "manifest.json"
        if not made.is_file():
            continue
        raw = {**_json(made)["config"], "name": experiment}
        raw["attack"] = _json(folder / "_labels" / "round-000.json")["attack"]
        wrong = _differences(want, _makes_the_round(ExperimentConfig.model_validate(raw)))
        if wrong:
            raise MatrixError(f"{folder} was made with other settings: {'; '.join(wrong)}")
        return experiment
    return None


def measured_before(
    p: Profile, cell: Cell, experiment: str
) -> dict[str, tuple[dict[str, Any], str]]:
    """arm -> (row, comparison) for the arms that an earlier comparison measured on this round, with
    the same policy, the same evaluation samples and the same references."""
    cfg = cell_config(p, cell)
    policy = policy_hash(load_policy(cfg.policy))
    found: dict[str, tuple[dict[str, Any], str]] = {}
    for source in p.rows_from:
        results = p.runs / source / "results.json"
        if not results.is_file():
            continue
        manifest = _json(results.parent / "manifest.json")
        raw = {k: v for k, v in manifest["config"].items() if k != "config_file"}
        theirs = ExperimentConfig.model_validate(raw)
        if theirs.sweep.rounds_from != experiment or _measures_it(theirs) != _measures_it(cfg):
            continue
        if sha256_file(results) != manifest["artifacts"]["results"]:
            raise MatrixError(f"{results} is not the file its manifest describes")
        for row in _json(results):
            if (
                row["variant"] == cell.id
                and row["arm"] in p.arms
                and row["policy_hash"] in (None, policy)
            ):
                found.setdefault(row["arm"], (row, source))
    return found


def finished(p: Profile, cell: Cell) -> bool:
    manifest = p.out / cell.id / "manifest.json"
    if not manifest.is_file():
        return False
    return bool(_json(manifest)["results"]["cell_hash"] == cell_hash(p, cell))


# ----------------------------------------------------------------------------- how long


@dataclass(frozen=True)
class Plan:
    """What ``--dry-run`` prints. ``seconds`` is None until something was measured here."""

    cells: int
    done: int
    rounds_there: int
    rounds_to_train: int
    arms_there: int
    arms_to_measure: int
    arm_seconds: float | None
    train_seconds: float | None

    @property
    def seconds(self) -> float | None:
        if self.arms_to_measure and self.arm_seconds is None:
            return None
        if self.rounds_to_train and self.train_seconds is None:
            return None
        return self.arms_to_measure * (self.arm_seconds or 0) + self.rounds_to_train * (
            self.train_seconds or 0
        )


def _arm_seconds(p: Profile) -> float | None:
    """Seconds for one method on one round: from the cells of this matrix, else from the earlier
    comparisons (both include the preparation of the round, spread over its methods)."""
    own = [
        t["arms"] / t["arms_measured"]
        for m in p.out.glob("*/manifest.json")
        if (t := _json(m)["timing_s"]).get("arms_measured")
    ]
    if own:
        return float(statistics.median(own))
    earlier = []
    for source in p.rows_from:
        m = p.runs / source / "manifest.json"
        if m.is_file():
            made = _json(m)
            earlier.append(made["timing_s"]["wall"] / made["results"]["rows"])
    return statistics.median(earlier) if earlier else None


def _train_seconds(p: Profile) -> float | None:
    """Seconds to train the clients of one round, from the rounds that are there."""
    found = [
        _json(m)["timing_s"]["clients_total"]
        for experiment in [*p.rounds_from, ROUNDS]
        for m in (p.runs / experiment).glob("*/round-000/manifest.json")
    ]
    return statistics.median(found) if found else None


def plan(p: Profile) -> Plan:
    done = there = train = arms_there = arms_todo = 0
    for cell in cells(p):
        if finished(p, cell):
            done += 1
            continue
        experiment = find_round(p, cell)
        there, train = there + (experiment is not None), train + (experiment is None)
        have = len(measured_before(p, cell, experiment)) if experiment else 0
        arms_there, arms_todo = arms_there + have, arms_todo + len(p.arms) - have
    total = done + there + train
    return Plan(
        total, done, there, train, arms_there, arms_todo, _arm_seconds(p), _train_seconds(p)
    )


def _time(seconds: float) -> str:
    minutes = max(1, round(seconds / 60))
    return f"{minutes} min" if minutes < 90 else f"{minutes // 60} h {minutes % 60:02d} min"


def describe(p: Profile, made: Plan) -> str:
    lines = [
        f"profile {p.profile}: {made.cells} cells of {len(p.arms)} methods, {p.config.model}",
        f"  finished                    {made.done}",
        f"  round there, not finished   {made.rounds_there}",
        f"  round to train              {made.rounds_to_train}",
        f"  methods measured earlier    {made.arms_there}",
        f"  methods to measure          {made.arms_to_measure}",
    ]
    if made.seconds is None:
        lines.append(
            "  time                        not known: nothing was measured on this computer yet. Run one "
            f"cell first: --only {cells(p)[0].id}"
        )
    else:
        parts = []
        if made.rounds_to_train:
            parts.append(f"{_time(made.train_seconds or 0)} to train a round")
        if made.arms_to_measure:
            parts.append(f"{made.arm_seconds:.0f} s for a method")
        lines.append(
            f"  time                        about {_time(made.seconds)}"
            + (f" (measured here: {', '.join(parts)})" if parts else "")
        )
    return "\n".join(lines)


# ----------------------------------------------------------------------------- one cell


def attribute(p: Profile, cell: Cell, experiment: str) -> dict[str, Any]:
    """What the attribution policy says about every client of the round, against the labels."""
    from delora_client.setup import build_setup
    from delora_client.training.reference import ensure_class_references
    from delora_common.artifacts import load_artifact
    from delora_engine.evaluation.attribution import (
        confusion,
        coordination,
        outcomes_of_round,
        true_groups,
    )
    from delora_engine.evaluation.detection import latest_records, load_labels
    from delora_engine.firewall.pipeline import run as run_firewall

    policy = load_policy(p.attribution_policy)
    if policy.attribution is None:
        raise ValueError(f"{p.attribution_policy} has no rules that name an attack")
    cfg = cell_config(p, cell)
    folder = p.runs / experiment / cell.id
    rdir = folder / "round-000"
    g_in, _ = load_artifact(rdir / "global_in.safetensors")
    refs = ensure_class_references(cfg, g_in, setup_factory=lambda: build_setup(cfg))
    audit = p.out / cell.id / "attribution.jsonl"
    audit.unlink(missing_ok=True)
    tag = f"{cell.id}|matrix-attribution"
    run_firewall(rdir, policy, audit_log=audit, run_tag=tag, reference_dir=refs, primary=False)
    labels = load_labels(folder)["round-000"]["labels"]
    records = latest_records(audit, run_tag=tag)["round-000"]
    seen = outcomes_of_round(cell.id, "round-000", labels, records)
    groups = {(cell.id, "round-000"): true_groups(labels)}
    return {
        "policy_version": policy.version,
        "policy_hash": policy_hash(policy),
        "confusion": confusion(seen),
        "coordination": {
            k: {"right": round(iv.estimate * iv.n) if iv.n else 0, "of": iv.n}
            for k, iv in coordination(seen, groups).items()
        },
    }


def run_cell(p: Profile, cell: Cell) -> None:
    out = p.out / cell.id
    experiment = find_round(p, cell)
    to_train = experiment is None
    experiment = experiment or ROUNDS
    earlier = {} if to_train else measured_before(p, cell, experiment)
    missing = [a for a in p.arms if a not in earlier]
    cfg = cell_config(p, cell)
    t0 = time.perf_counter()
    rows = {arm: row for arm, (row, _) in earlier.items()}
    if missing or to_train:
        sweep = {
            "mode": "comparison",
            "rounds_from": experiment,
            "attacks": [cell.attack],
            "attacker_ratios": [cell.ratio],
            "dirichlet_alphas": [cell.alpha],
            "seeds": [cell.seed],
            "aggregators": missing,
        }
        measured = run_comparison(
            cfg.with_overrides(name="matrix", sweep=sweep), load_policy(cfg.policy), out_dir=out
        )
        rows |= {r["arm"]: r for r in measured}
    wall = time.perf_counter() - t0
    made = p.runs / experiment / cell.id / "round-000" / "manifest.json"
    trained = float(_json(made)["timing_s"]["clients_total"]) if to_train else 0.0
    t1 = time.perf_counter()
    attribution = attribute(p, cell, experiment)
    results = out / "results.json"
    out.mkdir(parents=True, exist_ok=True)
    body = {"arms": [rows[a] for a in p.arms], "attribution": attribution}
    results.write_text(json.dumps(body, indent=1, default=str) + "\n", encoding="utf-8")
    sources = sorted({source for _, source in earlier.values()})
    write_manifest(
        out / "manifest.json",
        build_manifest(
            kind="experiment:matrix_cell",
            config={
                **cfg.model_dump(mode="json", exclude={"sweep", "name"}),
                "profile": p.profile,
                "cell": cell.id,
                "arms": p.arms,
                "attribution_policy": p.attribution_policy,
            },
            seeds={"train": cell.seed, "data": cell.seed},
            artifacts={
                "results": results,
                "round": made,
                "policy": cfg.policy,
                "attribution_policy": p.attribution_policy,
                **{f"rows:{s}": p.runs / s / "results.json" for s in sources},
            },
            timing={
                "arms": max(0.0, wall - trained),
                "arms_measured": float(len(missing)),
                "train": trained,
                "attribution": time.perf_counter() - t1,
            },
            results={
                "cell_hash": cell_hash(p, cell),
                "round_from": experiment,
                "rows_from": {arm: source for arm, (_, source) in earlier.items()},
            },
        ),
    )
    log.info("cell finished", extra={"cell": cell.id, "measured": missing, "trained": to_train})


# ----------------------------------------------------------------------------- the whole


def collect(p: Profile) -> Path | None:
    """One file with every cell, and its manifest. None while a cell is missing."""
    every = cells(p)
    if not all(finished(p, c) for c in every):
        return None
    whole = []
    for c in every:
        m, r = _json(p.out / c.id / "manifest.json"), _json(p.out / c.id / "results.json")
        whole.append(
            {
                "cell": c.id,
                "attack": c.attack,
                "ratio": c.ratio,
                "alpha": c.alpha,
                "seed": c.seed,
                **{k: m["results"][k] for k in ("round_from", "rows_from")},
                **r,
            }
        )
    path = p.out / "matrix.json"
    path.write_text(json.dumps({"profile": p.profile, "arms": p.arms, "cells": whole}, indent=1))
    write_manifest(
        p.out / "manifest.json",
        build_manifest(
            kind="analysis:matrix",
            config=p.model_dump(mode="json"),
            seeds={},
            artifacts={
                "results": path,
                **{f"cell:{c.id}": p.out / c.id / "manifest.json" for c in every},
            },
            results={
                "cells": len(whole),
                "arms": len(p.arms),
                "rows_measured_here": sum(len(p.arms) - len(c["rows_from"]) for c in whole),
                "rows_measured_earlier": sum(len(c["rows_from"]) for c in whole),
            },
        ),
    )
    return path


def run(p: Profile, *, part: tuple[int, int] = (1, 1), only: list[str] | None = None) -> None:
    if p.prereg:
        require_frozen(p.prereg)
    every = cells(p)
    if only:
        unknown = sorted(set(only) - {c.id for c in every})
        if unknown:
            raise ValueError(f"not a cell of {p.profile}: {', '.join(unknown)}")
        every = [c for c in every if c.id in only]
    todo = [c for c in share(every, part) if not finished(p, c)]
    for i, cell in enumerate(todo, 1):
        print(f"[{i}/{len(todo)}] {cell.id}", file=sys.stderr, flush=True)
        run_cell(p, cell)
    whole = collect(p)
    print(f"wrote {whole}" if whole else "some cells are still missing", file=sys.stderr)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--profile", default="reduced", help="tiny, reduced, full, or a YAML file")
    ap.add_argument("--dry-run", action="store_true", help="only say what would be done")
    ap.add_argument("--part", default="1/1", help="i/n: every n-th cell, starting with the i-th")
    ap.add_argument("--only", nargs="+", help="names of cells")
    args = ap.parse_args(argv)
    p = load_profile(args.profile)
    if args.dry_run:
        print(describe(p, plan(p)))
        return
    i, _, n = args.part.partition("/")
    run(p, part=(int(i), int(n or 1)), only=args.only)


if __name__ == "__main__":
    main()
