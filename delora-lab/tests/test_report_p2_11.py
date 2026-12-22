"""P2-11 generated sections (fabricated test data): guards, placeholders and tables."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from delora_lab import report_p2
from delora_lab.ablation import ablate
from delora_lab.prereg import render_guarded

MANIFEST = {"created_utc": "2026-12-19T00:00:00Z", "git": {"commit": "abc", "dirty": False}}


def _exp(runs: Path, name: str, rows: object | None = None) -> None:
    (runs / name).mkdir(parents=True, exist_ok=True)
    (runs / name / "manifest.json").write_text(json.dumps(MANIFEST))
    if rows is not None:
        (runs / name / "results.json").write_text(json.dumps(rows))


def _row(arm: str, seed: int, excluded: tuple[int, int] | None) -> dict[str, object]:
    return {
        "attack": "backdoor",
        "ratio": 0.4,
        "seed": seed,
        "arm": arm,
        "n_clients": 20,
        "n_attackers": 8,
        "cta": 0.8 + 0.01 * seed,
        "asr": 0.1,
        "excluded_attackers": None if excluded is None else excluded[0],
        "excluded_honest": None if excluded is None else excluded[1],
        "recall": None if excluded is None else excluded[0] / 8,
        "aggregate_seconds": 0.5,
        "dropped_energy": 0.2 if "product" in arm else None,
    }


def test_nothing_run_gives_four_placeholders(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    assert report_p2.guarded(tmp_path / "runs") == []
    text = "\n".join(report_p2.pending(set()))
    for p in report_p2.PLANNED:
        assert p.title in text and p.make in text


def test_baselines_and_product_sections(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = Path(__file__).resolve().parents[2]
    monkeypatch.chdir(tmp_path)
    (tmp_path / "docs/results/prereg").mkdir(parents=True)
    for pid in ("p2-08-baselines", "p2-09-product-arm"):
        src = repo / "docs/results/prereg" / f"{pid}.md"
        (tmp_path / "docs/results/prereg" / f"{pid}.md").write_text(src.read_text())
    runs = tmp_path / "runs"
    base = [_row(a, s, x) for s in (3, 4, 5) for a, x in (("fedavg", None), ("krum", (2, 6)))]
    base += [_row("firewall_trimmed_mean", s, (8, 0)) for s in (3, 4, 5)]
    _exp(runs, "p2_08_compare_backdoor", base)
    _exp(runs, "p2_08_compare_untargeted", [])
    prod = [_row(a, s, None) for s in (3, 4, 5) for a in ("product_mean_svd",)]
    prod += [_row("firewall_product_mean_svd", s, (8, 0)) for s in (3, 4, 5)]
    _exp(runs, "p2_09_product_backdoor", prod)
    _exp(runs, "p2_09_product_untargeted", [])
    sections = report_p2.guarded(runs)
    ids = {s.section_id for s in sections}
    assert {"p2_08_baselines", "p2_09_product"} <= ids
    text = "\n".join(render_guarded(tuple(sections), prereg_dir=Path("docs/results/prereg")))
    assert "| backdoor | 0.4 | krum | 3 |" in text and "not applicable" in text
    krum = next(ln for ln in text.splitlines() if "| krum |" in ln)
    # Multi-Krum dropped 2 of 8 attackers and 6 of 12 honest clients in each of 3 rounds
    assert "25.0% [" in krum and "n=24" in krum and "50.0% [" in krum and "n=36" in krum
    assert "20.0% to 20.0%" in text  # dropped energy quoted from the rows
    assert "| backdoor | 0.4 | fedavg | 3 |" in text  # P2-08 reference rows in the P2-09 table
    assert (Path("docs/results/manifests") / "p2_08_compare_backdoor.json").is_file()
    pend = "\n".join(report_p2.pending(ids))
    assert "P2-05" in pend and "P2-10" in pend and "P2-08" not in pend


def test_ablation_section_renders_honest_only_cells_as_fpr(tmp_path: Path) -> None:
    from test_ablation_p2_10 import LABELS, REPORT, ROW

    runs = tmp_path / "runs"
    null_labels = {c: "honest" for c in LABELS}
    res = {
        "p2_10_ablation_e2h": ablate([(ROW, REPORT, LABELS)]),
        "p2_03_null_e1": ablate([({**ROW, "attack": "none", "ratio": 0.0}, REPORT, null_labels)]),
    }
    _exp(runs, "_ablation")
    (runs / "_ablation" / "ablation.json").write_text(json.dumps(res))
    _exp(runs, "p2_10_ablation_e2h")
    _exp(runs, "p2_03_null_e1")
    text = "\n".join(report_p2.section_ablation(runs))
    assert "**p2_10_ablation_e2h**" in text and "| `all_scores` | recall" in text
    null_part = text.split("**p2_03_null_e1**")[1].split("**Hypothesis")[0]
    assert "| `all_scores` | FPR" in null_part and "recall" not in null_part
    assert "**Hypothesis, part by part**" in text and "not judged" in text
