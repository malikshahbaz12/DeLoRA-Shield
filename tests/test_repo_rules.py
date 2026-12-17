"""Repository-wide rules: stdlib shadowing (A1), import boundaries (ADR-006), smoke imports."""

from __future__ import annotations

import ast
import importlib
import math
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
ENGINE = REPO / "delora-engine" / "src" / "delora_engine"
FORBIDDEN_PACKAGE_NAMES = {
    "math",
    "datasets",
    "json",
    "random",
    "statistics",
    "logging",
    "typing",
    "test",
}


def test_import_math_is_stdlib() -> None:
    import importlib.util

    origin = importlib.util.find_spec("math").origin  # type: ignore[union-attr]
    assert origin == "built-in" or str(REPO) not in str(origin), origin
    assert not hasattr(math, "__path__"), "a package named 'math' shadows the standard library"
    assert math.sqrt(16) == 4


@pytest.mark.parametrize("pkg", ["delora_common", "delora_client", "delora_engine", "delora_lab"])
def test_packages_import(pkg: str) -> None:
    mod = importlib.import_module(pkg)
    assert mod.__version__


def test_no_package_shadows_stdlib_or_pypi() -> None:
    src_dirs = [d for d in REPO.glob("delora-*/src") if d.is_dir()]
    for src in src_dirs:
        for pkg in src.rglob("__init__.py"):
            assert pkg.parent.name not in FORBIDDEN_PACKAGE_NAMES, pkg


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


def _string_literals(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return [
        n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
    ]


def test_engine_never_imports_client() -> None:
    for f in ENGINE.rglob("*.py"):
        bad = {m for m in _imports(f) if m.split(".")[0] in {"delora_client", "delora_lab"}}
        assert not bad, f"{f.relative_to(REPO)} imports {bad} (ADR-001/ADR-006)"


def test_only_evaluation_reads_ground_truth() -> None:
    """ADR-006: no engine module outside evaluation/ may reference the _labels folder."""
    for f in ENGINE.rglob("*.py"):
        if "evaluation" in f.relative_to(ENGINE).parts:
            continue
        assert not any("_labels" in s for s in _string_literals(f)), (
            f"{f.relative_to(REPO)} references _labels"
        )


def test_firewall_stages_do_not_import_torch() -> None:
    for name in (
        "stage0_validate.py",
        "stage1_spectral.py",
        "stage2_temporal.py",
        "pipeline.py",
        "verdicts.py",
        "attribution.py",
    ):
        mods = _imports(ENGINE / "firewall" / name)
        assert not {m for m in mods if m.split(".")[0] in {"torch", "transformers", "peft"}}, name


def test_firewall_never_imports_the_evaluation_layer() -> None:
    """ADR-006, ADR-017: delora_engine.evaluation may read ground truth; the firewall (including
    attribution) must not import it, directly or by a relative import."""
    for f in (ENGINE / "firewall").rglob("*.py"):
        mods = _imports(f)
        bad = {m for m in mods if m.startswith("delora_engine.evaluation")}
        tree = ast.parse(f.read_text(encoding="utf-8"))
        rel = [
            n.module
            for n in ast.walk(tree)
            if isinstance(n, ast.ImportFrom)
            and n.level > 0
            and (n.module or "").startswith("evaluation")
        ]
        assert not bad and not rel, f"{f.relative_to(REPO)} imports {bad or rel} (ADR-006)"
