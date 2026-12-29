"""Live runs (ADR-023): what a node with a key may do, and everything that is refused.

The routes are the real ones. The model is not loaded: a stand-in for the coordinator lays out the
rounds and reports a fixed accuracy, so the tests need no download. The firewall that judges the
round, and the merge, are the real ones, with policy v1, which needs no class references.
"""

from __future__ import annotations

import hashlib
import json
import math
import struct
import sys
import threading
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from eth_account import Account
from eth_account.messages import encode_typed_data
from fastapi.testclient import TestClient

from delora_api.app import create_app
from delora_api.auth.ratelimit import WRONG_KEYS_PER_MINUTE
from delora_api.db import LiveNode, LiveUpdate, UserAction, utcnow
from delora_api.db import queue as q
from delora_api.db.models import ChainDeployment, ChainEvent, LiveRun
from delora_api.live.service import MODEL_DIR, TASK, write_json
from delora_common.artifacts import TensorDict, build_metadata, load_artifact, save_artifact
from delora_common.config import load_config
from delora_common.node_wallet import wallet_message
from delora_common.registry import get_spec
from delora_worker import live
from delora_worker.worker import JobContext

sys.path.insert(0, str(Path(__file__).parent))
from test_studio_i29 import _settings

REPO = Path(__file__).resolve().parents[2]
RUNS = "/api/v1/live/runs"
NODE = "/api/v1/live/node"
NODES = ("anna", "bilal", "chen", "dua")
R, ALPHA = 8, 16.0


class Coordinator(live._Coordinator):
    def __init__(self, _settings: Any = None, _model: str = "distilbert") -> None:
        self.cfg = load_config(str(REPO / "experiments" / "live" / "distilbert.yaml"))

    def accuracy(self, adapter: TensorDict) -> dict[str, float | None]:
        return {"cta": 0.5, "asr": None}


def tensors(seed: int, scale: float = 0.01) -> TensorDict:
    rng = np.random.default_rng(seed)
    shapes = get_spec("distilbert").adapter_tensor_shapes(R)
    return {k: rng.normal(0, scale, s).astype(np.float32) for k, s in shapes.items()}


def update_bytes(
    tmp: Path,
    node: str,
    round_id: str = "round-000",
    seed: int = 1,
    *,
    times: float = 1.0,
    broken: bool = False,
    n_samples: int = 120,
) -> bytes:
    delta = {k: v * np.float32(times) for k, v in tensors(seed).items()}
    if broken:
        delta[min(delta)].flat[0] = np.nan
    meta = build_metadata(
        delta,
        client_id=node,
        round_id=round_id,
        model_spec="distilbert",
        lora_r=R,
        lora_alpha=ALPHA,
        n_samples=n_samples,
    )
    return save_artifact(tmp / f"{node}-{round_id}.safetensors", delta, meta).read_bytes()


class Site:
    """The server, an operator's browser, and the worker's part done by hand."""

    def __init__(self, tmp: Path, **kw: Any) -> None:
        self.tmp = tmp
        self.settings = _settings(
            tmp / "runs", **{"LIVE_ENABLED": True, "ACTIVE_POLICY": "v1.yaml", **kw}
        )
        self.app = create_app(self.settings)
        self.db = self.app.state.db
        self.http = TestClient(self.app)

    def job(self) -> JobContext:
        claimed = q.claim_next(self.db, "test-worker", ["live"])
        assert claimed is not None, "a live job is queued"
        return JobContext(claimed, self.db, self.settings, threading.Event())

    def run(self, **body: Any) -> str:
        """A run whose first round is open."""
        r = self.http.post(RUNS, json={"name": "two computers", "rounds": 2, **body})
        assert r.status_code == 201, r.text
        assert r.json()["status"] == "preparing"
        run_id: str = r.json()["id"]
        ctx = self.job()
        folder = self.settings.runs_root() / live.LIVE_DIR / run_id
        (folder / MODEL_DIR).mkdir(parents=True)
        c = Coordinator()
        write_json(
            folder / MODEL_DIR / TASK,
            {
                "model": {
                    "name": "distilbert",
                    "hf_id": "distilbert-base-uncased",
                    "revision": None,
                    "weights_sha256": None,
                },
                "labels": ["World", "Sports", "Business", "Sci/Tech"],
                "lora": c.cfg.lora.model_dump(mode="json"),
                "train": {"epochs": 1},
            },
        )
        write_json(folder / live.STATE_FILE, {"initial": c.accuracy({}), "rounds": []})
        row = live._Run(run_id, "distilbert", body.get("rounds", 2), 0, "v1.yaml", folder)
        live._lay_out(ctx, row, c, 0, tensors(0))
        live._advance(ctx, row, 0, {})
        return run_id

    def add(self, run_id: str, node: str) -> dict[str, str]:
        r = self.http.post(f"{RUNS}/{run_id}/nodes", json={"node_id": node})
        assert r.status_code == 201, r.text
        return {"Authorization": f"Bearer {r.json()['key']}"}

    def send(
        self, key: dict[str, str], body: bytes, round_id: str = "round-000", **headers: str
    ) -> Any:
        said = {"X-Update-Sha256": hashlib.sha256(body).hexdigest(), "X-Train-Seconds": "12.5"}
        return self.http.put(
            f"{NODE}/rounds/{round_id}/update", content=body, headers={**key, **said, **headers}
        )


