"""FLTrust scores and FoolsGold weights of the P2-08 comparison, from the stored updates.

    python -m delora_lab.trust

``results.json`` of the comparison records which clients an arm dropped (weight 0), not the weights.
Expectations 2 and 3 of ``p2-08-baselines`` are about FoolsGold's weights and FLTrust's scores. This
module applies the same functions to the same stored updates and the same cached class references. It
trains and evaluates nothing, and it stops if a round's dropped clients differ from the recorded
counts. Writes
``runs/_p2_08_trust/trust.json`` and its manifest.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

from delora_common.config import ExperimentConfig, load_config
from delora_common.manifest import build_manifest, write_manifest

CONFIGS = (
    Path("experiments/configs/p2_08_compare_backdoor.yaml"),
    Path("experiments/configs/p2_08_compare_untargeted.yaml"),
)


def _no_training() -> Any:
    raise RuntimeError("class references are not cached; run `make p2-08-compare` first")


def round_weights(
    arm: str, updates: list[Any], ids: list[str], root: Any = None
) -> dict[str, float]:
    """client id -> weight of ``aggregate_round(arm, ...)``, with a fresh one-round history."""
    from delora_engine.aggregation import RoundContext, aggregate_round

    _, w = aggregate_round(arm, updates, RoundContext(ids, root_update=root))
    assert w is not None
    return {c: float(w[c]) for c in ids}


def experiment_trust(cfg: ExperimentConfig) -> list[dict[str, Any]]:
    from delora_client.training.reference import ensure_class_references
    from delora_common.artifacts import load_artifact
    from delora_common.registry import get_spec
    from delora_engine.aggregation import root_update_from_references
    from delora_engine.evaluation.detection import load_labels
    from delora_engine.firewall.pipeline import load_class_references
    from delora_lab.runner import _sim_dir, detection_variants, variant_config

    results = json.loads((Path(cfg.runs_dir) / cfg.name / "results.json").read_text("utf-8"))
    recorded = {
        (r["variant"], r["arm"]): (r["excluded_attackers"], r["excluded_honest"]) for r in results
    }
    out = []
    for v in detection_variants(cfg):
        vcfg = variant_config(cfg, v, cfg.sweep.rounds_from or cfg.name)
        sdir = _sim_dir(cfg, vcfg)
        rdir = sdir / "round-000"
        g_in, _ = load_artifact(rdir / "global_in.safetensors")
        loaded = [load_artifact(p) for p in sorted((rdir / "updates").glob("*.safetensors"))]
        ids = [meta.client_id for _, meta in loaded]
        refs = ensure_class_references(vcfg, g_in, setup_factory=_no_training)
        root = root_update_from_references(load_class_references(refs, get_spec(cfg.model).name))
        labels = load_labels(sdir)["round-000"]["labels"]
        bad = {c for c in ids if labels[c] != "honest"}
        weights = {
            arm: round_weights(arm, [t for t, _ in loaded], ids, root)
            for arm in ("fltrust", "foolsgold")
        }
        for arm, w in weights.items():
            zero = {c for c, x in w.items() if x == 0.0}
            if (len(zero & bad), len(zero - bad)) != recorded[sdir.name, arm]:
                raise ValueError(f"{sdir.name}: {arm} drops other clients than recorded")
        out.append(
            {
                "variant": sdir.name,
                "attack": v["attack"],
                "ratio": v["ratio"],
                "attackers": sorted(bad),
                "trust": weights["fltrust"],
                "foolsgold": weights["foolsgold"],
            }
        )
    return out


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--configs", type=Path, nargs="+", default=list(CONFIGS))
    ap.add_argument("--out", type=Path, default=Path("runs/_p2_08_trust/trust.json"))
    args = ap.parse_args(argv)
    t0 = time.perf_counter()
    rounds = [r for p in args.configs for r in experiment_trust(load_config(p))]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({"rounds": rounds}, indent=1) + "\n", "utf-8")
    write_manifest(
        args.out.parent / "manifest.json",
        build_manifest(
            kind="analysis:p2_08_weights",
            config={"configs": [str(p) for p in args.configs]},
            seeds={},
            artifacts={"trust": args.out},
            timing={"wall": time.perf_counter() - t0},
            results={"rounds": len(rounds)},
        ),
    )
    print(f"{len(rounds)} rounds -> {args.out}")


if __name__ == "__main__":
    main()
