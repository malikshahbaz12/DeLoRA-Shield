"""CONFIG_REFERENCE.md must match the pydantic models (fails on drift)."""

from __future__ import annotations

from pathlib import Path

from delora_common.config_reference import render_reference

DOC = Path(__file__).resolve().parents[2] / "docs" / "config" / "CONFIG_REFERENCE.md"


def test_config_reference_in_sync() -> None:
    text = DOC.read_text(encoding="utf-8")
    generated = render_reference()
    assert generated in text, (
        "docs/config/CONFIG_REFERENCE.md is out of date. Regenerate the tables with "
        "`uv run python -m delora_common.config_reference --write` and bump the doc version."
    )
