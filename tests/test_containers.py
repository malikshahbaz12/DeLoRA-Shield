"""The container file: no program can take the memory of the whole computer, and every setting is explained."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

REPO = Path(__file__).resolve().parents[1]
COMPOSE = REPO / "deploy" / "compose.yml"
SERVICES: dict[str, dict[str, Any]] = yaml.safe_load(COMPOSE.read_text("utf-8"))["services"]


def gigabytes(limit: str) -> float:
    """Of "512m", "3g" or "${NAME:-3g}"."""
    m = re.fullmatch(r"(?:\$\{\w+:-)?(\d+)([mg])\}?", limit)
    assert m, f"not a size with a unit: {limit!r}"
    return int(m[1]) / (1024 if m[2] == "m" else 1)


@pytest.mark.parametrize("name", SERVICES)
def test_every_container_has_a_limit_and_does_not_escape_into_swap(name: str) -> None:
    service = SERVICES[name]
    assert "mem_limit" in service, "it could take the memory of the whole computer"
    # Without this, Docker allows as much swap again, and the computer crawls instead.
    assert service["memswap_limit"] == service["mem_limit"]


def test_the_limits_leave_room_over_what_was_measured() -> None:
    """docs/ops/PERFORMANCE.md, "Memory over time": the most that each needed."""
    for api in ("api", "local-api"):
        assert gigabytes(SERVICES[api]["mem_limit"]) >= 2 * 0.9
    for worker in ("worker", "local-worker"):
        assert gigabytes(SERVICES[worker]["mem_limit"]) >= 2 * 1.7


def test_the_two_set_ups_have_the_same_limits() -> None:
    for name in ("api", "worker", "web", "bridge"):
        assert SERVICES[name]["mem_limit"] == SERVICES[f"local-{name}"]["mem_limit"]


def test_every_setting_of_the_container_file_is_explained() -> None:
    explained = (REPO / "docs" / "ops" / "CONFIGURATION.md").read_text("utf-8")
    named = set(re.findall(r"\$\{(\w+)", COMPOSE.read_text("utf-8")))
    assert named, "the file has settings"
    assert sorted(n for n in named if f"`{n}`" not in explained) == []