def slug(r: Any) -> str:
    return str(r.json()["type"]).rsplit(":", 1)[-1]


@pytest.fixture
def site(tmp_path: Path) -> Site:
    return Site(tmp_path)


def test_live_runs_are_off_by_default(tmp_path: Path) -> None:
    off = Site(tmp_path, LIVE_ENABLED=False)
    r = off.http.get(RUNS)
    assert (r.status_code, slug(r)) == (403, "live-disabled")
    r = off.http.get(NODE, headers={"Authorization": "Bearer dsn_whatever"})
    assert (r.status_code, slug(r)) == (403, "live-disabled")


def test_the_key_is_sent_once_and_only_its_hash_is_kept(site: Site) -> None:
    run_id = site.run()
    key = site.add(run_id, "anna")["Authorization"].removeprefix("Bearer ")
    assert key not in site.http.get(f"{RUNS}/{run_id}").text
    with site.db.session() as s:
        assert s.query(LiveNode).one().key_sha256 == hashlib.sha256(key.encode()).hexdigest()
        actions = s.query(UserAction).all()
        assert "live.node_added" in {a.action for a in actions}
        assert all(key not in json.dumps([a.target, a.detail]) for a in actions)


def test_a_wrong_or_withdrawn_key_is_refused(site: Site) -> None:
    run_id = site.run()
    key = site.add(run_id, "anna")
    assert site.http.get(NODE).status_code == 401
    r = site.http.get(NODE, headers={"Authorization": "Bearer dsn_wrong"})
    assert (r.status_code, slug(r)) == (401, "unknown-node-key")
    assert site.http.get(NODE, headers=key).status_code == 200
    assert site.http.delete(f"{RUNS}/{run_id}/nodes/anna").status_code == 200
    assert site.http.get(NODE, headers=key).status_code == 401


def test_wrong_keys_are_limited_per_address(site: Site) -> None:
    wrong = {"Authorization": "Bearer dsn_wrong"}
    codes = [site.http.get(NODE, headers=wrong).status_code for _ in range(WRONG_KEYS_PER_MINUTE)]
    assert set(codes) == {401}
    r = site.http.get(NODE, headers=wrong)
    assert r.status_code == 429 and int(r.headers["Retry-After"]) > 0


def test_an_update_in_another_nodes_name_is_refused(site: Site) -> None:
    run_id = site.run()
    site.add(run_id, "anna")
    bilal = site.add(run_id, "bilal")
    r = site.send(bilal, update_bytes(site.tmp, "anna"))
    assert (r.status_code, slug(r)) == (403, "wrong-node")


def test_an_update_for_another_round_is_refused(site: Site) -> None:
    key = site.add(site.run(), "anna")
    r = site.send(key, update_bytes(site.tmp, "anna", "round-001"))
    assert (r.status_code, slug(r)) == (422, "wrong-update")
    r = site.send(key, update_bytes(site.tmp, "anna", "round-001"), "round-001")
    assert (r.status_code, slug(r)) == (409, "round-not-open")


