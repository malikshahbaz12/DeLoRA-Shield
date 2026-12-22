"""The refinement only adds (rule R2): nothing listed in tests/baseline/surface.json is gone."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import ModuleType

REPO = Path(__file__).resolve().parents[1]


def _script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("surface", REPO / "scripts" / "surface.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_nothing_was_removed_or_renamed() -> None:
    s = _script()
    assert s.removed(json.loads(s.BASELINE.read_text()), s.surface()) == []


def test_every_kind_is_found() -> None:
    """A pattern that stops matching would hide a removal: every kind has items, and a few known
    ones are among them."""
    now = _script().surface()
    assert all(now.values()), {k: len(v) for k, v in now.items()}
    assert {"/", "/lab", "/studio/sessions/:sessionId"} <= set(now["console_routes"])
    assert {"Ctrl K", "[", "]", "g m"} <= set(now["keyboard_shortcuts"])
    assert {"test", "e2", "p2-08-compare"} <= set(now["make_targets"])
    assert "delora_api.admin_cli backup" in now["cli"]
    assert "policy.stage1: tau_projected_peer" in now["config_keys"]


def test_a_removed_item_is_reported() -> None:
    s = _script()
    assert s.removed({"cli": ["a", "b"]}, {"cli": ["b", "c"]}) == ["cli: a"]
