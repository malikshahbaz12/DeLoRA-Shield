"""ADR-026 with real parts: contracts on Anvil whose reporter is a council of three validators, the
API over HTTP, the bridge, and the validator program judging each round again. The updates are the
rehearsal's generated ones, because no policy in use can Block."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import uvicorn
from eth_account import Account
from test_bridge_anvil import (  # noqa: F401 - fixtures
    OTHERS,
    RING,
    Look,
    _make,
    _running,
    _until,
    chain,
    foundry,
    local,
)

from delora_api import settlement
from delora_api.app import create_app
from delora_api.settings import Settings
from delora_api.validation import ValidationService
from delora_bridge import rehearsal
from delora_bridge.chain_client import ChainClient
from delora_bridge.verdicts import RoundFacts
from delora_client import wallet
from delora_common.policy import load_policy
from delora_worker.validator import SAFE, DisagreesError, ValidationServer, Validator

REPO = Path(__file__).resolve().parents[2]
KEYS = {name: Account.create() for name in ("ada", "ben", "cem")}


@pytest.fixture(scope="module")
def deploy_env() -> dict[str, str]:
    return {
        "DELORA_VALIDATORS": ",".join(a.address for a in KEYS.values()),
        "DELORA_THRESHOLD": "2",
    }


@pytest.fixture
def site(chain: ChainClient) -> Iterator[tuple[Any, str]]:  # noqa: F811
    app = create_app(Settings())
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning"))
    thread = threading.Thread(target=server.run)
    thread.start()
    _until(lambda: server.started, "the API answers")
    yield app, f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    server.should_exit = True
    thread.join(20)


def _validators(
    site: tuple[Any, str],
    chain: ChainClient,  # noqa: F811
    work: Path,
) -> dict[str, Validator]:
    app, url = site
    service: ValidationService = app.state.validation
    accepted = {n: REPO / rehearsal.POLICY for n in ("ada", "ben")}
    accepted["cem"] = next(p for p in sorted((REPO / "policies").glob("*.yaml")))
    out = {}
    for name, account in KEYS.items():
        key = service.add(name, account.address)
        purse = wallet.Wallet(account, chain.url, chain.coordinator.address)
        out[name] = Validator(
            ValidationServer(url, key), purse, [load_policy(accepted[name])], work / name
        )
    return out


def test_two_of_three_validators_bring_the_slash(
    site: tuple[Any, str],
    chain: ChainClient,  # noqa: F811
    tmp_path: Path,
) -> None:
    look = Look(chain, _make("council"))
    who = _validators(site, chain, tmp_path)
    with _running():
        _until(lambda: bool(who["ada"].server.cases()), "a report waits for the validators")
        case = who["ada"].server.cases()[0]
        assert case["round_id"] == "round-002" and len(case["nodes"]) == len(RING)
        assert "attack" not in str(case).lower(), "no validator is told who the attackers are"
        # a signature by another one than the key's owner is refused
        with pytest.raises(Exception, match="signature"):
            who["ada"].server.vote(case["id"], {"agrees": True, "signature": who["ben"].sign(case)})
        # one that does not accept the policy refuses; the other two are enough
        assert who["cem"].look() == 1
        assert who["ada"].look() == 1 and who["ada"].look() == 0, "one vote each"
        number = look.round("round-002").chain_round_id or 0
        assert int(look.report(number)[2]) == 0, "one signature is not enough"
        assert who["ben"].look() == 1
        rows = look.wait_settled(3)
    assert [r.outcome for r in rows] == ["clean", "clean", "slashed"]
    assert {c: look.staked(c) for c in RING} == dict.fromkeys(RING, 0)
    assert all(look.staked(c) > 100 * 10**18 for c in OTHERS)
    votes = settlement.round_detail(look.db, look.run, "round-002").votes
    assert votes is not None and votes.needed == 2 and not votes.open
    assert {v.validator: v.agrees for v in votes.items} == {"ada": True, "ben": True, "cem": False}
    assert "policy" in next(v.note for v in votes.items if not v.agrees)


def test_a_dishonest_operator_cannot_have_an_honest_node_slashed(
    site: tuple[Any, str],
    chain: ChainClient,  # noqa: F811
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    victim = OTHERS[2]
    monkeypatch.setattr(RoundFacts, "blocked", property(lambda _self: [victim]))
    look = Look(chain, _make("framed", rounds=1))
    who = _validators(site, chain, tmp_path)
    with _running():
        _until(lambda: bool(who["ada"].server.cases()), "a report waits for the validators")
        case = who["ada"].server.cases()[0]

        # other lies about the same round are found too
        for change, reason in (
            ({"metrics_hash": "0x" + "00" * 32}, "hash"),
            ({"table": case["table"].replace("ALLOW", "BLOCK")}, "hash"),
            ({"council": chain.vault.address}, "council"),
            ({"number": case["number"] + 1}, "number"),
        ):
            with pytest.raises(DisagreesError, match=reason):
                who["ada"].check({**case, **change})
        shown = case["rounds"][0]
        with pytest.raises(DisagreesError, match="no place"):
            bad = {**shown, "files": [{**shown["files"][0], "path": "round-000/../../x"}]}
            who["ada"].check({**case, "rounds": [bad]})

        assert who["ada"].look() == 1 and who["ben"].look() == 1
        (row,) = look.wait_settled(1)
    assert row.outcome == "refused"
    assert look.staked(victim) == 100 * 10**18
    votes = settlement.round_detail(look.db, look.run, "round-000").votes
    assert votes is not None and all("accused" in v.note for v in votes.items)


@pytest.mark.parametrize(
    "path",
    ["/etc/passwd", "round-000/../x", "round-000/updates/../../x.safetensors", "round-000/a.py"],
)
def test_a_server_cannot_name_a_file_outside_the_round(path: str) -> None:
    assert not SAFE.fullmatch(path)
    assert SAFE.fullmatch("round-000/updates/client-01.safetensors")