def test_a_changed_file_is_refused(site: Site) -> None:
    run_id = site.run()
    key = site.add(run_id, "anna")
    body = update_bytes(site.tmp, "anna")
    changed = body[:-1] + bytes([body[-1] ^ 1])
    r = site.send(key, changed, **{"X-Update-Sha256": hashlib.sha256(body).hexdigest()})
    assert (r.status_code, slug(r)) == (422, "sha256-differs")
    r = site.send(key, b"PK\x03\x04 not safetensors")
    assert (r.status_code, slug(r)) == (422, "not-an-update")
    left = [p for p in site.settings.runs_root().rglob("*") if p.is_file() and "updates" in p.parts]
    assert left == [], "nothing of a refused file is kept"


def test_a_file_that_only_looks_like_an_update_is_refused_at_the_door(site: Site) -> None:
    """Its metadata is right and one of its other entries is not. In the round it would have
    stopped the judging for every node."""
    key = site.add(site.run(), "anna")
    raw = update_bytes(site.tmp, "anna")
    (n,) = struct.unpack("<Q", raw[:8])
    header = json.dumps({**json.loads(raw[8 : 8 + n]), "another": 5}).encode()
    r = site.send(key, struct.pack("<Q", len(header)) + header + raw[8 + n :])
    assert (r.status_code, slug(r)) == (422, "not-an-update")
    assert site.send(key, raw).status_code == 201, "the right file still has its place"


def test_a_file_cannot_claim_more_samples_than_exist(site: Site) -> None:
    """The number stands in the round's files and in the database, whose columns end somewhere."""
    key = site.add(site.run(), "anna")
    for claimed in (10**9 + 1, 2**63, 10**30):
        r = site.send(key, update_bytes(site.tmp, "anna", n_samples=claimed))
        assert (r.status_code, slug(r)) == (422, "wrong-update"), r.text
    assert site.send(key, update_bytes(site.tmp, "anna", n_samples=10**9)).status_code == 201


def test_a_large_update_is_refused(tmp_path: Path) -> None:
    site = Site(tmp_path, LIVE_MAX_UPDATE_BYTES=2048)
    key = site.add(site.run(), "anna")
    r = site.send(key, update_bytes(site.tmp, "anna"))
    assert (r.status_code, slug(r)) == (413, "update-too-large")


def test_a_second_update_is_refused(site: Site) -> None:
    run_id = site.run()
    key = site.add(run_id, "anna")
    site.add(run_id, "bilal")
    assert site.send(key, update_bytes(site.tmp, "anna", seed=1)).status_code == 201
    r = site.send(key, update_bytes(site.tmp, "anna", seed=2))
    assert (r.status_code, slug(r)) == (409, "already-sent")
    with site.db.session() as s:
        assert s.query(LiveUpdate).count() == 1


def test_a_round_needs_as_many_updates_as_stage_1(site: Site) -> None:
    r = site.http.post(RUNS, json={"name": "too small", "min_nodes": 2})
    assert (r.status_code, slug(r)) == (422, "too-few-nodes")
    run_id = site.run()
    key = site.add(run_id, "anna")
    assert site.send(key, update_bytes(site.tmp, "anna")).status_code == 201
    run = site.http.get(f"{RUNS}/{run_id}").json()
    assert run["status"] == "open", "all of its one node have sent, and that is not enough"
    r = site.http.post(f"{RUNS}/{run_id}/close")
    assert (r.status_code, slug(r)) == (409, "too-few-updates")


def test_withdrawing_a_key_takes_its_update_out_of_the_open_round(site: Site) -> None:
    run_id = site.run()
    key = site.add(run_id, "anna")
    site.add(run_id, "bilal")
    site.send(key, update_bytes(site.tmp, "anna"))
    after = site.http.delete(f"{RUNS}/{run_id}/nodes/anna").json()
    assert (after["sent"], after["nodes"]) == (0, 1)
    assert not list(site.settings.runs_root().rglob("anna.safetensors"))


