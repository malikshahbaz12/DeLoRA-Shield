"""An update file comes from a stranger: whatever its header says, the reader answers with
``ArtifactError``. Any other error would stop the judging of the whole round."""

from __future__ import annotations

import json
import struct
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from delora_common.artifacts import (
    MAX_TENSORS,
    ArtifactError,
    build_metadata,
    load_artifact,
    read_header,
    read_metadata,
    save_artifact,
)

Header = dict[str, Any]
TENSOR = {"dtype": "F32", "shape": [2, 2], "data_offsets": [0, 16]}


@pytest.fixture
def file(tmp_path: Path) -> Path:
    tensors = {"a": np.ones((2, 2), dtype=np.float32)}
    meta = build_metadata(
        tensors, client_id="anna", round_id="round-000", model_spec="m", lora_r=2, lora_alpha=4
    )
    return save_artifact(tmp_path / "anna.safetensors", tensors, meta)


def with_header(file: Path, header: bytes) -> Path:
    raw = file.read_bytes()
    (n,) = struct.unpack("<Q", raw[:8])
    file.write_bytes(struct.pack("<Q", len(header)) + header + raw[8 + n :])
    return file


def changed(file: Path, **entries: Any) -> Path:
    """The same file, with other or more entries in its header."""
    return with_header(file, json.dumps({**read_header(file), **entries}).encode())


def refused(file: Path) -> None:
    for read in (read_header, read_metadata, load_artifact):
        with pytest.raises(ArtifactError) as e:
            read(file)
        assert len(str(e.value)) < 400, "a stranger's words must not fill the audit log"


def test_the_file_the_other_tests_change_is_a_right_one(file: Path) -> None:
    changed(file)
    assert set(read_header(file)) == {"__metadata__", "a"}
    assert read_metadata(file).client_id == "anna"
    assert load_artifact(file)[0]["a"].sum() == 4


@pytest.mark.parametrize(
    "header",
    [b"[" * 50_000, b'{"a":' * 50_000, b'{"a": ' + b"1" * 5000 + b"}", b"\xff{}", b"{", b"[1]"],
    ids=["nested lists", "nested objects", "a very long number", "not text", "cut", "a list"],
)
def test_a_header_that_cannot_be_read(file: Path, header: bytes) -> None:
    refused(with_header(file, header))


@pytest.mark.parametrize("entry", [None, 5, 1.5, True, "x", [], [1]])
@pytest.mark.parametrize("name", ["__metadata__", "a", "another"])
def test_every_entry_is_an_object(file: Path, name: str, entry: Any) -> None:
    refused(changed(file, **{name: entry}))


@pytest.mark.parametrize(
    "part",
    [
        {"dtype": None},
        {"dtype": 32},
        {"dtype": "F" * 1000},
        {"shape": None},
        {"shape": 4},
        {"shape": "22"},
        {"shape": [2, -2]},
        {"shape": [2, 2.0]},
        {"shape": [2, True]},
        {"shape": [2, 10**30]},
        {"shape": [1] * 1000},
    ],
    ids=lambda p: str(p)[:30],
)
def test_a_tensor_says_its_type_and_its_shape(file: Path, part: Header) -> None:
    refused(changed(file, a={**TENSOR, **part}))


@pytest.mark.parametrize("missing", ["dtype", "shape"])
def test_a_tensor_without_a_type_or_a_shape(file: Path, missing: str) -> None:
    refused(changed(file, a={k: v for k, v in TENSOR.items() if k != missing}))


def test_names_and_their_number_have_a_limit(file: Path, tmp_path: Path) -> None:
    before = file.read_bytes()
    refused(changed(file, **{"n" * 1000: TENSOR}))
    file.write_bytes(before)
    refused(changed(file, **{f"t{i}": TENSOR for i in range(MAX_TENSORS)}))


def test_the_librarys_own_error_is_cut(file: Path) -> None:
    """It repeats what the file says."""
    changed(file, a={**TENSOR, "x" * 5000: 1, "data_offsets": "y" * 5000})
    with pytest.raises(ArtifactError) as e:
        load_artifact(file)
    assert len(str(e.value)) < 400
