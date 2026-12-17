"""P1-09: delora-admin import-run refuses unsafe bundles and installs good ones as replays."""

from __future__ import annotations

import json
import stat
import zipfile
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient

from delora_api.admin_cli import main as admin
from delora_api.app import create_app
from delora_api.ops import import_run as ir
from delora_api.settings import Settings
from delora_common.artifacts import build_metadata, save_artifact
from delora_lab.bundle import PackError, pack

REPO = Path(__file__).parent.parent.parent


def _settings(runs: Path, **kw: Any) -> Settings:
    return Settings(
        RUNS_DIR=runs,
        POLICIES_DIR=REPO / "policies",
        GATES_FILE=REPO / "experiments/gates.yaml",
        INDEX_TTL_S=0.0,
        **kw,
    )


def _run(tmp: Path, name: str = "p1_tinyllama_attack") -> Path:
    run = tmp / "made" / name
    rdir = run / "round-000"
    (rdir / "updates").mkdir(parents=True)
    t = {"model.layers.0.self_attn.q_proj.lora_A.weight": np.ones((8, 16), np.float32)}
    for cid in ("client-00", "client-01"):
        meta = build_metadata(
            t, client_id=cid, round_id="round-000", model_spec="llama-tiny", lora_r=8, lora_alpha=16
        )
        save_artifact(rdir / "updates" / f"{cid}.safetensors", t, meta)
    (rdir / "manifest.json").write_text(
        json.dumps(
            {"round_id": "round-000", "simulated": True, "client_ids": ["client-00", "client-01"]}
        )
    )
    (run / "_labels").mkdir()
    (run / "_labels" / "round-000.json").write_text("{}")
    (run / "manifest.json").write_text(json.dumps({"kind": "experiment:federated"}))
    (run / "logs").mkdir()
    (run / "logs" / "run.txt").write_text("ok\n")
    return run


def _bundle(tmp: Path, **kw: Any) -> Path:
    path, _ = pack(_run(tmp, **kw), tmp / "bundle.zip")
    return path


def _rewrite(src: Path, dst: Path, edit: Any) -> Path:
    """Copy a bundle, letting ``edit(name, data, info)`` change or drop (return None) members
    and return extra (ZipInfo, bytes) pairs via edit('__extra__', ...)."""
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, "w") as zout:
        for info in zin.infolist():
            out = edit(info.filename, zin.read(info), info)
            if out is not None:
                zout.writestr(info, out)
        for info, data in edit("__extra__", b"", None) or []:
            zout.writestr(info, data)
    return dst


def _relist(path: Path, run: str = "p1_tinyllama_attack") -> None:
    """Make bundle.json list the members as they are now (to test checks behind the listing)."""
    import hashlib

    with zipfile.ZipFile(path) as zf:
        files = {
            i.filename.split("/", 1)[1]: hashlib.sha256(zf.read(i)).hexdigest()
            for i in zf.infolist()
            if not i.filename.endswith("/bundle.json") and not i.is_dir()
        }
        listing = json.loads(zf.read(f"{run}/bundle.json"))
    listing["files"] = files
    _rewrite(
        path,
        path.with_suffix(".tmp.zip"),
        lambda n, d, i: json.dumps(listing).encode() if n.endswith("/bundle.json") else d,
    ).replace(path)


def _refused(bundle: Path, runs: Path, match: str, **kw: Any) -> None:
    with pytest.raises(ir.BundleError, match=match):
        ir.import_bundle(bundle, _settings(runs, **kw))
    left = sorted(p.name for p in runs.iterdir()) if runs.exists() else []
    assert left == [], left  # nothing written, no staging folder left behind


