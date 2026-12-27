"""ADR-025, all parts together: nodes with wallets of their own, the API over HTTP, the worker's
judging, the firewall, the bridge and the contracts on Anvil. The updates are the rehearsal's
generated ones, because no policy in use can Block; the node program, its signatures, the order of
the steps and the slash are the real ones. Skipped without Foundry, like test_bridge_anvil.py."""

from __future__ import annotations

import argparse
import json
import threading
import time
from pathlib import Path
from typing import Any

import pytest
import uvicorn
from sqlalchemy import select
from test_bridge_anvil import (  # noqa: F401 - fixtures
    Local,
    Look,
    _running,
    _until,
    chain,
    deploy_env,
    foundry,
    local,
)

from delora_api import settlement
from delora_api.app import create_app
from delora_api.db import LiveNode, LiveRun, migrate
from delora_api.db import queue as q
from delora_api.live import models as lm
from delora_api.live.service import MODEL_DIR, TASK, LiveService, experiment_id, write_json
from delora_api.settings import Settings
from delora_bridge import rehearsal
from delora_bridge.chain_client import ChainClient
from delora_bridge.cli import main
from delora_bridge.records import Records
from delora_client import node, wallet
from delora_common.artifacts import build_metadata, load_artifact, save_artifact
from delora_common.config import load_config
from delora_common.hashing import sha256_file
from delora_common.synthetic import DIM, SPEC_NAME, vec_to_tensors
from delora_worker import live
from delora_worker.worker import JobContext

REPO = Path(__file__).resolve().parents[2]
RING = rehearsal.ring_of(10, 4, 0)
NODES = rehearsal.client_names(10)
HONEST = [n for n in NODES if n not in RING]
SILENT, SWAPS = HONEST[0], HONEST[1]
SECRET = "a passphrase for tests"


class Coordinator(live._Coordinator):
    """The model is not loaded: generated updates have no use for it."""

    def __init__(self, settings: Settings, _model: str = "") -> None:
        cfg = load_config(str(REPO / "experiments/live/distilbert.yaml"))
        self.cfg = cfg.model_copy(update={"model": SPEC_NAME})
        self.refs = settings.runs_root() / "_refs"

    def accuracy(self, adapter: Any) -> dict[str, float | None]:
        return {"cta": 0.5, "asr": None}

    def references(self, start: Any) -> Path:
        return rehearsal.write_references(self.refs)


def _generated(task: dict[str, Any], *_a: Any) -> tuple[Path, int, float]:
    out: Path = _a[-1]
    r = int(str(task["round_id"]).rsplit("-", 1)[-1])
    t = vec_to_tensors(rehearsal.updates(10, RING, 0, r)[task["node_id"]])
    meta = build_metadata(
        t,
        client_id=task["node_id"],
        round_id=task["round_id"],
        model_spec=SPEC_NAME,
        lora_r=8,
        lora_alpha=16,
        n_samples=100,
    )
    return save_artifact(out, t, meta), 100, 1.0


