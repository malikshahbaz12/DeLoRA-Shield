"""Pre-registration guard (P0-04): headline sections need a frozen pre-registration."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from delora_lab.prereg import LEGACY_SECTIONS, GuardedSection, PreregError, check, render_guarded
from delora_lab.report import build, e4_differences, guarded_sections


def _prereg(
    d: Path, pid: str, *, status: str = "frozen", frozen: str = "2026-12-20T09:00:00Z"
) -> None:
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{pid}.md").write_text(
        f"---\nprereg_id: {pid}\nprereg_status: {status}\nfrozen_utc: {frozen}\n---\n\n# {pid}\n",
        encoding="utf-8",
    )


def _manifest(path: Path, created: str = "2026-12-21T10:00:00Z") -> Path:
    path.write_text(json.dumps({"created_utc": created}), encoding="utf-8")
    return path


def test_legacy_sections_need_no_id(tmp_path: Path) -> None:
    assert check("e2_detection", None, tmp_path / "missing.json", prereg_dir=tmp_path) == ""
    assert "holdout" in LEGACY_SECTIONS


def test_new_section_without_id_fails(tmp_path: Path) -> None:
    with pytest.raises(PreregError, match="no pre-registration id"):
        check("attribution", None, _manifest(tmp_path / "m.json"), prereg_dir=tmp_path)


def test_missing_file_unfrozen_and_bad_id_fail(tmp_path: Path) -> None:
    m = _manifest(tmp_path / "m.json")
    with pytest.raises(PreregError, match="does not exist"):
        check("attribution", "attr-1", m, prereg_dir=tmp_path)
    _prereg(tmp_path, "attr-1", status="draft")
    with pytest.raises(PreregError, match="must be 'frozen'"):
        check("attribution", "attr-1", m, prereg_dir=tmp_path)
    with pytest.raises(PreregError, match="invalid pre-registration id"):
        check("attribution", "Attr_1", m, prereg_dir=tmp_path)


def test_results_may_not_precede_the_prereg(tmp_path: Path) -> None:
    _prereg(tmp_path, "attr-1", frozen="2026-12-22T00:00:00Z")
    m = _manifest(tmp_path / "m.json", created="2026-12-21T10:00:00Z")
    with pytest.raises(PreregError, match="not before the manifest"):
        check("attribution", "attr-1", m, prereg_dir=tmp_path)


def test_valid_prereg_passes_and_links(tmp_path: Path) -> None:
    _prereg(tmp_path, "attr-1")
    m = _manifest(tmp_path / "m.json")
    assert check("attribution", "attr-1", m, prereg_dir=tmp_path) == "[prereg](prereg/attr-1.md)"


def test_render_guarded_aborts_before_rendering_anything(tmp_path: Path) -> None:
    called: list[str] = []
    bad = GuardedSection(
        "attribution", _manifest(tmp_path / "m.json"), None, lambda: called.append("x") or ["x"]
    )
    with pytest.raises(PreregError):
        render_guarded((bad,), prereg_dir=tmp_path)
    assert called == []


def test_every_guarded_section_names_a_frozen_prereg(tmp_path: Path) -> None:
    sections = guarded_sections(tmp_path)
    ids = [s.section_id for s in sections]
    # P2-01 is always guarded; the others appear once their manifests are committed.
    assert ids[0] == "p2_01_exact_spectrum"
    known = (
        "p2_01_exact_spectrum",
        "p2_03_norm_alignment",
        "p2_05_attribution",
        "p2_07_v3_protocol",
        "p2_08_baselines",
        "p2_09_product",
        "p2_10_ablation",
        "p1_11_tinyllama_backdoor",
        "p2_06_tinyllama_untargeted",
        "p3_05_stage2",
    )
    assert all(i.startswith(known) for i in ids), ids
    assert all(s.prereg_id for s in sections)
    # With no runs the guarded section is still checked, then says it has not run.
    assert "_Not run yet: `make e4`._" in build(tmp_path, "0.4.0", "2026-12-17")


def test_e4_differences_reports_every_changed_field() -> None:
    row = {
        "engine": "product/mean", "ratio": 0.2, "seed": 0, "triggered": False, "rejected": 0,
        "tp": 0, "fp": 0, "fn": 4, "tn": 16, "fp_skewed": 0, "auroc_combined": 0.5,
        "auroc_peer": 0.79, "auroc_projected_peer": None, "auroc_spectral": 0.52,
    }  # fmt: skip
    assert e4_differences([row], [dict(row, auroc_peer=0.79 + 1e-9)]) == []
    changed = dict(row, tp=1, auroc_spectral=0.6)
    assert e4_differences([changed], [row]) == [
        "('product/mean', 0.2, 0) tp: 0 -> 1",
        "('product/mean', 0.2, 0) auroc_spectral: 0.52 -> 0.6",
    ]
    assert e4_differences([], [row]) == ["('product/mean', 0.2, 0): missing from the re-run"]