def test_success_is_a_replay_in_the_api(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    res = ir.import_bundle(_bundle(tmp_path), _settings(runs))
    assert not res.unchanged and res.files == 7  # six run files + bundle.json
    imp = json.loads((runs / res.run / "import.json").read_text())
    assert imp["source"] == "imported" and imp["bundle_sha256"] == res.bundle_sha256
    assert (runs / res.run / "_labels" / "round-000.json").exists()
    with TestClient(create_app(_settings(runs))) as c:
        items = c.get("/api/v1/experiments").json()["items"]
    (exp,) = items
    assert exp["id"] == "p1_tinyllama_attack" and exp["source"] == "imported"
    assert exp["imported_utc"] == imp["imported_utc"]


def test_local_runs_are_marked_local(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    _run(tmp_path).rename(runs / "x" if runs.mkdir() is None else runs)
    with TestClient(create_app(_settings(runs))) as c:
        assert c.get("/api/v1/experiments").json()["items"][0]["source"] == "local"


def test_same_bundle_twice_changes_nothing(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    b = _bundle(tmp_path)
    first = ir.import_bundle(b, _settings(runs))
    before = {p: p.stat().st_mtime_ns for p in runs.rglob("*")}
    again = ir.import_bundle(b, _settings(runs))
    assert again.unchanged and again.bundle_sha256 == first.bundle_sha256
    assert {p: p.stat().st_mtime_ns for p in runs.rglob("*")} == before


def test_a_different_bundle_for_an_existing_run_is_refused(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    ir.import_bundle(_bundle(tmp_path), _settings(runs))
    other = _run(tmp_path / "o")
    (other / "logs" / "run.txt").write_text("changed\n")
    b2, _ = pack(other, tmp_path / "b2.zip")
    with pytest.raises(ir.BundleError, match="already exists"):
        ir.import_bundle(b2, _settings(runs))


@pytest.mark.parametrize(
    ("member", "match"),
    [
        ("p1_tinyllama_attack/../../evil.json", "unsafe path"),
        ("/etc/evil.json", "unsafe path"),
        ("p1_tinyllama_attack\\..\\evil.json", "unsafe path"),
        ("C:/evil.json", "unsafe path"),
        ("other_run/x.json", "exactly one top-level"),
        ("p1_tinyllama_attack/model.pkl", "file type not allowed"),
        ("p1_tinyllama_attack/round-000/updates/x.bin", "file type not allowed"),
    ],
)
def test_bad_member_names_are_refused(tmp_path: Path, member: str, match: str) -> None:
    good = _bundle(tmp_path)
    bad = _rewrite(
        good,
        tmp_path / "bad.zip",
        lambda n, d, i: [(zipfile.ZipInfo(member), b"{}")] if n == "__extra__" else d,
    )
    _refused(bad, tmp_path / "runs", match)


def test_symlink_member_is_refused(tmp_path: Path) -> None:
    link = zipfile.ZipInfo("p1_tinyllama_attack/round-000/link.json")
    link.external_attr = (stat.S_IFLNK | 0o777) << 16
    bad = _rewrite(
        _bundle(tmp_path),
        tmp_path / "bad.zip",
        lambda n, d, i: [(link, b"/etc/passwd")] if n == "__extra__" else d,
    )
    _refused(bad, tmp_path / "runs", "symbolic link")


def test_fifo_member_is_refused(tmp_path: Path) -> None:
    fifo = zipfile.ZipInfo("p1_tinyllama_attack/round-000/pipe.json")
    fifo.external_attr = (stat.S_IFIFO | 0o644) << 16
    bad = _rewrite(
        _bundle(tmp_path),
        tmp_path / "bad.zip",
        lambda n, d, i: [(fifo, b"")] if n == "__extra__" else d,
    )
    _refused(bad, tmp_path / "runs", "special file")


def test_bad_hash_is_refused(tmp_path: Path) -> None:
    bad = _rewrite(
        _bundle(tmp_path),
        tmp_path / "bad.zip",
        lambda n, d, i: (
            b"tampered\n" if n.endswith("logs/run.txt") else (None if n == "__extra__" else d)
        ),
    )
    _refused(bad, tmp_path / "runs", "sha256 of 'logs/run.txt' does not match")


def test_unlisted_and_missing_files_are_refused(tmp_path: Path) -> None:
    extra = zipfile.ZipInfo("p1_tinyllama_attack/notes.md")
    bad = _rewrite(
        _bundle(tmp_path),
        tmp_path / "bad.zip",
        lambda n, d, i: [(extra, b"x")] if n == "__extra__" else d,
    )
    _refused(bad, tmp_path / "runs", "does not match the bundle")
    gone = _rewrite(
        _bundle(tmp_path / "g"),
        tmp_path / "gone.zip",
        lambda n, d, i: None if n.endswith("logs/run.txt") or n == "__extra__" else d,
    )
    _refused(gone, tmp_path / "runs", "does not match the bundle")


def test_pickle_disguised_as_safetensors_is_refused(tmp_path: Path) -> None:
    import pickle

    payload = pickle.dumps({"x": 1})
    bad = _rewrite(
        _bundle(tmp_path),
        tmp_path / "bad.zip",
        lambda n, d, i: (
            payload if n.endswith("client-01.safetensors") else (None if n == "__extra__" else d)
        ),
    )
    _relist(bad)
    _refused(bad, tmp_path / "runs", "safetensors")


def test_size_limits(tmp_path: Path) -> None:
    b = _bundle(tmp_path)
    _refused(b, tmp_path / "r1", "members; the limit", IMPORT_MAX_FILES=3)
    _refused(b, tmp_path / "r2", "larger than", IMPORT_MAX_FILE_BYTES=100)
    _refused(b, tmp_path / "r3", "expands to", IMPORT_MAX_BYTES=1000)


def test_zip_bomb_ratio_is_refused(tmp_path: Path) -> None:
    bomb = zipfile.ZipInfo("p1_tinyllama_attack/round-000/bomb.json")
    bomb.compress_type = zipfile.ZIP_DEFLATED
    bad = _rewrite(
        _bundle(tmp_path),
        tmp_path / "bad.zip",
        lambda n, d, i: [(bomb, b"0" * (8 * 1024**2))] if n == "__extra__" else d,
    )
    _refused(bad, tmp_path / "runs", "compression ratio")


def test_bundle_without_listing_or_rounds_is_refused(tmp_path: Path) -> None:
    nolist = _rewrite(
        _bundle(tmp_path),
        tmp_path / "nolist.zip",
        lambda n, d, i: None if n.endswith("bundle.json") or n == "__extra__" else d,
    )
    _refused(nolist, tmp_path / "runs", "bundle.json is missing")
    (tmp_path / "junk.zip").write_bytes(b"not a zip")
    _refused(tmp_path / "junk.zip", tmp_path / "runs2", "not a zip")


def test_packer_refuses_unknown_types_and_unfinished_runs(tmp_path: Path) -> None:
    run = _run(tmp_path)
    (run / "logs" / "run.log").write_text("x")
    with pytest.raises(PackError, match="rename logs"):
        pack(run, tmp_path / "b.zip")
    (run / "logs" / "run.log").unlink()
    (run / "manifest.json").unlink()
    with pytest.raises(PackError, match=r"manifest\.json"):
        pack(run, tmp_path / "b.zip")


def test_packing_is_deterministic(tmp_path: Path) -> None:
    run = _run(tmp_path)
    a = pack(run, tmp_path / "a.zip")[0]
    b = pack(run, tmp_path / "b.zip")[0]
    with zipfile.ZipFile(a) as za, zipfile.ZipFile(b) as zb:
        assert [i.filename for i in za.infolist()] == [i.filename for i in zb.infolist()]
        for i in za.infolist():
            if not i.filename.endswith("bundle.json"):
                assert za.read(i) == zb.read(i.filename)


def test_cli(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    runs = tmp_path / "runs"
    monkeypatch.setenv("DELORA_API_RUNS_DIR", str(runs))
    b = _bundle(tmp_path)
    assert admin(["import-run", str(b)]) == 0
    assert "imported p1_tinyllama_attack" in capsys.readouterr().out
    assert admin(["import-run", str(b)]) == 0
    assert "nothing changed" in capsys.readouterr().out
    (tmp_path / "junk.zip").write_bytes(b"no")
    assert admin(["import-run", str(tmp_path / "junk.zip")]) == 1
    assert "bundle refused: not a zip" in capsys.readouterr().err
