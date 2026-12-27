"""P7-01: the evaluation matrix. What is there already is used, never trained or measured again, and
never when it was made with other settings."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from test_federated import VOCAB, _setup

from delora_client.simulation.round import ClientData
from delora_common.hashing import sha256_file
from delora_common.policy import load_policy, policy_hash
from delora_common.textdata import TextSplit
from delora_lab import matrix
from delora_lab.expectations import judge_matrix
from delora_lab.report_p7 import section_matrix

PROFILES = Path("experiments/configs/matrix")
ARMS = ["fedavg", "krum", "firewall_trimmed_mean"]


def _profile(tmp_path: Path, **changes: Any) -> matrix.Profile:
    raw = {
        "profile": "test",
        "arms": ARMS,
        "attribution_policy": "experiments/lab/llama_tiny_attribution.yaml",
        "base": {
            "model": "llama-tiny",
            "policy": "experiments/lab/llama_tiny_policy.yaml",
            "runs_dir": str(tmp_path),
            "train": {"epochs": 1, "batch_size": 4, "lr": 1e-3, "max_length": 48, "device": "cpu"},
            "data": {"n_clients": 5, "pool_size": 100},
            "simulation": {"trimmed_beta": 0.2},
            "reference": {"samples_per_class": 8, "seeds": 1, "reserved_data_seeds": 2},
        },
        "attacks": {"none": {}, "backdoor": {"target_label": 2}},
        "grid": [
            {"attacks": ["backdoor"], "ratios": [0.4], "alphas": [0.5], "seeds": [3]},
            {"attacks": ["none"], "alphas": [0.5], "seeds": [3]},
        ],
        "rounds_from": ["earlier"],
        "rows_from": ["earlier_rows"],
    }
    return matrix.Profile.model_validate({**raw, **changes})


@pytest.fixture
def tiny(monkeypatch: pytest.MonkeyPatch) -> None:
    def setup(cfg: Any) -> Any:
        s = _setup(cfg)
        rng = np.random.default_rng(5)
        texts = [" ".join(rng.choice(VOCAB, size=8)) for _ in range(400)]
        s.data = ClientData(
            TextSplit(texts, rng.integers(0, 4, size=400)),
            np.arange(100),
            [np.arange(i * 20, (i + 1) * 20) for i in range(5)],
        )
        return s

    monkeypatch.setattr("delora_client.setup.build_setup", setup)


def _round(p: matrix.Profile, cell: matrix.Cell, experiment: str = "earlier", **other: Any) -> Path:
    """The two files of an earlier round that say how it was made."""
    cfg = matrix.cell_config(p, cell).with_overrides(**other).model_dump(mode="json")
    folder = p.runs / experiment / cell.id
    (folder / "round-000").mkdir(parents=True)
    (folder / "_labels").mkdir()
    made = {k: v for k, v in cfg.items() if k not in ("attack", "sweep", "name", "reference")}
    (folder / "round-000" / "manifest.json").write_text(
        json.dumps({"config": made, "timing_s": {"clients_total": 60.0}})
    )
    (folder / "_labels" / "round-000.json").write_text(json.dumps({"attack": cfg["attack"]}))
    return folder / "round-000"


def _rows(p: matrix.Profile, cell: matrix.Cell, arms: list[str], **config: Any) -> None:
    """An earlier comparison on the rounds of ``earlier``."""
    folder = p.runs / "earlier_rows"
    folder.mkdir(parents=True)
    pol = policy_hash(load_policy(p.config.policy))
    rows = [
        {"variant": cell.id, "arm": a, "cta": 0.5, "policy_hash": pol if "firewall" in a else None}
        for a in arms
    ]
    (folder / "results.json").write_text(json.dumps(rows))
    cfg = matrix.cell_config(p, cell).model_dump(mode="json")
    cfg["sweep"] = {**cfg["sweep"], "rounds_from": "earlier"}
    for k, v in config.items():
        cfg[k] = {**cfg[k], **v} if isinstance(v, dict) else v
    (folder / "manifest.json").write_text(
        json.dumps(
            {
                "config": {**cfg, "config_file": "x.yaml"},
                "artifacts": {"results": sha256_file(folder / "results.json")},
            }
        )
    )


def test_the_profiles_in_the_repository() -> None:
    tiny, reduced, full = (matrix.load_profile(n) for n in ("tiny", "reduced", "full"))
    assert {f.stem for f in PROFILES.glob("*.yaml")} == {"tiny", "reduced", "full"}
    cells = {p.profile: matrix.cells(p) for p in (tiny, reduced, full)}
    assert len(cells["reduced"]) == 39 and len(cells["full"]) == 117
    for p in (reduced, full):  # the whole question of FR-13, on one model, with the same methods
        assert p.config.model == "distilbert" and p.prereg == "p7-01-matrix"
        assert len(p.arms) == len(set(p.arms)) == 9
        assert {c.seed for c in cells[p.profile]} == {3, 4, 5}, "held-out seeds only"
    assert {c.attack for c in cells["full"]} == {
        "none", "backdoor", "noise", "sign_flip", "adaptive_sybil",
    }  # fmt: skip
    assert set(cells["reduced"]) < set(cells["full"])
    assert tiny.prereg is None and "tiny" in tiny.config.model
    for cell in set(cells["reduced"]):  # the same cell is the same experiment in both
        assert matrix.cell_hash(reduced, cell) == matrix.cell_hash(full, cell)


def test_an_earlier_round_is_used_only_with_the_same_settings(tmp_path: Path) -> None:
    p = _profile(tmp_path)
    cell = matrix.cells(p)[0]
    assert cell.id == "backdoor-r0.4-a0.5-s3" and matrix.find_round(p, cell) is None
    _round(p, cell)
    assert matrix.find_round(p, cell) == "earlier"
    q = _profile(tmp_path / "b")
    _round(q, cell, train={"lr": 0.01})
    with pytest.raises(matrix.MatrixError, match=r"train\.lr"):
        matrix.find_round(q, cell)
    r = _profile(tmp_path / "c")
    _round(r, cell, attack={"poison_fraction": 0.9})
    with pytest.raises(matrix.MatrixError, match=r"attack\.poison_fraction"):
        matrix.find_round(r, cell)


def test_earlier_rows_are_used_only_for_the_same_question(tmp_path: Path) -> None:
    p = _profile(tmp_path)
    cell = matrix.cells(p)[0]
    _round(p, cell)
    _rows(p, cell, ["fedavg", "median", "firewall_trimmed_mean"])
    found = matrix.measured_before(p, cell, "earlier")
    assert set(found) == {"fedavg", "firewall_trimmed_mean"}  # median was not asked for
    assert all(source == "earlier_rows" for _, source in found.values())
    assert matrix.measured_before(p, cell, "matrix_rounds") == {}, "rows of another round"

    q = _profile(tmp_path / "b")
    _rows(q, cell, ["fedavg"], simulation={"trimmed_beta": 0.1})
    assert matrix.measured_before(q, cell, "earlier") == {}
    r = _profile(tmp_path / "c")
    _rows(r, cell, ["fedavg"])
    rows = r.runs / "earlier_rows" / "results.json"
    rows.write_text(rows.read_text().replace("0.5", "0.9"))
    with pytest.raises(matrix.MatrixError, match=r"results\.json"):
        matrix.measured_before(r, cell, "earlier")


def test_rows_of_another_policy_are_measured_again(tmp_path: Path) -> None:
    p = _profile(tmp_path)
    cell = matrix.cells(p)[0]
    _rows(p, cell, ["fedavg", "firewall_trimmed_mean"])
    path = p.runs / "earlier_rows" / "results.json"
    rows = json.loads(path.read_text())
    rows[1]["policy_hash"] = "0" * 64
    path.write_text(json.dumps(rows))
    manifest = p.runs / "earlier_rows" / "manifest.json"
    m = json.loads(manifest.read_text())
    m["artifacts"]["results"] = sha256_file(path)
    manifest.write_text(json.dumps(m))
    assert set(matrix.measured_before(p, cell, "earlier")) == {"fedavg"}


def test_the_whole_matrix_on_the_tiny_model(
    tmp_path: Path, tiny: None, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    p = _profile(tmp_path)
    plan = matrix.plan(p)
    assert (plan.cells, plan.done, plan.rounds_there, plan.arms_to_measure) == (2, 0, 0, 6)
    assert plan.seconds is None, "nothing was measured on this computer yet"

    matrix.run(p, only=["backdoor-r0.4-a0.5-s3"])
    folder = tmp_path / "_matrix" / "test" / "backdoor-r0.4-a0.5-s3"
    m = json.loads((folder / "manifest.json").read_text())
    assert m["kind"] == "experiment:matrix_cell" and m["results"]["cell_hash"]
    assert (tmp_path / "matrix_rounds" / "backdoor-r0.4-a0.5-s3" / "round-000").is_dir()
    rows = json.loads((folder / "results.json").read_text())
    assert [r["arm"] for r in rows["arms"]] == ARMS
    assert sum(sum(r.values()) for r in rows["attribution"]["confusion"].values()) == 5
    seconds = matrix.plan(p).seconds
    assert seconds is not None and seconds > 0
    assert not (tmp_path / "_matrix" / "test" / "matrix.json").exists(), "a cell is missing"

    matrix.run(p, part=(1, 1))
    whole = json.loads((tmp_path / "_matrix" / "test" / "matrix.json").read_text())
    assert [c["cell"] for c in whole["cells"]] == ["backdoor-r0.4-a0.5-s3", "none-r0-a0.5-s3"]
    summary = json.loads((tmp_path / "_matrix" / "test" / "manifest.json").read_text())
    assert summary["artifacts"]["cell:none-r0-a0.5-s3"] == sha256_file(
        tmp_path / "_matrix" / "test" / "none-r0-a0.5-s3" / "manifest.json"
    )

    def never(*_: Any, **__: Any) -> Any:
        raise AssertionError("a finished cell was run again")

    monkeypatch.setattr(matrix, "run_comparison", never)
    matrix.run(p)
    assert matrix.plan(p).done == 2
    changed = _profile(tmp_path, arms=[*ARMS, "median"])
    assert matrix.plan(changed).done == 0, "another question is another cell"

    text = "\n".join(section_matrix(tmp_path, "test"))
    assert "| round | FedAvg | Multi-Krum | firewall, trimmed mean |" in text
    assert text.count("| backdoor 40%, alpha 0.5 |") == 5, "in each table"
    assert text.count("| no attack, alpha 0.5 |") == 2 and "nan" not in text


def test_every_part_together_is_the_whole(tmp_path: Path) -> None:
    p = matrix.load_profile("reduced")
    parts = [matrix.share(matrix.cells(p), (i, 4)) for i in (1, 2, 3, 4)]
    assert sorted(c.id for part in parts for c in part) == sorted(c.id for c in matrix.cells(p))
    with pytest.raises(ValueError, match="part"):
        matrix.share(matrix.cells(p), (5, 4))


def test_the_held_out_matrix_needs_its_frozen_plan(tmp_path: Path) -> None:
    p = _profile(tmp_path, prereg="no-such-plan")
    with pytest.raises(ValueError, match="no-such-plan"):
        matrix.run(p)


def _cells(attack: str, ratio: float, alpha: float, arms: dict[str, dict[str, Any]]) -> Any:
    n = round(20 * ratio)
    rows = [
        {"arm": a, "n_clients": 20, "n_attackers": n, "excluded_attackers": 0, **r}
        for a, r in arms.items()
    ]
    return {"attack": attack, "ratio": ratio, "alpha": alpha, "arms": rows}


def test_the_expectations_are_judged_by_their_words() -> None:
    honest = _cells(
        "none", 0.0, 0.5,
        {
            "trimmed_mean": {"cta": 0.9, "excluded_honest": None},
            "firewall_trimmed_mean": {"cta": 0.9, "excluded_honest": 0},
            "krum": {"cta": 0.9, "excluded_honest": 8},
            "fltrust": {"cta": 0.9, "excluded_honest": 5},
        },
    )  # fmt: skip
    skewed = _cells(
        "backdoor", 0.4, 0.1, {"trimmed_mean": {"asr": 0.3}, "firewall_trimmed_mean": {"asr": 0.2}}
    )
    usual = _cells(
        "backdoor", 0.4, 0.5, {"trimmed_mean": {"asr": 0.3}, "firewall_trimmed_mean": {"asr": 0.1}}
    )
    assert [m.held for m in judge_matrix([honest, skewed, usual])] == [True] * 5
    honest["arms"][1] |= {"cta": 0.8, "excluded_honest": 1}
    honest["arms"][2]["excluded_honest"] = 7
    honest["arms"][3]["excluded_honest"] = 4
    usual["arms"][1]["asr"] = 0.2
    skewed["arms"][0]["asr"] = 0.1
    assert [m.held for m in judge_matrix([honest, skewed, usual])] == [False] * 5
    assert [m.held for m in judge_matrix([])] == [None] * 5


def test_the_two_figures_of_the_report(tmp_path: Path) -> None:
    from delora_lab import report_p7

    arms = {
        "fedavg": {"asr": 0.2, "cta": 0.9, "excluded_honest": None, "excluded_attackers": None},
        "krum": {"asr": 0.1, "cta": 0.9, "excluded_honest": 5, "excluded_attackers": 4},
        "firewall_trimmed_mean": {
            "asr": 0.05,
            "cta": 0.9,
            "excluded_honest": 0,
            "excluded_attackers": 4,
        },
    }
    cells = [
        _cells("backdoor", 0.4, 0.5, arms),
        _cells("backdoor", 0.4, 0.1, arms),
        _cells("none", 0.0, 0.5, arms),
        _cells("noise", 0.4, 0.5, arms),
    ]
    seen: list[dict[str, Any]] = []

    def draw(panels: Any, path: Path, **how: Any) -> Path:
        seen.append({"panels": panels, "path": path, **how})
        return path

    made = report_p7.figures(cells, tmp_path, draw=draw)
    assert [p.name for p in made] == ["matrix_attack_success.png", "matrix_honest_left_out.png"]
    success, left_out = seen
    assert [name for name, _ in success["panels"]] == ["40% attackers", "40% attackers,\nalpha 0.1"]
    assert list(success["panels"][0][1]) == ["firewall, trimmed mean", "FedAvg", "Multi-Krum"]
    assert success["panels"][0][1]["FedAvg"][0] == pytest.approx(0.2)
    # a method that leaves nobody out has no dot in the second figure
    assert list(left_out["panels"][0][1]) == ["firewall, trimmed mean", "Multi-Krum"]
    assert left_out["panels"][0][0] == "no attack"
    # and the real drawing gives a file
    assert all(p.stat().st_size > 5000 for p in report_p7.figures(cells, tmp_path))


def test_every_word_of_a_figure_is_inside_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The title of the last panel once ran out of the picture."""
    from matplotlib.text import Text

    from delora_engine.evaluation import plots
    from delora_lab import report_p7

    save = plots._save

    def look(fig: Any, path: str | Path) -> Path:
        out = save(fig, path)
        for ax in fig.axes:
            for text in ax.findobj(Text):
                if text.get_text() in names:
                    assert text.get_window_extent().x1 <= fig.bbox.x1
                    seen.add(text.get_text())
        return out

    monkeypatch.setattr(plots, "_save", look)
    seen: set[str] = set()
    rows = dict.fromkeys(report_p7.METHODS.values(), (0.1, 0.0, 0.2))
    names = ["20% attackers", "40% attackers", "60% attackers", "40% attackers,\nalpha 0.1"]
    plots.dot_chart([(n, rows) for n in names], tmp_path / "a.png", title="t", xlabel="x")
    assert seen == set(names)
    seen.clear()
    names[-1] = "40% attackers, alpha 0.1 and more words"
    with pytest.raises(AssertionError):  # the check itself can see it
        plots.dot_chart([(n, rows) for n in names], tmp_path / "b.png", title="t", xlabel="x")
