"""Every part carries the version that will be released, and one command writes it (Q-12)."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tomllib
from importlib import import_module
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "set_version.py"
PACKAGES = ["common", "engine", "client", "lab", "api", "worker", "bridge"]


def versions(root: Path) -> dict[str, str]:
    """Read without the script, so that it cannot forget a place and say that all is well."""
    out = {}
    for folder in [".", *(f"delora-{p}" for p in PACKAGES)]:
        project = tomllib.loads((root / folder / "pyproject.toml").read_text(encoding="utf-8"))
        out[f"{folder}/pyproject.toml"] = project["project"]["version"]
    lock = tomllib.loads((root / "uv.lock").read_text(encoding="utf-8"))
    for p in lock["package"]:
        if p["name"].startswith("delora-"):
            out[f"uv.lock {p['name']}"] = p["version"]
    api = json.loads((root / "delora-api/openapi.json").read_text(encoding="utf-8"))
    out["openapi.json"] = api["info"]["version"]
    return out


def console_versions(root: Path) -> set[str]:
    package, lock = (
        json.loads((root / "delora-dashboard" / name).read_text(encoding="utf-8"))
        for name in ("package.json", "package-lock.json")
    )
    return {package["version"], lock["version"], lock["packages"][""]["version"]}


def run(*args: str, root: Path = REPO) -> subprocess.CompletedProcess[str]:
    script = root / "scripts" / "set_version.py"
    return subprocess.run(
        [sys.executable, str(script), *args], capture_output=True, text=True, check=False
    )


@pytest.fixture
def copy(tmp_path: Path) -> Path:
    files = ["pyproject.toml", "uv.lock", "delora-api/openapi.json", "scripts/set_version.py"]
    files += [f"delora-dashboard/{n}" for n in ("package.json", "package-lock.json")]
    for p in PACKAGES:
        files += [f"delora-{p}/pyproject.toml", f"delora-{p}/src/delora_{p}/__init__.py"]
    for name in files:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / name, tmp_path / name)
    return tmp_path


def test_all_parts_have_one_version() -> None:
    found = versions(REPO)
    assert len(found) == 8 + 8 + 1
    assert len(set(found.values())) == 1, found
    (python,) = set(found.values())
    for p in PACKAGES:
        assert import_module(f"delora_{p}").__version__ == python, p
    assert len(console_versions(REPO)) == 1
    r = run("--check")
    assert (r.returncode, r.stderr) == (0, ""), r.stderr


@pytest.mark.parametrize(
    ("given", "python", "console"),
    [
        ("1.0.0-rc.2", "1.0.0rc2", "1.0.0-rc.2"),
        ("v1.2.3", "1.2.3", "1.2.3"),
        ("1.1.0-dev.0", "1.1.0.dev0", "1.1.0-dev.0"),
    ],
)
def test_set_version_writes_every_place(copy: Path, given: str, python: str, console: str) -> None:
    before = {p: p.read_text(encoding="utf-8") for p in copy.rglob("*") if p.is_file()}
    r = run(given, root=copy)
    assert r.returncode == 0, r.stderr
    assert set(versions(copy).values()) == {python}
    assert console_versions(copy) == {console}
    for p in PACKAGES:
        code = (copy / f"delora-{p}/src/delora_{p}/__init__.py").read_text(encoding="utf-8")
        assert code.count(f'__version__ = "{python}"') == 1
    for path, old in before.items():  # nothing but the versions
        new = path.read_text(encoding="utf-8")
        changed = [
            line
            for line, was in zip(new.splitlines(), old.splitlines(), strict=True)
            if line != was
        ]
        assert all("version" in line for line in changed), path
        assert new.endswith("\n") == old.endswith("\n"), path
    assert run("--check", given, root=copy).returncode == 0


def test_check_names_the_place_that_differs(copy: Path) -> None:
    part = copy / "delora-worker/src/delora_worker/__init__.py"
    text = part.read_text(encoding="utf-8")
    at = text.index('__version__ = "')
    part.write_text(text[:at] + '__version__ = "0.0.1"\n', encoding="utf-8")
    r = run("--check", root=copy)
    assert r.returncode == 1
    assert "delora-worker/src/delora_worker/__init__.py" in r.stderr
    assert "0.0.1" in r.stderr


def test_check_refuses_a_tag_of_another_version() -> None:
    r = run("--check", "v9.9.9")
    assert r.returncode == 1
    assert "9.9.9" in r.stderr


@pytest.mark.parametrize("given", ["", "1.0", "1.0.0rc1", "1.0.0-rc", "latest", "1.0.0-rc.1\n"])
def test_a_version_of_another_form_changes_nothing(copy: Path, given: str) -> None:
    before = versions(copy)
    r = run(given, root=copy)
    assert r.returncode == 2, r.stdout
    assert versions(copy) == before


def test_the_release_compares_the_tag_with_the_code_before_it_builds() -> None:
    text = (REPO / ".github/workflows/release.yml").read_text(encoding="utf-8")
    check = text.index('scripts/set_version.py --check "$GITHUB_REF_NAME"')
    assert check < text.index("make images")
