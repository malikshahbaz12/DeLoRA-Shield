"""A run folder keeps its own name; the id that requests use is made from it.

The training runs of P2-07 and P3-05 carry the attacker share in their name
(``p2_07_v3_fw_r0.2-s14``). They must be listed, opened and imported like every other run.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_import_run_p1_09 import _run, _settings

from delora_api.admin_cli import main as admin
from delora_api.app import create_app
from delora_api.index import ID_RE, run_id, scan
from delora_api.ops import import_run as ir
from delora_lab.bundle import pack

REPO = Path(__file__).parent.parent.parent
NAME = "p2_07_v3_fw_r0.2-s14"
RUN_ID = "p2_07_v3_fw_r0_2-s14"


def test_a_run_folder_with_a_dot_in_its_name_is_listed_and_opens(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    runs.mkdir()
    _run(tmp_path, NAME).rename(runs / NAME)
    with TestClient(create_app(_settings(runs))) as c:
        (item,) = c.get("/api/v1/experiments").json()["items"]
        rounds = c.get(f"/api/v1/experiments/{RUN_ID}/rounds")
    assert item["id"] == RUN_ID
    assert item["experiment"] == NAME and item["variant"] is None
    assert [r["round_id"] for r in rounds.json()["items"]] == ["round-000"]


def test_a_sweep_folder_with_a_dot_in_its_name_is_listed(tmp_path: Path) -> None:
    (tmp_path / "sweep_v1.2" / "backdoor-r0.4" / "round-000").mkdir(parents=True)
    (entry,) = scan(tmp_path.resolve()).values()
    assert entry.id == "sweep_v1_2--backdoor-r0_4"
    assert entry.experiment == "sweep_v1.2" and entry.variant == "backdoor-r0.4"


def test_a_bundle_of_such_a_run_is_imported_under_its_own_name(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    bundle, _ = pack(_run(tmp_path, NAME), tmp_path / "b.zip")
    res = ir.import_bundle(bundle, _settings(runs))
    assert res.path == runs / NAME  # the evaluation modules look for this folder name
    with TestClient(create_app(_settings(runs))) as c:
        (item,) = c.get("/api/v1/experiments").json()["items"]
    assert item["id"] == RUN_ID and item["source"] == "imported"


def test_a_bundle_whose_id_belongs_to_another_run_is_refused(tmp_path: Path) -> None:
    """Both names give the same id, so the console could show only one of the two runs."""
    runs = tmp_path / "runs"
    first, _ = pack(_run(tmp_path / "a", RUN_ID), tmp_path / "a.zip")
    second, _ = pack(_run(tmp_path / "b", NAME), tmp_path / "b.zip")
    ir.import_bundle(first, _settings(runs))
    with pytest.raises(ir.BundleError, match="same run id"):
        ir.import_bundle(second, _settings(runs))
    assert [p.name for p in runs.iterdir()] == [RUN_ID]


@pytest.mark.parametrize("name", [".hidden", "_shared", "a b", "a\nb", "r0..2", "x" * 65, "ü"])
def test_other_names_are_still_refused(tmp_path: Path, name: str) -> None:
    runs = tmp_path / "runs"
    bundle, _ = pack(_run(tmp_path, name), tmp_path / "b.zip")
    with pytest.raises(ir.BundleError, match=r"run folder name .* is not allowed"):
        ir.import_bundle(bundle, _settings(runs))
    assert not runs.exists() or list(runs.iterdir()) == []


def test_the_command_says_which_id_the_run_got(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("DELORA_API_RUNS_DIR", str(tmp_path / "runs"))
    bundle, _ = pack(_run(tmp_path, NAME), tmp_path / "b.zip")
    assert admin(["import-run", str(bundle)]) == 0
    assert f"imported {NAME} (run id {RUN_ID}): " in capsys.readouterr().out


def test_every_planned_training_run_has_an_id_of_its_own() -> None:
    configs = sorted((REPO / "experiments/configs").glob("p[123]/**/*.yaml"))
    names = [p.stem for p in configs]
    assert len(names) > 50, "the configurations of P2-07 and P3-05"
    ids = {run_id(n) for n in names}
    assert len(ids) == len(names)
    assert all(ID_RE.match(i) for i in ids)
