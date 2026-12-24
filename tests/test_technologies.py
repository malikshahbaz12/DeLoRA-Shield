"""The stack follows the proposal: every declared dependency is in the Technologies tables.

The tables are in docs/requirements/REQUIREMENTS.md. A new dependency needs a row there with the
requirement it serves; what the proposal names may not disappear from the project.
"""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
REQUIREMENTS = REPO / "docs" / "requirements" / "REQUIREMENTS.md"
DASHBOARD = REPO / "delora-dashboard" / "package.json"
CONTRACTS = REPO / "delora-contracts"

# Proposal, "Tools/Technology". Pinata IPFS is a service: the bridge talks to it with requests.
PROPOSAL_PYTHON = {
    "torch",
    "transformers",
    "peft",
    "bitsandbytes",
    "numpy",
    "scipy",
    "scikit-learn",
    "safetensors",
    "web3",
}
PROPOSAL_DASHBOARD = {
    "react": "18.",
    "typescript": "5.",
    "vite": "",
    "three": "",
    "@react-three/fiber": "",
    "tailwindcss": "",
}


def _name(requirement: str) -> str:
    """The distribution name of a requirement: 'psycopg[binary]>=3.2' -> 'psycopg'."""
    match = re.match(r"[A-Za-z0-9._-]+", requirement)
    assert match is not None, requirement
    return match.group(0).lower().replace("_", "-")


def _python_dependencies() -> set[str]:
    """Runtime dependencies, including the optional ones, without the workspace's own packages."""
    names: set[str] = set()
    for path in REPO.glob("delora-*/pyproject.toml"):
        project = tomllib.loads(path.read_text(encoding="utf-8"))["project"]
        declared = list(project.get("dependencies", []))
        for extra in project.get("optional-dependencies", {}).values():
            declared += extra
        names |= {_name(d) for d in declared}
    return {n for n in names if not n.startswith("delora-")}


def _technologies() -> set[str]:
    text = REQUIREMENTS.read_text(encoding="utf-8")
    section = text.split("## Technologies\n", 1)[1].split("\n## ", 1)[0]
    rows = [line for line in section.splitlines() if line.startswith("|")]
    return {name for row in rows for name in re.findall(r"`([^`]+)`", row)}


def test_every_dependency_is_in_the_technology_tables() -> None:
    dashboard = json.loads(DASHBOARD.read_text(encoding="utf-8"))["dependencies"]
    unlisted = (_python_dependencies() | set(dashboard)) - _technologies()
    assert not unlisted, (
        f"not in the Technologies tables of {REQUIREMENTS.relative_to(REPO)}: {sorted(unlisted)}. "
        "The proposal's stack is binding; add a row with the requirement that needs it."
    )


def test_what_the_proposal_names_is_used() -> None:
    assert _python_dependencies() >= PROPOSAL_PYTHON
    package = json.loads(DASHBOARD.read_text(encoding="utf-8"))
    declared = {**package["dependencies"], **package["devDependencies"]}
    for name, version in PROPOSAL_DASHBOARD.items():
        assert declared.get(name, "missing").startswith(version), (name, declared.get(name))
    root = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))
    assert root["project"]["requires-python"] == ">=3.11,<3.12"
    foundry = tomllib.loads((CONTRACTS / "foundry.toml").read_text(encoding="utf-8"))
    assert foundry["profile"]["default"]["solc_version"] == "0.8.24"
    assert (CONTRACTS / "lib" / "openzeppelin-contracts").is_dir()
