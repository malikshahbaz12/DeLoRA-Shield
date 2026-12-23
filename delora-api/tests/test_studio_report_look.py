"""The printed report looks like the console: the same mark, typeface and outcome marks (T4.1)."""

from __future__ import annotations

from pathlib import Path

from delora_api.counted import counted
from delora_api.studio import report

ROOT = Path(__file__).resolve().parents[2]


def test_the_mark_is_the_console_s() -> None:
    drawn = (ROOT / "delora-dashboard/src/design/brand/Mark.tsx").read_text(encoding="utf-8")
    for part in report.MARK_PATH.split(" M"):
        assert part.removeprefix("M") in drawn


def test_the_typeface_travels_with_the_page() -> None:
    assert report.CSS.count("@font-face") == len(report.FONTS)
    assert "url(data:font/woff2;base64," in report.CSS and "url(http" not in report.CSS
    assert "font-src data:" in report.REPORT_CSP
    assert (Path(report.__file__).parent / "fonts" / "LICENSE").is_file()


def test_a_long_table_repeats_its_header_on_every_page() -> None:
    assert "thead { display: table-header-group; }" in report.CSS
    assert "tr { break-inside: avoid; }" in report.CSS


def test_a_rate_is_printed_with_its_count_and_interval() -> None:
    name, value, count, interval = report._counted_rate("Recall", 8 / 12, counted(8, 12))
    assert (name, value, count) == ("Recall", "66.7%", "8 of 12")
    assert interval == "39.1% to 86.2%"
    assert report._counted_rate("Precision", None, None) == ["Precision", "n/a", "-", "-"]


def test_times_read_as_in_the_console() -> None:
    assert report._ms(None) == "n/a"
    assert report._ms(206.4) == "206.4 ms"
    assert report._ms(184_233.0) == "184.23 s"
