"""The validators' side of the API (ADR-026) without a chain."""

from __future__ import annotations

from pathlib import Path

import pytest
from eth_account import Account
from eth_account.messages import encode_typed_data
from fastapi.testclient import TestClient
from sqlalchemy import select

from delora_api.app import create_app
from delora_api.db.models import ChainDeployment, ChainRound, ReportCase, ReportVote
from delora_api.settings import Settings
from delora_common.node_wallet import report_message

COUNCIL = "0x" + "11" * 20
NODES = [Account.create().address]
HASH = "0x" + "ab" * 32


@pytest.fixture
def api(tmp_path: Path) -> TestClient:
    runs = tmp_path / "runs"
    folder = runs / "exp" / "round-000"
    (folder / "updates").mkdir(parents=True)
    (folder / "updates" / "a.safetensors").write_bytes(b"numbers")
    (folder / "manifest.json").write_text(
        '{"round_id": "round-000", "malicious": ["a"], "declared_sha256": {"a": "00"}}'
    )
    settings = Settings(RUNS_DIR=str(runs), DATABASE_URL=f"sqlite:///{tmp_path / 'v.db'}")
    app = create_app(settings)
    with TestClient(app) as client:
        client.get("/api/v1/validation/cases", headers={"Authorization": "Bearer x"})
        with app.state.db.session() as s:
            s.add(
                ChainDeployment(
                    id="d", chain_id=31337, genesis_hash="0x", contracts={}, roles={},
                    parameters={}, first_block=0,
                )
            )  # fmt: skip
            s.flush()
            r = ChainRound(
                deployment_id="d", run_id="exp", round_id="round-000", model_version="m",
                status="open", chain_round_id=4, verdict_table="{}", table_hash=HASH,
            )  # fmt: skip
            s.add(r)
            s.flush()
            s.add(
                ReportCase(
                    chain_round=r.id, chain_id=31337, council=COUNCIL, number=4,
                    metrics_hash=HASH, nodes=NODES, uri="", needed=1, open=True,
                )
            )  # fmt: skip
        yield client


def _sign(account: object, number: int = 4) -> str:
    message = report_message(31337, COUNCIL, number, HASH, NODES, "")
    signed = account.sign_message(encode_typed_data(full_message=message))  # type: ignore[attr-defined]
    return "0x" + bytes(signed.signature).hex()


def test_only_a_validator_with_a_valid_key_gets_in(api: TestClient) -> None:
    service = api.app.state.validation  # type: ignore[attr-defined]
    assert api.get("/api/v1/validation/cases").status_code == 401
    key = service.add("ada", Account.create().address)
    auth = {"Authorization": f"Bearer {key}"}
    assert api.get("/api/v1/validation/cases", headers=auth).status_code == 200
    with pytest.raises(ValueError, match="already"):
        service.add("ada", Account.create().address)
    with pytest.raises(ValueError, match="address"):
        service.add("ben", "0x12")
    for name in ("", "b" * 65, "ben\n", "ben\x00", "\u202eneb"):
        with pytest.raises(ValueError, match="name"):
            service.add(name, Account.create().address)
    assert service.remove("ada") and not service.remove("ada")
    assert api.get("/api/v1/validation/cases", headers=auth).status_code == 401


def test_a_case_shows_the_files_and_not_who_attacks(api: TestClient) -> None:
    key = api.app.state.validation.add("ada", Account.create().address)  # type: ignore[attr-defined]
    auth = {"Authorization": f"Bearer {key}"}
    answer = api.get("/api/v1/validation/cases", headers=auth)
    assert "malicious" not in answer.text
    (case,) = answer.json()["items"]
    (shown,) = case["rounds"]
    assert shown["declared"] == {"a": "00"} and shown["number"] == 4
    (file,) = shown["files"]
    base = f"/api/v1/validation/cases/{case['id']}/files/"
    assert api.get(base + file["path"], headers=auth).content == b"numbers"
    for other in ("round-000/manifest.json", "round-000/%2e%2e/%2e%2e/v.db", "x"):
        assert api.get(base + other, headers=auth).status_code == 404


def test_a_vote_counts_once_and_only_with_the_own_signature(api: TestClient) -> None:
    ada, ben = Account.create(), Account.create()
    service = api.app.state.validation  # type: ignore[attr-defined]
    auth = {"Authorization": f"Bearer {service.add('ada', ada.address)}"}
    other = {"Authorization": f"Bearer {service.add('ben', ben.address)}"}
    url = "/api/v1/validation/cases/1/vote"
    for signature in (_sign(ben), _sign(ada, number=5), "0x" + "00" * 65, None):
        r = api.put(url, headers=auth, json={"agrees": True, "signature": signature})
        assert r.status_code == 403 and r.json()["type"].endswith(":wrong-signature")
    good = {"agrees": True, "signature": _sign(ada)}
    assert api.put(url, headers=auth, json=good).status_code == 200
    assert api.put(url, headers=auth, json={"agrees": False}).status_code == 409
    assert api.get("/api/v1/validation/cases", headers=auth).json()["items"] == []
    with service.db.session() as s:
        s.get(ReportCase, 1).open = False
    r = api.put(url, headers=other, json={"agrees": False})
    assert r.json()["type"].endswith(":case-closed")


def test_a_strange_note_is_no_reason_to_lose_a_vote(api: TestClient) -> None:
    ada = Account.create()
    service = api.app.state.validation  # type: ignore[attr-defined]
    auth = {"Authorization": f"Bearer {service.add('ada', ada.address)}"}
    vote = {"agrees": True, "signature": _sign(ada), "note": "two\nlines\x00\u202e, one sign"}
    r = api.put("/api/v1/validation/cases/1/vote", headers=auth, json=vote)
    assert r.status_code == 200, r.text
    with service.db.session() as s:
        assert s.scalars(select(ReportVote.note)).all() == ["two\nlines, one sign"]
