"""When does memory "level off", and what does docker mean by 1.2GiB (scripts/endurance.py)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


@pytest.fixture
def endurance(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    monkeypatch.syspath_prepend(str(SCRIPTS))
    spec = importlib.util.spec_from_file_location("endurance", SCRIPTS / "endurance.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "endurance", module)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    ("said", "mb"), [("512MiB / 3GiB", 512), ("1.5GiB / 3GiB", 1536), ("652KiB / 512MiB", 1)]
)
def test_sizes_of_docker_are_read(endurance: ModuleType, said: str, mb: int) -> None:
    assert endurance.megabytes(said) == mb


def test_what_starts_high_and_stays_level_levels_off(endurance: ModuleType) -> None:
    # A program is large while it loads its libraries: the first third does not count.
    assert endurance.levels_off([1500] * 5 + [700] * 10 + [700, 720] * 7 + [760] * 1)


def test_what_grows_all_the_time_does_not(endurance: ModuleType) -> None:
    assert not endurance.levels_off([400 + 10 * minute for minute in range(45)])


def test_a_single_high_point_at_the_end_counts(endurance: ModuleType) -> None:
    assert not endurance.levels_off([500] * 44 + [600])


def test_too_few_figures_prove_nothing(endurance: ModuleType) -> None:
    with pytest.raises(ValueError, match="three"):
        endurance.levels_off([500, 500])


def test_only_the_chain_may_grow_and_nothing_may_start_again(endurance: ModuleType) -> None:
    def found(**changes: dict[str, object]) -> dict[str, object]:
        good = {"levels_off": True, "started_again": 0}
        names = ("api", "worker", "chain")
        return {
            "wrong_answers": 0,
            "live_connections_lost": 0,
            "containers": {name: good | changes.get(name, {}) for name in names},
        }

    assert endurance.as_it_should(found())
    assert endurance.as_it_should(found(chain={"levels_off": False}))
    assert not endurance.as_it_should(found(worker={"levels_off": False}))
    assert not endurance.as_it_should(found(chain={"started_again": 1}))
    assert not endurance.as_it_should(found() | {"wrong_answers": 1})