def test_a_round_from_the_first_update_to_the_next_round(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(live, "_Coordinator", Coordinator)
    run_id = site.run()
    keys = {n: site.add(run_id, n) for n in NODES}
    exp = f"live--{run_id}"
    lineage = f"/api/v1/experiments/{exp}/rounds/round-000/lineage"

    assert site.send(keys["anna"], update_bytes(site.tmp, "anna", seed=1)).status_code == 201
    now = site.http.get(lineage).json()
    assert (now["under_way"], now["expected"], now["live"]) == (True, len(NODES), True)
    assert [(n["client_id"], n["n_samples"]) for n in now["nodes"]] == [("anna", 120)]

    for i, n in enumerate(NODES[1:], start=2):
        assert site.send(keys[n], update_bytes(site.tmp, n, seed=i)).status_code == 201
    assert site.http.get(f"{RUNS}/{run_id}").json()["status"] == "judging"
    live.run_live_job(site.job())

    run = site.http.get(f"{RUNS}/{run_id}").json()
    assert (run["status"], run["current_round"], run["error"]) == ("open", 1, None)
    rdir = site.settings.runs_root() / "live" / run_id / "round-000"
    manifest = json.loads((rdir / "manifest.json").read_text())
    assert manifest["simulated"] is False and manifest["client_ids"] == sorted(NODES)
    done = site.http.get(lineage).json()
    assert done["under_way"] is False and len(done["nodes"]) == len(NODES)
    assert all(n["verdict"] is not None for n in done["nodes"])
    task = site.http.get(NODE, headers=keys["anna"]).json()
    assert (task["round_id"], task["sent"]) == ("round-001", False)


def _judged(site: Site, sent: dict[str, dict[str, Any]]) -> tuple[Path, dict[str, Any]]:
    """The folder of a judged first round, and its record of the merge."""
    run_id = site.run()
    keys = {n: site.add(run_id, n) for n in sent}
    for i, (n, how) in enumerate(sent.items(), start=1):
        body = update_bytes(site.tmp, n, seed=i, **how)
        assert site.send(keys[n], body).status_code == 201
    live.run_live_job(site.job())
    assert site.http.get(f"{RUNS}/{run_id}").json()["error"] is None
    rdir = site.settings.runs_root() / "live" / run_id / "round-000"
    return rdir, json.loads((rdir / live.MERGE_RECORD).read_text())


def test_one_huge_update_of_four_does_not_take_over_the_model(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A fifth of four nodes is less than one: nothing was trimmed, and one node was the model."""
    monkeypatch.setattr(live, "_Coordinator", Coordinator)
    _, merge = _judged(site, {"anna": {"times": 1000.0}, "bilal": {}, "chen": {}, "dua": {}})
    assert "anna" in merge["included"], "policy v1 does not look at the size of one update"
    size = float(sum(float((v.astype(np.float64) ** 2).sum()) for v in tensors(1).values()) ** 0.5)
    assert merge["norm"] < 2 * size


def test_nothing_is_merged_that_was_not_compared(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One broken file of four leaves three, and Stage 1 needs four: it does not run."""
    monkeypatch.setattr(live, "_Coordinator", Coordinator)
    rdir, merge = _judged(site, {"anna": {"broken": True}, "bilal": {}, "chen": {}, "dua": {}})
    assert merge["included"] == [] and merge["excluded"] == ["anna", "bilal", "chen", "dua"]
    assert merge["norm"] == 0.0 and not (rdir / live.MADE).exists()
    following, _ = load_artifact(rdir.parent / "round-001" / live.STARTED_FROM)
    before, _ = load_artifact(rdir / live.STARTED_FROM)
    assert all(np.array_equal(following[k], before[k]) for k in before)


@pytest.mark.parametrize("n", range(3, 60))
def test_at_least_one_value_is_cut_from_each_end(n: int) -> None:
    beta = live.trim_for(n)
    assert max(1, math.floor(0.2 * n)) == math.floor(beta * n) and 2 * math.floor(beta * n) < n


def test_a_node_is_not_told_its_verdict(site: Site) -> None:
    run_id = site.run()
    key = site.add(run_id, "anna")
    site.add(run_id, "bilal")
    receipt = site.send(key, update_bytes(site.tmp, "anna")).json()
    task = site.http.get(NODE, headers=key).json()
    assert set(receipt) == {"run_id", "round_id", "node_id", "sha256", "received_utc"}
    assert task["sent"] is True
    assert "bilal" not in json.dumps(task) and "verdict" not in json.dumps(task)


# ---------------------------------------------------------------- nodes with their own wallets


def test_own_wallets_need_a_running_bridge(site: Site) -> None:
    r = site.http.post(RUNS, json={"name": "own wallets", "own_wallets": True})
    assert (r.status_code, slug(r)) == (409, "no-bridge")


def test_a_run_without_wallets_takes_none(site: Site) -> None:
    run_id = site.run()
    key = site.add(run_id, "anna")
    body = {"address": "0x" + "11" * 20, "signature": "0x" + "22" * 65}
    r = site.http.put(f"{NODE}/wallet", json=body, headers=key)
    assert (r.status_code, slug(r)) == (409, "no-wallets")
    assert site.http.put(f"{NODE}/wallet", json=body).status_code == 401
    shown = site.http.get(f"{RUNS}/{run_id}").json()
    assert (shown["own_wallets"], shown["chain"]) == (False, None)
    assert shown["items"][0]["wallet"] is None


def _with_wallets(site: Site) -> tuple[str, Any]:
    """An open run on contracts that a bridge has seen, before its round is open on the chain."""
    run_id = site.run()
    with site.db.session() as s:
        d = ChainDeployment(
            id="d1",
            chain_id=31337,
            genesis_hash="0x" + "00" * 32,
            contracts={"RoundCoordinator": COORDINATOR},
            roles={"operator": Account.from_key(b"\x09" * 32).address},
            parameters={"minimum_stake_wei": 100 * 10**18},
        )
        s.add(d)
        run = s.get(LiveRun, run_id)
        assert run is not None
        run.own_wallets, run.deployment_id = True, d.id
    return run_id, Account.from_key(b"\x07" * 32)


COORDINATOR = "0x5FbDB2315678afecb367f032d93F642f64180aa3"


def _proof(account: Any, run_id: str, node: str, address: str | None = None) -> dict[str, str]:
    address = address or account.address
    message = encode_typed_data(
        full_message=wallet_message(31337, COORDINATOR, run_id, node, address)
    )
    signature = bytes(account.sign_message(message).signature).hex()
    return {"address": address, "signature": f"0x{signature}"}


def test_a_wallet_is_proven_once_and_by_its_owner_only(site: Site) -> None:
    run_id, mine = _with_wallets(site)
    anna, bilal = site.add(run_id, "anna"), site.add(run_id, "bilal")
    other, operator = Account.from_key(b"\x08" * 32), Account.from_key(b"\x09" * 32)

    def put(key: dict[str, str], body: dict[str, str]) -> tuple[int, str]:
        r = site.http.put(f"{NODE}/wallet", json=body, headers=key)
        return r.status_code, "" if r.status_code == 200 else slug(r)

    assert put(anna, _proof(other, run_id, "anna", mine.address)) == (403, "wrong-signature")
    assert put(anna, _proof(mine, run_id, "bilal")) == (403, "wrong-signature")
    assert put(anna, _proof(mine, "another run", "anna")) == (403, "wrong-signature")
    assert put(anna, _proof(operator, run_id, "anna")) == (403, "address-of-the-operator")
    r = site.send(anna, update_bytes(site.tmp, "anna"))
    assert (r.status_code, slug(r)) == (409, "round-not-on-chain")
    assert put(anna, _proof(mine, run_id, "anna")) == (200, "")
    assert put(anna, _proof(mine, run_id, "anna")) == (200, "")  # a restarted node asks again
    assert put(anna, _proof(other, run_id, "anna")) == (409, "wallet-is-set")
    assert put(bilal, _proof(mine, run_id, "bilal")) == (409, "address-taken")
    wallets = {n["node_id"]: n["wallet"] for n in site.http.get(f"{RUNS}/{run_id}").json()["items"]}
    assert wallets["anna"] == {"address": mine.address, "stake": "0", "state": "unstaked"}
    assert wallets["bilal"]["state"] == "none"


def test_a_slashed_address_stays_out_and_a_person_cannot_close_the_round(site: Site) -> None:
    run_id, mine = _with_wallets(site)
    anna = site.add(run_id, "anna")
    with site.db.session() as s:
        s.add(
            ChainEvent(
                deployment_id="d1",
                chain_id=31337,
                block_number=1,
                block_hash="0x01",
                block_time_utc=utcnow(),
                tx_hash="0x02",
                log_index=0,
                contract="StakingVault",
                name="StakeSlashed",
                args={"roundId": "1", "attacker": mine.address, "confiscated": "1"},
                chain_round_id=1,
            )
        )
    r = site.http.put(f"{NODE}/wallet", json=_proof(mine, run_id, "anna"), headers=anna)
    assert (r.status_code, slug(r)) == (403, "address-slashed")
    r = site.http.post(f"{RUNS}/{run_id}/close")
    assert (r.status_code, slug(r)) == (409, "chain-closes-round")
