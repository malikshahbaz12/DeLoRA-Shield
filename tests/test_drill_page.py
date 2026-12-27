"""docs/ops/PERFORMANCE.md is written from the drill's record, so no figure can be made up."""

from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

REPO = Path(__file__).resolve().parent.parent


@pytest.fixture
def drill_page() -> ModuleType:
    spec = importlib.util.spec_from_file_location("drill_page", REPO / "scripts" / "drill_page.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def record(drill_page: ModuleType) -> dict[str, Any]:
    found: dict[str, Any] = json.loads(drill_page.RECORD.read_text(encoding="utf-8"))
    return found


def test_the_page_says_what_the_record_says(drill_page: ModuleType, record: dict[str, Any]) -> None:
    text = drill_page.PAGE.read_text(encoding="utf-8")
    version = text.split("version: ", 1)[1].split("\n", 1)[0]
    history = text.split("## Changelog\n\n", 1)[1]
    assert drill_page.page(record, version, history) == text, "run: python scripts/drill_page.py"


def test_a_missed_aim_and_a_failed_check_are_said(
    drill_page: ModuleType, record: dict[str, Any]
) -> None:
    worse = copy.deepcopy(record)
    fifty = next(x for x in worse["load"] if x["readers"] == 50)
    fifty["times_ms"]["read"]["p95"], fifty["aims"]["ms_read p(95)<300"] = 1234, False
    fifty["wrong_answers"] = {"share": 0.5, "of": 10}
    worse["checks"][0]["as_expected"] = False
    text = drill_page.page(worse, "1.0.0", "")
    assert "300 ms with 50 readers, is missed" in text and "**1,234 ms**, missed" in text
    assert "5 wrong answers in" in text and "**not as expected**" in text


def test_a_record_of_a_part_is_refused_and_a_new_one_gets_a_new_version(
    drill_page: ModuleType,
    record: dict[str, Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(drill_page, "REPO", tmp_path)
    monkeypatch.setattr(drill_page, "RECORD", tmp_path / "record.json")
    monkeypatch.setattr(drill_page, "PAGE", tmp_path / "page.md")
    drill_page.RECORD.write_text(json.dumps({**record, "load": []}))
    assert drill_page.main() == 1 and not drill_page.PAGE.exists()
    drill_page.RECORD.write_text(json.dumps(record))
    assert drill_page.main() == 0
    assert "version: 1.0.0\n" in drill_page.PAGE.read_text()
    assert drill_page.main() == 0
    second = drill_page.PAGE.read_text()
    assert "version: 1.1.0\n" in second and "- 1.1.0 (" in second and "- 1.0.0 (" in second
