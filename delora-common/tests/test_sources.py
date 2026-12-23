"""T3.11 (N-12): a run records which exact open-source model and data set it used.

The hub cache is built here as huggingface_hub lays it out (``refs/main``, ``snapshots/<commit>``,
files linked into ``blobs``), so nothing is downloaded.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from delora_common.manifest import build_manifest
from delora_common.sources import run_sources

MODEL_COMMIT = "12040accade4e8a0f71eabdb258fecc2e7e948be"
DATA_COMMIT = "eb185aade064a813bc0b7f42de02595523103ca4"
WEIGHTS = b"weights of the open-source model"
SHA = hashlib.sha256(WEIGHTS).hexdigest()
CONFIG = {"model": "distilbert", "data": {"dataset": "fancyzhx/ag_news"}}


def _repo(cache: Path, folder: str, commit: str) -> Path:
    repo = cache / folder
    (repo / "refs").mkdir(parents=True)
    (repo / "refs" / "main").write_text(commit)
    snapshot = repo / "snapshots" / commit
    snapshot.mkdir(parents=True)
    return snapshot


@pytest.fixture
def cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr("huggingface_hub.constants.HF_HUB_CACHE", str(tmp_path))
    return tmp_path


def test_a_run_names_the_exact_model_and_data_set(cache: Path) -> None:
    snapshot = _repo(cache, "models--distilbert-base-uncased", MODEL_COMMIT)
    blob = snapshot.parents[1] / "blobs" / SHA
    blob.parent.mkdir()
    blob.write_bytes(WEIGHTS)
    (snapshot / "model.safetensors").symlink_to(blob)
    _repo(cache, "datasets--fancyzhx--ag_news", DATA_COMMIT)
    assert run_sources(CONFIG) == {
        "model": {
            "name": "distilbert",
            "hf_id": "distilbert-base-uncased",
            "revision": MODEL_COMMIT,
            "weights_sha256": SHA,
        },
        "dataset": {"hf_id": "fancyzhx/ag_news", "revision": DATA_COMMIT},
    }


def test_the_hash_is_of_the_weights_on_disk_not_of_what_the_cache_calls_them(cache: Path) -> None:
    """The cache names a large file by the hash the hub announced. A file that was damaged or
    changed afterwards still carries that name."""
    snapshot = _repo(cache, "models--distilbert-base-uncased", MODEL_COMMIT)
    blob = snapshot.parents[1] / "blobs" / SHA
    blob.parent.mkdir()
    blob.write_bytes(b"changed on this computer")
    (snapshot / "model.safetensors").symlink_to(blob)
    model = run_sources(CONFIG)["model"]
    assert model["weights_sha256"] == hashlib.sha256(b"changed on this computer").hexdigest()


def test_older_repositories_keep_their_weights_in_the_pytorch_file(cache: Path) -> None:
    snapshot = _repo(cache, "models--distilbert-base-uncased", MODEL_COMMIT)
    (snapshot / "pytorch_model.bin").write_bytes(WEIGHTS)  # a copy, as on Windows without links
    assert run_sources(CONFIG)["model"]["weights_sha256"] == SHA


def test_what_the_cache_does_not_say_is_not_guessed(cache: Path) -> None:
    assert run_sources(CONFIG) == {
        "model": {
            "name": "distilbert",
            "hf_id": "distilbert-base-uncased",
            "revision": None,
            "weights_sha256": None,
        },
        "dataset": {"hf_id": "fancyzhx/ag_news", "revision": None},
    }
    assert run_sources({"model": "a-name-the-registry-does-not-know"})["model"] is None
    assert run_sources({}) == {"model": None, "dataset": None}


def test_every_training_run_records_it_and_an_analysis_of_older_runs_does_not(cache: Path) -> None:
    _repo(cache, "models--distilbert-base-uncased", MODEL_COMMIT)
    trained = build_manifest(kind="round", config=CONFIG, seeds={})
    assert trained["sources"]["model"]["revision"] == MODEL_COMMIT
    assert json.loads(json.dumps(trained["sources"])) == trained["sources"]
    # It reads runs made earlier, perhaps elsewhere: this computer's cache says nothing about them.
    assert "sources" not in build_manifest(kind="analysis:ablation", config=CONFIG, seeds={})
    assert "sources" not in build_manifest(kind="audit:factor_averaging", config=CONFIG, seeds={})