@pytest.fixture
def site(
    chain: ChainClient,  # noqa: F811
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Any:
    policies = tmp_path / "policies"
    policies.mkdir()
    (policies / "rehearsal.yaml").write_text((REPO / rehearsal.POLICY).read_text())
    monkeypatch.setenv("DELORA_API_POLICIES_DIR", str(policies))
    monkeypatch.setenv("DELORA_LIVE_ENABLED", "1")
    monkeypatch.setenv("DELORA_API_LIVE_ENABLED", "1")
    monkeypatch.setenv(wallet.PASSPHRASE_ENV, SECRET)
    monkeypatch.setattr(live, "_Coordinator", Coordinator)
    monkeypatch.setattr(node, "_load", lambda *_a: None)
    monkeypatch.setattr(node, "train_update", _generated)
    monkeypatch.setattr("delora_common.hosts.training_device", lambda *_a: "cpu")
    settings = Settings()
    assert settings.LIVE_ENABLED
    migrate.upgrade(settings.DATABASE_URL)
    app = create_app(settings)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning"))
    thread = threading.Thread(target=server.run)
    thread.start()
    _until(lambda: server.started, "the API answers")
    port = server.servers[0].sockets[0].getsockname()[1]
    stop = threading.Event()

    def work() -> None:
        while not stop.is_set():
            job = q.claim_next(app.state.db, "test-worker", ["live"])
            if job is None:
                time.sleep(0.05)
            else:
                live.run_live_job(JobContext(job, app.state.db, settings, threading.Event()))

    worker = threading.Thread(target=work)
    worker.start()
    yield app, settings, f"http://127.0.0.1:{port}"
    stop.set()
    server.should_exit = True
    worker.join(20)
    thread.join(20)


def _live_run(app: Any, settings: Settings, chain: ChainClient, rounds: int) -> str:  # noqa: F811
    """A run with its first round open. The table is written directly: the generated updates are of
    the tiny test model, which nobody can choose in the console."""
    assert chain.deployment is not None
    records = Records(app.state.db, chain.deployment)
    records.seen()
    run_id = f"own{time.time_ns()}"
    with app.state.db.session() as s:
        s.add(
            LiveRun(
                id=run_id,
                name="own wallets",
                model=SPEC_NAME,
                status="preparing",
                policy_file="rehearsal.yaml",
                rounds=rounds,
                current_round=0,
                min_nodes=8,
                own_wallets=True,
                deployment_id=records.id,
                commit_seconds=600,
                reveal_seconds=12,
            )
        )
    folder = settings.runs_root() / live.LIVE_DIR / run_id
    (folder / MODEL_DIR).mkdir(parents=True)
    c = Coordinator(settings)
    write_json(
        folder / MODEL_DIR / TASK,
        {
            "model": {"name": SPEC_NAME, "hf_id": SPEC_NAME, "revision": None,
                      "weights_sha256": None},
            "labels": ["a", "b"],
            "lora": c.cfg.lora.model_dump(mode="json"),
            "train": {},
        },
    )  # fmt: skip
    write_json(folder / live.STATE_FILE, {"initial": c.accuracy({}), "rounds": []})
    q.enqueue(app.state.db, f"prep-{run_id}", "other", {})
    job = q.claim_next(app.state.db, "test", ["other"])
    assert job is not None
    ctx = JobContext(job, app.state.db, settings, threading.Event())
    row = live._Run(run_id, SPEC_NAME, rounds, 0, "rehearsal.yaml", folder)
    live._lay_out(ctx, row, c, 0, vec_to_tensors(rehearsal.CLASS_DIRECTION[0] * 0))
    live._advance(ctx, row, 0, {})
    return run_id


def test_attackers_lose_their_own_stake(
    site: Any,
    chain: ChainClient,  # noqa: F811
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app, settings, url = site
    run_id = _live_run(app, settings, chain, rounds=3)
    chain_run = experiment_id(run_id)
    service = LiveService(settings, app.state.db)
    coordinator = chain.coordinator.address
    data = tmp_path / "texts.csv"
    data.write_text("text,label\nhello,a\n")

    # in the second round one node commits and never reveals, and one sends another file than the
    # one it committed to
    second: set[int] = set()
    reveal, commit = node._OnChain.reveal_due, node._OnChain.commit

    def quiet(self: Any, sent: bool, current: int | None) -> None:
        if self.folder.name.endswith(SILENT) and current in second:
            return
        reveal(self, sent, current)

    def swap(self: Any, number: int, update: Path) -> bool:
        ok = commit(self, number, update)
        if update.name.startswith("round-001"):
            second.add(number)
            if ok and self.folder.name.endswith(SWAPS):
                t, meta = load_artifact(update)
                name = min(t)
                t[name] = t[name] + 0.001
                save_artifact(update, t, meta)
        return ok

    monkeypatch.setattr(node._OnChain, "reveal_due", quiet)
    monkeypatch.setattr(node._OnChain, "commit", swap)

    failed: dict[str, BaseException] = {}
    threads = []
    for name in NODES:
        file = tmp_path / "keys" / f"{name}.json"
        wallet.new_key(file, SECRET)
        key = service.add_node(run_id, lm.LiveNodeIn(node_id=name)).key
        args = argparse.Namespace(
            server=url, ca_file=None, poll=0.3, device="cpu", data=str(data), dataset=None,
            share="1/1", work_dir=str(tmp_path / "work"), wallet=str(file),
            rpc=chain.url, coordinator=coordinator,
        )  # fmt: skip

        def take_part(args: argparse.Namespace = args, key: str = key, name: str = name) -> None:
            try:
                node.run(args, key)
            except BaseException as err:
                failed[name] = err

        threads.append(threading.Thread(target=take_part, daemon=True))
        threads[-1].start()

    def addresses() -> dict[str, str]:
        with app.state.db.session() as s:
            rows = s.scalars(select(LiveNode).where(LiveNode.run_id == run_id))
            return {n.node_id: n.address for n in rows if n.address}

    _until(lambda: len(addresses()) == 10, f"every node has proven its wallet {failed}")
    assert main(["fund", "--run", chain_run]) == 0

    look = Look(chain, chain_run)
    with _running():
        rows = look.wait_settled(3)
    for t in threads:
        t.join(30)
    assert failed == {}, failed

    assert [r.outcome for r in rows] == ["clean", "clean", "slashed"]
    own = addresses()
    stake = 100 * 10**18
    staked = {n: int(chain.call(chain.vault.stakedBalances(a))) for n, a in own.items()}
    assert {n: staked[n] for n in RING} == dict.fromkeys(RING, 0)
    assert all(staked[n] > stake for n in HONEST), "the honest nodes share half of what was taken"
    for n in NODES:
        assert chain.call(chain.vault.isSlashedAndBlacklisted(own[n])) == (n in RING)

    # the second round: what was not revealed, or was not the revealed file, was not judged
    folder = settings.runs_root() / "live" / run_id / "round-001"
    manifest = json.loads((folder / "manifest.json").read_text())
    assert manifest["left_out"] == {
        SILENT: "not revealed on the chain",
        SWAPS: "revealed another file than it sent",
    }
    assert not {SILENT, SWAPS} & {p.stem for p in (folder / "updates").iterdir()}

    # no key of a node is known to the bridge: it never signed in a node's name
    for step in ("approve", "deposit", "commit", "reveal", "send_stake"):
        assert look.count_steps(step) == 0
    detail = settlement.round_detail(look.db, chain_run, "round-002")
    assert [c.client_id for c in detail.client_rows if c.state == "slashed"] == RING
    assert main(["verify", "--run", chain_run, "--round", "round-002"]) == 0
    file = folder.parent / "round-002" / "updates" / f"{HONEST[2]}.safetensors"
    shown = next(c for c in detail.client_rows if c.client_id == HONEST[2])
    assert shown.revealed_sha256 == sha256_file(file)


def test_a_stopped_run_frees_its_round_and_the_owner_takes_the_stake_back(
    site: Any,
    chain: ChainClient,  # noqa: F811
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Also: a contract of somebody else's is refused before anything is paid."""
    app, settings, url = site
    run_id = _live_run(app, settings, chain, rounds=1)
    chain_run, service = experiment_id(run_id), LiveService(settings, app.state.db)
    owners = {}
    for name in NODES[:8]:
        file = tmp_path / "keys" / f"{name}.json"
        wallet.new_key(file, SECRET)
        w = wallet.Wallet(wallet.open_key(file, SECRET), chain.url, chain.coordinator.address)
        key = service.add_node(run_id, lm.LiveNodeIn(node_id=name)).key
        server = node.Server(url, key)
        if not owners:
            with pytest.raises(node._Refused, match="did not sign"):
                server.prove_wallet(w.address, w.prove(run_id, "another-node"))
            with pytest.raises(wallet.NeedsFundsError, match="DLORA"):
                w.stake()
            told = server.task()
            told["chain"]["coordinator"] = chain.vault.address
            with pytest.raises(node.NodeError, match="before anything is paid"):
                node._OnChain(w, tmp_path).enter(server, told, 0.1)
        server.prove_wallet(w.address, w.prove(run_id, name))
        owners[name] = w
    with pytest.raises(node._Refused, match="wallet"):
        server.prove_wallet(owners[NODES[0]].address, owners[NODES[0]].prove(run_id, NODES[7]))
    assert main(["fund", "--run", chain_run]) == 0
    for w in owners.values():
        assert w.stake() == w.minimum and w.stake() == 0
    look = Look(chain, chain_run)

    def number() -> int | None:
        row = look.records.round(chain_run, "round-000")
        return row.chain_round_id if row is not None else None

    with _running():
        _until(lambda: number() is not None, "the round is open on the chain")
        first = owners[NODES[0]]
        payload, n = b"\x07" * 32, number()
        assert n is not None
        secret = wallet.keep_secret(tmp_path, n, payload)
        assert wallet.keep_secret(tmp_path, n, payload) == secret, "a restart keeps the salt"
        first.commit(n, wallet.commitment(n, first.address, first.chain_id, payload, secret.salt))
        with pytest.raises(wallet.WalletError, match="withdrawal was refused"):
            first.withdraw()
        with monkeypatch.context() as m:  # the console has no name for the tiny test model
            m.setattr(LiveService, "get_run", lambda *_a: None)
            service.stop_run(run_id)
        (row,) = look.wait_settled(1)
    assert row.outcome == "clean"
    assert first.withdraw() == first.minimum and first.staked() == 0


def test_the_interface_a_node_uses_is_the_contracts_own() -> None:
    from delora_bridge import abi

    for contract, functions in wallet.ABI.items():
        real = {f["name"]: f for f in abi.interface(contract) if f["type"] == "function"}
        for f in functions:
            for side in ("inputs", "outputs"):
                mine = [p["type"] for p in f[side]]
                assert mine == [p["type"] for p in real[f["name"]][side]], (f["name"], side)


def test_the_test_vector_has_the_size_of_the_model() -> None:
    assert rehearsal.CLASS_DIRECTION.shape[1] == DIM
