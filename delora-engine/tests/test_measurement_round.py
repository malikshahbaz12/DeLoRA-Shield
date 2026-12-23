"""What a measurement policy and a power cut leave behind can be read again.

* ``policies/tinyllama.yaml`` 0.6.0 sets its thresholds to infinity: it measures and never
  quarantines. JSON has no infinity, so the round file held null where its own schema wanted a
  number, and nobody could read the round again: the first TinyLlama calibration run, for one.
* A run that is cut off while it writes leaves half a line at the end of its audit log. The next
  record was written onto that half line and was lost with it, and a resumed run whose policy has
  attribution rules could not read its own log.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from helpers import SPEC_NAME, honest_rows, policy, write_round
from test_stage1_v2 import _write_refs, make_round

from delora_common.policy import load_policy
from delora_common.schemas import RoundResult
from delora_engine.audit.log import AuditLog
from delora_engine.firewall import round_result
from delora_engine.firewall.pipeline import run

REPO = Path(__file__).parent.parent.parent


def _strict(text: str) -> dict[str, object]:
    def refuse(name: str) -> None:
        raise AssertionError(f"{name} is not JSON")

    doc: dict[str, object] = json.loads(text, parse_constant=refuse)
    return doc


def test_a_round_judged_by_the_measurement_policy_can_be_read_again(tmp_path: Path) -> None:
    _write_refs(tmp_path / "refs")
    rdir = write_round(tmp_path / "run", make_round(20, 8, 42)[0])
    measure = load_policy(REPO / "policies" / "tinyllama.yaml").model_copy(
        update={"model": SPEC_NAME}
    )
    res = run(rdir, measure, reference_dir=tmp_path / "refs")
    assert {r.verdict.value for r in res.records} == {"ALLOW"}, "a ring of 8, measured, not judged"
    assert res.report_dir is not None
    for folder in (rdir, res.report_dir):
        text = (folder / round_result.FILE_NAME).read_text()
        _strict(text)
        rr = RoundResult.model_validate_json(text)
        assert rr.threshold is None and rr.measured_only == "projected_peer"
        assert rr.policy_version == "0.6.0" and rr.verdict_counts["ALLOW"] == 20


def test_a_file_written_before_this_was_known_is_read_the_same_way(tmp_path: Path) -> None:
    rdir = write_round(tmp_path, honest_rows(6, np.random.default_rng(1)))
    run(rdir, policy())
    doc = json.loads((rdir / round_result.FILE_NAME).read_text())
    assert "measured_only" not in doc, "the file of an ordinary round is what it always was"
    doc["threshold"] = {"value": None, "method": "null p99", "statistic": "projected_peer"}
    rr = RoundResult.model_validate(doc)
    assert rr.threshold is None and rr.measured_only == "projected_peer"


def test_the_round_file_is_whole_or_not_there(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A run that finds the file believes that the firewall is done with the round."""
    rdir = write_round(tmp_path, honest_rows(6, np.random.default_rng(1)))
    run(rdir, policy())
    path = rdir / round_result.FILE_NAME
    before = path.read_text()
    result = RoundResult.model_validate_json(before)
    write_text = Path.write_text

    def disk_full(self: Path, data: str, **kwargs: str) -> int:
        write_text(self, data[:50], **kwargs)
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(Path, "write_text", disk_full)
    with pytest.raises(OSError):
        round_result.write(result, rdir)
    assert path.read_text() == before
    monkeypatch.undo()
    round_result.write(result, rdir)
    assert sorted(p.name for p in rdir.glob("round_result*")) == [round_result.FILE_NAME]


def _run_cut_off(tmp_path: Path) -> tuple[Path, AuditLog, list[str]]:
    rdir = write_round(tmp_path, honest_rows(6, np.random.default_rng(1)))
    run(rdir, policy())
    log = AuditLog(tmp_path / "audit.jsonl")
    lines = log.path.read_text().splitlines()
    log.path.write_text("\n".join(lines[:5]) + "\n" + lines[5][:80])  # the sixth is half a line
    return rdir, log, lines


def test_a_record_never_joins_a_half_written_line(tmp_path: Path) -> None:
    rdir, log, lines = _run_cut_off(tmp_path)
    run(rdir, policy())  # the round is judged again after the restart
    text = log.path.read_text().splitlines()
    assert log.path.read_text().endswith("}\n")
    assert len(text) == 5 + 1 + 6
    assert text[5] == lines[5][:80], "what is there stays as it is: the log only grows"
    assert [json.loads(x)["client_id"] for x in text[6:]] == [
        json.loads(x)["client_id"] for x in lines
    ]


def test_a_half_written_line_is_named_and_the_rest_is_read(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    rdir, log, _ = _run_cut_off(tmp_path)
    with pytest.raises(ValueError):  # it may still be in the middle of being written
        list(log.read())
    run(rdir, policy())
    caplog.clear()
    assert len(list(log.read())) == 5 + 6
    said = [(r.getMessage(), vars(r)["line"]) for r in caplog.records]
    assert said == [("unreadable audit line", 6)]


def test_a_resumed_run_that_reads_its_own_log_goes_on(tmp_path: Path) -> None:
    """Attribution asks the log when a client was first flagged, before anything is appended."""
    _write_refs(tmp_path / "refs")
    names = load_policy(REPO / "policies" / "attribution.yaml").model_copy(
        update={"model": SPEC_NAME}
    )
    rdir = write_round(tmp_path / "run", make_round(20, 8, 42)[0])
    first = run(rdir, names, reference_dir=tmp_path / "refs")
    log = tmp_path / "run" / "audit.jsonl"
    log.write_text(log.read_text()[:-200])
    again = run(rdir, names, reference_dir=tmp_path / "refs")
    assert [r.verdict for r in again.records] == [r.verdict for r in first.records]
    assert len(list(AuditLog(log).read())) == 19 + 20
