"""P7-07: every figure and table of the results is tied to the manifest it came from."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from delora_common.config import load_config
from delora_common.manifest import sha256_file
from delora_lab import thesis

REPO = Path(__file__).resolve().parents[2]

TEXT = """---
title: Results (generated)
version: 0.5.0
---

# Results

## M2: Dirichlet Non-IID partitions (I-06)

20 clients. [manifest](manifests/first.json)

| alpha | mean |
|---|---|
| 0.1 | 0.585 |

![one.png](figures/one.png)

## P2-08: aggregator baselines on identical rounds (held-out)

Pre-registered in [prereg](prereg/p2-08-baselines.md); [manifest](manifests/first.json) and [manifest](manifests/second.json).

| arm | ASR |
|---|---|
| krum | 2.8% |

**Expectations written down before the runs**

| Expectation | Outcome |
|---|---|
| 1 | held |

## P3-05: Stage 2 (held-out)

_Not run yet._

## Changelog

- 0.5.0: regenerated.
"""


@pytest.fixture
def results(tmp_path: Path) -> Path:
    """docs/results with one figure, two manifests and the generated files."""
    d = tmp_path / "results"
    (d / "figures").mkdir(parents=True)
    (d / "manifests").mkdir()
    (d / "figures" / "one.png").write_bytes(b"a picture")
    made = {
        "kind": "experiment:detection",
        "created_utc": "2026-12-11T09:06:43Z",
        "git": {"commit": "fe19d89d454818c0ffd023c8f63fd654a6d58046", "dirty": True},
        "artifacts": {"figure:one.png": sha256_file(d / "figures" / "one.png")},
        "results": {"policy_version": "0.3.0"},
    }
    (d / "manifests" / "first.json").write_text(json.dumps(made))
    (d / "manifests" / "second.json").write_text(json.dumps({**made, "artifacts": {}}))
    (d / "RESULTS.md").write_text(TEXT)
    thesis.write(d)
    return d


def test_every_table_and_figure_has_an_id_that_stays(results: Path) -> None:
    items = {i.id: i for i in thesis.read(TEXT)}
    assert list(items) == ["I-06-T1", "I-06-F1", "P2-08-T1", "P2-08-T2"]
    assert items["I-06-F1"].file == "one.png"
    assert items["P2-08-T1"].manifests == ("first", "second")
    assert items["P2-08-T1"].prereg == "p2-08-baselines"
    assert items["P2-08-T1"].lines[-1] == "| krum | 2.8% |"
    assert items["P2-08-T1"].caption == "Aggregator baselines on identical rounds (held-out)"
    assert items["P2-08-T2"].caption.endswith("Expectations written down before the runs")
    # a section in front of it does not change an id
    moved = TEXT.replace("## P2-08", "## E-9: new (x)\n\n| a |\n|---|\n| 1 |\n\n## P2-08")
    assert "P2-08-T2" in {i.id for i in thesis.read(moved)}


def test_the_files_for_the_report(results: Path) -> None:
    assert thesis.problems(results) == []
    tables = (results / "THESIS_TABLES.md").read_text()
    assert "## P2-08-T1" in tables and "| krum | 2.8% |" in tables
    index = (results / "MANIFEST_INDEX.md").read_text()
    assert "one.png" in index and "fe19d89d45" in index and "p2-08-baselines" in index


def _broken(results: Path, what: str) -> None:
    figures, manifests = results / "figures", results / "manifests"
    if what == "a figure that no manifest names":
        (figures / "two.png").write_bytes(b"another")
    elif what == "a figure that was changed":
        (figures / "one.png").write_bytes(b"retouched")
    elif what == "a figure that is shown and not there":
        (figures / "one.png").unlink()
    elif what == "a manifest that is not there":
        (manifests / "second.json").unlink()
    elif what == "a table without a manifest":
        text = TEXT.replace(" [manifest](manifests/first.json)\n\n| alpha", "\n\n| alpha")
        (results / "RESULTS.md").write_text(text)
    else:
        (results / "RESULTS.md").write_text(TEXT.replace("2.8%", "1.8%"))


@pytest.mark.parametrize(
    ("what", "said"),
    [
        ("a figure that no manifest names", "two.png: no manifest names it"),
        ("a figure that was changed", "one.png: not the file that"),
        ("a figure that is shown and not there", "one.png: shown in RESULTS.md and not there"),
        ("a manifest that is not there", "second.json: named by P2-08-T1 and not there"),
        ("a table without a manifest", "I-06-T1: no manifest"),
        ("a number that changed", "THESIS_TABLES.md is not up to date"),
    ],
)
def test_the_check_finds(results: Path, what: str, said: str) -> None:
    _broken(results, what)
    found = thesis.problems(results)
    assert any(said in p for p in found), found


@pytest.fixture
def drawn(tmp_path: Path) -> tuple[Path, Path]:
    """An experiment with rows and its figures, as the runner leaves them: (runs, results)."""
    from delora_lab.figures import experiment_figures

    cfg = load_config(REPO / "experiments" / "configs" / "m2_vulnerability.yaml")
    rows: list[dict[str, Any]] = [
        {"aggregator": "fedavg", "ratio": x, "round": r, "asr": x * r / 3, "cta": 0.9}
        for x in (0.0, 0.4)
        for r in (0, 1, 2)
    ]
    runs, results = tmp_path / "runs", tmp_path / "results"
    (runs / cfg.name).mkdir(parents=True)
    (results / "manifests").mkdir(parents=True)
    (runs / cfg.name / "results.json").write_text(json.dumps(rows))
    figures = experiment_figures(cfg, rows, results / "figures")
    made = {
        "kind": "experiment:vulnerability",
        "config": {**cfg.model_dump(mode="json"), "config_file": "x.yaml"},
        "artifacts": {
            "results": sha256_file(runs / cfg.name / "results.json"),
            **{f"figure:{f.name}": sha256_file(f) for f in figures},
        },
    }
    (results / "manifests" / f"{cfg.name}.json").write_text(json.dumps(made))
    return runs, results


def test_a_lost_figure_is_drawn_again_from_the_rows(drawn: tuple[Path, Path]) -> None:
    runs, results = drawn
    lost = results / "figures" / "m2_vulnerability_fedavg_asr.png"
    before = lost.read_bytes()
    lost.unlink()
    assert thesis.redraw(runs, results) == (2, [])
    assert lost.read_bytes() == before


def test_rows_or_figures_that_do_not_fit_are_said_and_nothing_is_replaced(
    drawn: tuple[Path, Path],
) -> None:
    runs, results = drawn
    figure = results / "figures" / "m2_vulnerability_fedavg_asr.png"
    figure.write_bytes(b"retouched")
    _, found = thesis.redraw(runs, results)
    assert found == [
        "m2_vulnerability_fedavg_asr.png: drawn again from the rows it is another picture"
    ]
    assert figure.read_bytes() == b"retouched"
    rows = runs / "m2_vulnerability" / "results.json"
    rows.write_text(rows.read_text().replace("0.9", "0.8"))
    _, found = thesis.redraw(runs, results)
    assert found == ["m2_vulnerability: the rows in runs/ are not those of the manifest"]


def test_the_published_results_pass() -> None:
    assert thesis.problems(REPO / "docs" / "results") == []
