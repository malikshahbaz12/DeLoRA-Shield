"""The firewall for a training loop that is not ours (P7-03): one call per round.

    from delora_client.screen import screen

    records, allowed = screen(updates, "policies/default.yaml", references, history="runs/mine")
    merged = your_own_merge(allowed)

``screen`` writes the round folder that the engine's pipeline reads (IF-ENGINE-1), runs the pipeline
and gives back its records. It decides nothing itself. The engine is loaded by the first call and not
by the import, so the program of a node goes on without it (ADR-011).

The data contract is IF-CLIENT-5 in docs/architecture/INTERFACES.md.
"""

from __future__ import annotations

import json
import re
import shutil
import tempfile
import time
from collections.abc import Mapping
from pathlib import Path
from typing import NamedTuple

import numpy as np

from delora_common.artifacts import TensorDict, build_metadata, save_artifact
from delora_common.config import LoraSettings
from delora_common.hashing import sha256_file
from delora_common.manifest import environment
from delora_common.policy import FirewallPolicy, load_policy
from delora_common.schemas import ArtifactKind, VerdictRecord

#: a client's id becomes a file name
_CLIENT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
#: the names that the console lists
_ROUND = re.compile(r"^round-(\d{3,6})$")
#: the engine writes this file last
_JUDGED = "round_result.json"
_MADE_BY = "delora_client.screen"


class Screened(NamedTuple):
    """One judged round."""

    #: one record for every client, sorted by its id: verdict, stage, scores, reasons, evidence hash
    records: list[VerdictRecord]
    #: the updates that may be merged, as they were handed in
    allowed: dict[str, TensorDict]


def screen(
    updates: Mapping[str, TensorDict],
    policy: FirewallPolicy | str | Path,
    references: str | Path | None = None,
    history: str | Path | None = None,
    *,
    round_id: str | None = None,
    global_adapter: TensorDict | None = None,
    n_samples: Mapping[str, int] | None = None,
    lora_alpha: float | None = None,
    simulated: bool = False,
) -> Screened:
    """Judge the updates of one round.

    Args:
        updates: client id -> what its training changed in the adapter (new minus global), with the
            names and shapes of IF-COMMON-1, as float32.
        policy: a policy or its file. Its thresholds hold for the model it names, and only there.
        references: the folder of the coordinator's class references (IF-CLIENT-3). Needed by
            decision rule v2, by the alignment check and by attribution.
        history: the folder of the run. Each call adds a round to it and goes on from the ones
            before, which Stage 2 and "first flagged" need. The console opens it when it lies in
            RUNS_DIR. Without one the round stands alone and leaves no file.
        round_id: ``round-NNN``; by default the next number.
        global_adapter: the adapter that the round started from. Needed by the product
            representation and by attribution.
        n_samples: what each client says about the size of its data; written down, never trusted.
        lora_alpha: the scale of the adapters (alpha / r); the default is that of the experiments.
        simulated: say True when the clients are not real; the console then labels the run.
    """
    pol = policy if isinstance(policy, FirewallPolicy) else load_policy(policy)
    _check(updates, pol, references, history, global_adapter)
    try:
        from delora_engine.firewall import pipeline
    except ImportError as exc:
        raise ImportError(
            "screen() needs the firewall: install delora-engine beside delora-client"
        ) from exc
    with tempfile.TemporaryDirectory(prefix="delora-screen-") as alone:
        run = Path(alone) / "run" if history is None else Path(history)
        folder = _write_round(
            run / _free_round(run, round_id),
            updates,
            pol,
            global_adapter=global_adapter,
            n_samples=n_samples or {},
            lora_alpha=LoraSettings.model_validate({}).alpha if lora_alpha is None else lora_alpha,
            simulated=simulated,
        )
        result = pipeline.run(
            folder,
            pol,
            reference_dir=references,
            stage2_root=None if pol.stage2 is None else run / "_stage2",
        )
    return Screened(result.records, {c: updates[c] for c in result.allowed()})


