"""Pre-registration guard (P0-04): headline sections need a frozen pre-registration."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from delora_lab.prereg import LEGACY_SECTIONS, GuardedSection, PreregError, check, render_guarded
from delora_lab.report import GUARDED_SECTIONS, build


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


def test_report_output_is_unchanged_by_the_guard(tmp_path: Path) -> None:
    assert GUARDED_SECTIONS == ()
    plain = build(tmp_path, "0.4.0", "2026-12-17", guarded=())
    default = build(tmp_path, "0.4.0", "2026-12-17")
    assert plain == default
