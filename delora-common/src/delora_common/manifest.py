"""Run manifests (ADR-008): config, git commit, package versions, the exact open-source model, seeds,
artifact hashes, timing."""

from __future__ import annotations

import json
import os
import platform
import subprocess
import time
from importlib import metadata
from pathlib import Path
from typing import Any

from delora_common.hashing import sha256_file
from delora_common.sources import run_sources

TRACKED_PACKAGES = (
    "delora-common",
    "delora-client",
    "delora-engine",
    "delora-lab",
    "torch",
    "transformers",
    "peft",
    "datasets",
    "safetensors",
    "numpy",
    "scipy",
    "pydantic",
)

#: Kinds that only read runs made earlier, perhaps on another computer: what the model cache of this
#: one holds says nothing about them, so they record no ``sources``.
READS_RUNS = ("analysis:", "audit:")


def git_state(cwd: str | Path | None = None) -> dict[str, Any]:
    """Current git commit and whether the working tree is dirty (None outside a repo).

    A container image has no repository. Its build writes the commit it was made from into
    ``DELORA_BUILD_COMMIT`` (and ``DELORA_BUILD_DIRTY=1`` when files had been changed), so a run made
    in a container still says which code made it (ADR-024).
    """
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=cwd, capture_output=True, text=True, check=True
        ).stdout.strip()
        dirty = bool(
            subprocess.run(
                ["git", "status", "--porcelain", "--untracked-files=no"],
                cwd=cwd,
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip()
        )
    except (OSError, subprocess.CalledProcessError):
        built_from = os.environ.get("DELORA_BUILD_COMMIT")
        if not built_from:
            return {"commit": None, "dirty": None}
        return {"commit": built_from, "dirty": os.environ.get("DELORA_BUILD_DIRTY") == "1"}
    return {"commit": commit, "dirty": dirty}


def package_versions() -> dict[str, str | None]:
    """Installed versions of the packages that influence results."""
    out: dict[str, str | None] = {}
    for name in TRACKED_PACKAGES:
        try:
            out[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            out[name] = None
    return out


def environment() -> dict[str, Any]:
    """Python, OS and CPU description."""
    return {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "processor": platform.processor() or platform.machine(),
    }


def build_manifest(
    *,
    kind: str,
    config: dict[str, Any],
    seeds: dict[str, int],
    artifacts: dict[str, str | Path] | None = None,
    timing: dict[str, float] | None = None,
    results: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Assemble a manifest dict. ``artifacts`` maps a label to a file that gets hashed."""
    manifest: dict[str, Any] = {
        "kind": kind,
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "git": git_state(),
        "packages": package_versions(),
        "environment": environment(),
        "config": config,
        "seeds": seeds,
        "artifacts": {k: sha256_file(v) for k, v in (artifacts or {}).items()},
        "timing_s": timing or {},
        "results": results or {},
    }
    if not kind.startswith(READS_RUNS):
        manifest["sources"] = run_sources(config)
    return manifest


def write_manifest(path: str | Path, manifest: dict[str, Any]) -> Path:
    """Write ``manifest`` as indented JSON."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(manifest, indent=2, sort_keys=True, default=str) + "\n", "utf-8")
    return p