def _check(
    updates: Mapping[str, TensorDict],
    policy: FirewallPolicy,
    references: str | Path | None,
    history: str | Path | None,
    global_adapter: TensorDict | None,
) -> None:
    """Say what is missing before anything is written."""
    if not updates:
        raise ValueError("a round needs at least one update")
    for name in updates:
        if not _CLIENT.fullmatch(name):
            raise ValueError(
                f"client id {name[:80]!r}: use up to 64 letters, digits, '.', '_', '-'"
            )
    if policy.stage2 is not None and history is None:
        raise ValueError(
            f"policy {policy.version} has a Stage 2, which compares rounds: pass history, the folder"
            " of the run"
        )
    attribution = policy.attribution is not None
    if policy.stage1.enabled and (policy.stage1.needs_references or attribution):
        if references is None:
            raise ValueError(
                f"policy {policy.version} needs the coordinator's class references (IF-CLIENT-3);"
                " make them with delora_client.training.reference"
            )
        if not Path(references).is_dir():
            raise FileNotFoundError(f"no folder of class references at {references}")
    if (policy.stage1.representation == "product" or attribution) and global_adapter is None:
        raise ValueError(
            f"policy {policy.version} compares the updates with the adapter that the round started"
            " from: pass global_adapter"
        )


def _free_round(run: Path, wanted: str | None) -> str:
    """The round to write. One that was cut off before its verdicts is written again."""
    if wanted is not None:
        if not _ROUND.fullmatch(wanted):
            raise ValueError(f"round id {wanted!r}: use round-NNN")
        if (run / wanted / _JUDGED).exists():
            raise FileExistsError(f"{wanted} in {run} was judged already")
        return wanted
    judged = [
        int(m.group(1))
        for p in run.glob(f"round-*/{_JUDGED}")
        if (m := _ROUND.fullmatch(p.parent.name))
    ]
    return f"round-{max(judged, default=-1) + 1:03d}"


def _write_round(
    folder: Path,
    updates: Mapping[str, TensorDict],
    policy: FirewallPolicy,
    *,
    global_adapter: TensorDict | None,
    n_samples: Mapping[str, int],
    lora_alpha: float,
    simulated: bool,
) -> Path:
    """Write the round beside its place and move it there when it is whole."""
    _refuse_a_strangers(folder)
    folder.parent.mkdir(parents=True, exist_ok=True)
    draft = Path(tempfile.mkdtemp(prefix=".screen-", dir=folder.parent)) / folder.name

    def save(name: str, tensors: TensorDict, client: str, kind: ArtifactKind, n: int) -> Path:
        arrays = {k: np.asarray(v) for k, v in tensors.items()}
        meta = build_metadata(
            arrays,
            client_id=client,
            round_id=folder.name,
            model_spec=policy.model,
            lora_r=policy.lora_r,
            lora_alpha=lora_alpha,
            n_samples=n,
            kind=kind,
        )
        return save_artifact(draft / f"{name}.safetensors", arrays, meta)

    try:
        declared = {
            c: sha256_file(save(f"updates/{c}", updates[c], c, "update_delta", n_samples.get(c, 0)))
            for c in sorted(updates)
        }
        if global_adapter is not None:
            save("global_in", global_adapter, "coordinator", "global_adapter", 0)
        manifest = {
            "kind": "round",
            "experiment": folder.parent.name,
            "round_id": folder.name,
            "client_ids": sorted(updates),
            "declared_sha256": declared,
            "model_spec": policy.model,
            "simulated": simulated,
            "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "environment": environment(),
            "made_by": _MADE_BY,
        }
        (draft / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
        shutil.rmtree(folder, ignore_errors=True)  # our own, cut off before its verdicts
        draft.rename(folder)
    finally:
        shutil.rmtree(draft.parent, ignore_errors=True)
    return folder


def _refuse_a_strangers(folder: Path) -> None:
    """A folder without verdicts can be a training of somebody else that is under way."""
    if not folder.exists():
        return
    try:
        made_by = json.loads((folder / "manifest.json").read_text(encoding="utf-8")).get("made_by")
    except (OSError, ValueError):
        made_by = None
    if made_by != _MADE_BY:
        raise FileExistsError(f"{folder} was not made by screen(): choose another history")
