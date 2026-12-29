"""The audit log keeps every scoring of a round; these tests pin which one the round's result counts
(N-4), and that a file holds exactly the records and columns that were asked for (N-7).

A round is scored again the way it happens in the project: the real pipeline runs on the same
folder with another policy, appends its verdicts to the log and writes a new round_result.json.
"""

from __future__ import annotations

import csv
import io
import json
import shutil
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from delora_api.app import create_app
from delora_api.auth.roles import ROUTES, Role
from delora_api.settings import Settings
from delora_engine.firewall import pipeline

sys.path.insert(0, str(Path(__file__).parent))
import synth

REPO = Path(__file__).parent.parent.parent
FIXTURE = Path(__file__).parent / "fixtures" / "runs"
V1 = "/api/v1"
AUDIT = f"{V1}/experiments/synth/audit"
E2 = "e2_detection--backdoor-r0_4-a0_5-s0"


def _client(runs: Path) -> TestClient:
    return TestClient(
        create_app(Settings(RUNS_DIR=runs, POLICIES_DIR=REPO / "policies", INDEX_TTL_S=0.0))
    )


@pytest.fixture(scope="module")
def runs(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """synth: rounds 000 to 002 scored with policy 0.0.1, then round-001 again with 0.0.2."""
    root = synth.build(tmp_path_factory.mktemp("rescored"))
    blind = synth.policy().with_stage1(tau_peer=5.0).model_copy(update={"version": "0.0.2"})
    pipeline.run(root / "synth" / "round-001", blind)
    return root


@pytest.fixture
def client(runs: Path) -> TestClient:
    return _client(runs)


def _records(c: TestClient, query: str = "", url: str = AUDIT) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    cursor: int | None = 0
    while cursor is not None:
        page = c.get(f"{url}?limit=7&cursor={cursor}{query}").json()
        out += page["items"]
        cursor = page["next_cursor"]
    return out


# ---------------------------------------------------------------- current and earlier scorings


def test_the_result_of_a_round_says_which_scoring_is_current(client: TestClient) -> None:
    records = _records(client)
    assert len(records) == 40
    marked = {
        True: [r["line"] for r in records if r["current"] is True],
        False: [r["line"] for r in records if r["current"] is False],
    }
    assert marked[False] == list(range(10, 20)), "the first scoring of round-001"
    assert marked[True] == [*range(10), *range(20, 40)]
    for rid in ("round-000", "round-001", "round-002"):
        result = client.get(f"{V1}/experiments/synth/rounds/{rid}").json()["result"]
        now = [r for r in records if r["round_id"] == rid and r["current"]]
        counts = Counter(r["verdict"] for r in now)
        assert {k: v for k, v in result["verdict_counts"].items() if v} == dict(counts)
        assert {r["policy_version"] for r in now} == {result["policy_version"]}


def test_a_scoring_repeated_with_the_same_policy_counts_once() -> None:
    """The project's own detection run: three scorings, each written three or more times."""
    records = _records(_client(FIXTURE), url=f"{V1}/experiments/{E2}/audit")
    now = [r for r in records if r["current"]]
    assert len(now) == 20 and len({r["client_id"] for r in now}) == 20
    assert Counter(r["verdict"] for r in now) == {"ALLOW": 13, "QUARANTINE": 7}
    assert {r["run_tag"] for r in now} == {"backdoor-r0.4-a0.5-s0|v2@0.3.0"}
    last = {r["client_id"]: r["line"] for r in records if r["run_tag"].endswith("|v2@0.3.0")}
    assert {r["client_id"]: r["line"] for r in now} == last


def test_without_a_result_no_scoring_is_called_current(runs: Path, tmp_path: Path) -> None:
    copy = Path(shutil.copytree(runs, tmp_path / "runs"))
    (copy / "synth" / "round-002" / "round_result.json").unlink()
    c = _client(copy)
    marks = {r["current"] for r in _records(c, "&round=round-002")}
    assert marks == {None}
    page = c.get(f"{AUDIT}?limit=200&scoring=current").json()
    assert {i["round_id"] for i in page["items"]} == {"round-000", "round-001"}


@pytest.mark.parametrize("order", ["asc", "desc"])
def test_the_log_can_be_read_without_its_earlier_scorings(client: TestClient, order: str) -> None:
    everything = _records(client, f"&order={order}")
    current = _records(client, f"&order={order}&scoring=current")
    assert current == [r for r in everything if r["current"]]
    assert _records(client, f"&order={order}&scoring=all") == everything
    assert client.get(f"{AUDIT}?scoring=newest").status_code == 422


def test_records_are_found_by_policy(client: TestClient) -> None:
    again = _records(client, "&policy=0.0.2")
    assert [r["line"] for r in again] == list(range(30, 40))
    assert _records(client, "&policy=9.9.9") == []
    assert len(_records(client, "&policy=0.0.1&round=round-001")) == 10


def test_a_page_says_how_much_there_is(client: TestClient) -> None:
    def page(query: str) -> dict[str, Any]:
        return dict(client.get(f"{AUDIT}?limit=5{query}").json())

    whole = page("")
    assert (whole["total"], whole["earlier"]) == (40, 10)
    assert whole["policies"] == ["0.0.1", "0.0.2"]
    assert (page("&cursor=20")["total"], page("&cursor=20")["earlier"]) == (40, 10)
    current = page("&scoring=current")
    assert (current["total"], current["earlier"]) == (30, 0)
    assert current["policies"] == ["0.0.1", "0.0.2"], "the choices do not depend on the filter"
    one = page("&round=round-001&verdict=QUARANTINE")
    assert (one["total"], one["earlier"]) == (3, 3), "policy 0.0.2 flags nobody"


# ---------------------------------------------------------------- the log as a file

LABELS = {
    "line": "Line",
    "timestamp": "Time",
    "round_id": "Round",
    "client_id": "Client",
    "verdict": "Verdict",
    "reasons": "Reason",
    "score": "Key score",
    "policy_version": "Policy",
    "scoring": "Scoring",
    "evidence_hash": "Evidence",
    "run_tag": "Run",
}
SCORING = {True: "current", False: "earlier", None: ""}


def _expected(record: dict[str, Any], column: str) -> str:
    if column == "line":
        return str(record["line"] + 1)  # people and editors count lines from 1
    if column == "reasons":
        return "; ".join(record["reasons"])
    if column == "score":
        s = record["scores"]
        value = s.get("projected_peer", s.get("combined"))
        return "" if value is None else repr(value)
    if column == "scoring":
        return SCORING[record["current"]]
    value = record[column]
    return "" if value is None else str(value)


@pytest.mark.parametrize(
    "query",
    ["", "&verdict=QUARANTINE", "&round=round-001&order=desc", "&scoring=current&policy=0.0.1"],
)
@pytest.mark.parametrize(
    "columns", [None, "line,client_id,verdict", "line,evidence_hash,score,scoring,run_tag"]
)
def test_the_csv_holds_the_records_and_columns_asked_for(
    client: TestClient, query: str, columns: str | None
) -> None:
    asked = f"?format=csv{query}" + ("" if columns is None else f"&columns={columns}")
    r = client.get(f"{AUDIT}/export{asked}")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert r.headers["content-disposition"].startswith('attachment; filename="audit-synth-')
    assert r.headers["content-disposition"].endswith('.csv"')
    names = list(LABELS) if columns is None else columns.split(",")
    rows = list(csv.reader(io.StringIO(r.text)))
    assert rows[0] == [LABELS[n] for n in names]
    records = _records(client, query)
    assert rows[1:] == [[_expected(rec, n) for n in names] for rec in records]


def test_the_jsonl_holds_each_record_as_the_firewall_wrote_it(
    client: TestClient, runs: Path
) -> None:
    written = (runs / "synth" / "audit.jsonl").read_text(encoding="utf-8").splitlines()
    r = client.get(f"{AUDIT}/export?format=jsonl&scoring=current&order=desc")
    assert r.headers["content-type"].startswith("application/x-ndjson")
    wanted = [rec["line"] for rec in _records(client, "&scoring=current&order=desc")]
    assert r.text.splitlines() == [written[i] for i in wanted]


def test_an_export_nobody_can_mean_is_refused(client: TestClient) -> None:
    assert client.get(f"{AUDIT}/export?columns=line,password").status_code == 422
    assert client.get(f"{AUDIT}/export?columns=").status_code == 422
    assert client.get(f"{AUDIT}/export?format=xlsx").status_code == 422
    assert client.get(f"{V1}/experiments/nope/audit/export").status_code == 404


def test_a_cell_never_starts_a_spreadsheet_formula(runs: Path, tmp_path: Path) -> None:
    """Names come from the nodes. A file must not run anything when it is opened (THREAT_MODEL)."""
    copy = Path(shutil.copytree(runs, tmp_path / "runs"))
    log = copy / "synth" / "audit.jsonl"
    last = json.loads(log.read_text().splitlines()[-1])
    with log.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({**last, "client_id": '=HYPERLINK("x")'}) + "\n")
    text = _client(copy).get(f"{AUDIT}/export?columns=line,client_id&order=desc").text
    assert list(csv.reader(io.StringIO(text)))[1] == ["41", '\'=HYPERLINK("x")']


def test_who_may_export_and_that_it_is_written_down() -> None:
    from delora_api.auth.audit import AUDITED

    assert ROUTES["exportAudit"] == Role.analyst
    assert AUDITED["exportAudit"] == "export.audit_log"


def test_a_log_nobody_wrote_yet_is_a_404(tmp_path: Path) -> None:
    runs = synth.build(tmp_path / "runs")
    (runs / "field" / "audit.jsonl").unlink()
    c = _client(runs)
    assert c.get(f"{V1}/experiments/field/audit").status_code == 404
    assert c.get(f"{V1}/experiments/field/audit/export").status_code == 404
