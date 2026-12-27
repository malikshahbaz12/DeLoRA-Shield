"""A node of a live run (ADR-023): train on this computer's own data, send only the update.

    export DELORA_NODE_KEY=dsn_…            # shown once when the node was added in the console
    .venv/bin/python -m delora_client.node --server https://firewall.example.org --data my_texts.csv

The data file is CSV with the columns ``text`` and ``label``, or JSON lines with the same two
fields. A label is the class number, or its name as the server lists it. To try a run without own
data, ``--dataset fancyzhx/ag_news --share 2/5`` takes the second of five equal parts of AG News.

The program asks the server for its task, downloads the model of the open round, trains, sends the
difference, and waits for the next round until the run ends. Texts and labels never leave this
computer (NFR-2). The key is read from the environment, never from the command line, where other
users of the computer could see it; it is sent over HTTPS only, or to this computer itself, and
never to an address the server redirects to.

In a run whose nodes hold their own wallets (ADR-025) the program also needs ``--wallet FILE --rpc
URL --coordinator 0x…``. It deposits the stake, commits to its update before it sends the file, and
reveals it when the time to commit is over (``delora_client.wallet``).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import http.client
import ipaddress
import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import numpy as np

from delora_client import wallet as purse
from delora_common.artifacts import (
    TensorDict,
    build_metadata,
    load_artifact,
    read_metadata,
    save_artifact,
)
from delora_common.config import LoraSettings, TrainSettings
from delora_common.hashing import sha256_file
from delora_common.node_wallet import STAKE_CHAINS
from delora_common.registry import get_spec
from delora_common.textdata import TextSplit, load_text_classification

KEY_ENV = "DELORA_NODE_KEY"
API = "/api/v1/live/node"
MAX_JSON_BYTES = 1024 * 1024
TIMEOUT_S = 60.0
MAX_WAIT_S = 60.0
ENDED = ("finished", "stopped", "failed")
#: the network, or a server that is being restarted: worth another try
BROKEN = (urllib.error.URLError, http.client.HTTPException, TimeoutError, ConnectionError)


class NodeError(RuntimeError):
    """Something this node cannot go on with; the message says what to do."""


class _Refused(Exception):  # noqa: N818 - an answer of the server, handled where it is expected
    def __init__(self, status: int, slug: str, detail: str) -> None:
        super().__init__(detail)
        self.status, self.slug, self.detail = status, slug, detail


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """urllib would send the key along to wherever it is redirected."""

    def redirect_request(self, *_args: Any, **_kw: Any) -> None:
        return None


def check_server(url: str) -> str:
    """The server's address without a trailing slash. Plain HTTP is for this computer only."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise NodeError(f"--server must be an https:// address, got {url!r}")
    if parts.username or parts.password:
        raise NodeError("--server must not contain a user name or password")
    if parts.scheme == "http" and not _is_this_computer(parts.hostname):
        raise NodeError(
            "the server's address starts with http://, so the key could be read on the way; "
            "use its https:// address"
        )
    return url.rstrip("/")


def _is_this_computer(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class Server:
    """The few requests a node makes."""

    api = API

    def __init__(self, url: str, key: str, ca_file: str | None = None) -> None:
        self.url = check_server(url)
        self._key = key
        self._opener = urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=ca_file)),
            _NoRedirect(),
        )

    def _open(self, method: str, path: str, data: bytes | None = None, **headers: str) -> Any:
        req = urllib.request.Request(
            self.url + self.api + path,
            data=data,
            method=method,
            headers={"Authorization": f"Bearer {self._key}", **headers},
        )
        try:
            return self._opener.open(req, timeout=TIMEOUT_S)
        except urllib.error.HTTPError as err:
            raise _refusal(err) from None

    def task(self) -> dict[str, Any]:
        with self._open("GET", "") as r:
            doc = json.loads(r.read(MAX_JSON_BYTES))
        if not isinstance(doc, dict):
            raise NodeError("the server's answer is not a task; is this a DeLoRA-Shield server?")
        return doc

    def download(self, what: str, said: dict[str, Any], to: Path) -> Path:
        """One file, checked against the sha256 the task gave for it."""
        size, want = int(said["size_bytes"]), str(said["sha256"])
        if to.is_file() and sha256_file(to) == want:
            return to
        digest, got = hashlib.sha256(), 0
        part = to.with_suffix(".part")
        with self._open("GET", f"/{what}") as r, part.open("wb") as fh:
            while chunk := r.read(1024 * 1024):
                got += len(chunk)
                if got > size:
                    raise NodeError(f"the {what} is larger than the server said")
                digest.update(chunk)
                fh.write(chunk)
        if got < size:
            part.unlink(missing_ok=True)
            raise ConnectionError(f"the {what} broke off after {got} of {size} bytes")
        if digest.hexdigest() != want:
            part.unlink(missing_ok=True)
            raise NodeError(
                f"the {what} was changed on the way: its sha256 is not the one announced"
            )
        part.replace(to)
        return to

    def send(self, round_id: str, update: Path, seconds: float) -> dict[str, Any]:
        body = update.read_bytes()
        headers = {
            "Content-Type": "application/octet-stream",
            "X-Update-Sha256": hashlib.sha256(body).hexdigest(),
            "X-Train-Seconds": f"{seconds:.3f}",
        }
        with self._open("PUT", f"/rounds/{round_id}/update", body, **headers) as r:
            receipt: dict[str, Any] = json.loads(r.read(MAX_JSON_BYTES))
        return receipt

    def prove_wallet(self, address: str, signature: str) -> dict[str, Any]:
        body = json.dumps({"address": address, "signature": signature}).encode()
        with self._open("PUT", "/wallet", body, **{"Content-Type": "application/json"}) as r:
            doc: dict[str, Any] = json.loads(r.read(MAX_JSON_BYTES))
        return doc


def _refusal(err: urllib.error.HTTPError) -> _Refused:
    try:
        doc = json.loads(err.read(MAX_JSON_BYTES))
        slug, detail = str(doc["type"]).rsplit(":", 1)[-1], str(doc["detail"])
    except (ValueError, KeyError, TypeError, OSError):
        slug, detail = "", f"the server answered {err.code}"
    return _Refused(err.code, slug, detail)


# ---------------------------------------------------------------- this computer's data


def _label(value: Any, names: list[str]) -> int:
    text = str(value).strip()
    known = {n.lower(): i for i, n in enumerate(names)}
    if text.lower() in known:
        return known[text.lower()]
    try:
        i = int(text)
    except ValueError:
        i = -1
    if not 0 <= i < len(names):
        raise NodeError(f"label {text!r} is none of 0 to {len(names) - 1} ({', '.join(names)})")
    return i


def read_data(path: Path, names: list[str]) -> TextSplit:
    """``text`` and ``label`` of a CSV or JSON-lines file."""
    try:
        return _read_data(path, names)
    except OSError as err:
        raise NodeError(f"{path} cannot be read: {err.strerror or err}") from None
    except UnicodeDecodeError:
        raise NodeError(f"{path.name} is not a UTF-8 text file") from None
    except (json.JSONDecodeError, csv.Error) as err:
        raise NodeError(f"{path.name} cannot be read: {err}") from None


def _read_data(path: Path, names: list[str]) -> TextSplit:
    texts: list[str] = []
    labels: list[int] = []
    with path.open(encoding="utf-8-sig", newline="") as fh:
        rows: Any = (
            (json.loads(line) for line in fh if line.strip())
            if path.suffix in (".jsonl", ".ndjson")
            else csv.DictReader(fh)
        )
        for n, row in enumerate(rows, start=1):
            if not isinstance(row, dict) or row.get("text") is None or row.get("label") is None:
                raise NodeError(f"{path.name}, example {n}: it needs the fields text and label")
            texts.append(str(row["text"]))
            labels.append(_label(row["label"], names))
    if not texts:
        raise NodeError(f"{path.name} holds no examples")
    return TextSplit(texts, np.asarray(labels, dtype=np.int64))


def share_of(data: TextSplit, share: str) -> TextSplit:
    """Part ``i/n`` of a data set: the same shuffle on every computer, then every n-th example, so
    the parts of different nodes do not overlap."""
    try:
        i, n = (int(x) for x in share.split("/"))
    except ValueError:
        i, n = 0, 0
    if not 1 <= i <= n:
        raise NodeError(f"--share must look like 2/5, got {share!r}")
    order = np.random.default_rng(0).permutation(len(data))
    return data.subset(np.sort(order[i - 1 :: n]))


# ---------------------------------------------------------------- training


@dataclass
class _Loaded:
    """The open-source model, loaded once for the whole run."""

    spec: Any
    tokenizer: Any
    model: Any


def _load(task: dict[str, Any], head: Path | None, device: str) -> _Loaded:
    from delora_common.modeling import (
        attach_lora,
        freeze_all,
        load_base_model,
        load_causal_base,
        load_head_state,
        load_tokenizer,
        resolve_device,
    )

    spec = get_spec(str(task["model"]["name"]))
    if spec.task == "causal-lm":
        lora = LoraSettings.model_validate(task["lora"])
        model = attach_lora(load_causal_base(spec, resolve_device(device)), spec, lora)
    else:
        if head is None:
            raise NodeError("the server has no classifier head for this model")
        model = load_base_model(spec)
        load_head_state(model, spec, load_artifact(head)[0])
        freeze_all(model)
    _check_version(task["model"], spec.name)
    return _Loaded(spec, load_tokenizer(spec), model)


def _check_version(server: dict[str, Any], name: str) -> None:
    """All nodes must start from the same weights, or their updates mean different things."""
    from delora_common.sources import model_source

    mine = model_source(name) or {}
    a, b = server.get("weights_sha256"), mine.get("weights_sha256")
    if a and b and a != b:
        raise NodeError(
            f"this computer holds another version of {server['hf_id']} than the server "
            f"(commit {server.get('revision')}). Delete it from the Hugging Face cache and download "
            "that commit."
        )


@dataclass(frozen=True)
class _Trained:
    """This node's update for one round, kept until the server has it."""

    #: round, and sha256 of the adapter it started from
    start: tuple[str, str]
    update: Path
    examples: int
    seconds: float


def train_update(
    task: dict[str, Any],
    loaded: _Loaded,
    data: TextSplit,
    adapter: Path,
    device: str,
    out: Path,
) -> tuple[Path, int, float]:
    """Train from ``adapter`` on ``data`` and write the difference. (file, examples, seconds)"""
    from delora_client.training.delta import adapter_delta
    from delora_client.training.lora_trainer import train_lora

    lora = LoraSettings.model_validate(task["lora"])
    train = TrainSettings.model_validate({**task["train"], "device": device})
    start: TensorDict = load_artifact(adapter)[0]
    who = f"{task['run_id']}:{task['node_id']}:{task['round_id']}"
    seed = int(hashlib.sha256(who.encode()).hexdigest()[:8], 16) & 0x7FFFFFFF
    order = np.random.default_rng(seed).permutation(len(data))[: train.max_samples]
    chosen = data.subset(order)  # another sample of a large file in every round
    res = train_lora(
        loaded.model,
        loaded.spec,
        loaded.tokenizer,
        chosen.texts,
        chosen.labels,
        global_adapter=start,
        lora=lora,
        train=train,
        seed=seed,
        label_words=tuple(task["labels"]) if loaded.spec.task == "causal-lm" else (),
    )
    delta = adapter_delta(res.adapter, start)
    meta = build_metadata(
        delta,
        client_id=str(task["node_id"]),
        round_id=str(task["round_id"]),
        model_spec=loaded.spec.name,
        lora_r=lora.r,
        lora_alpha=lora.alpha,
        n_samples=res.n_samples,
    )
    return save_artifact(out, delta, meta), res.n_samples, res.seconds


# ---------------------------------------------------------------- the program


def say(text: str) -> None:
    print(f"{time.strftime('%H:%M:%S')}  {text}", flush=True)


def _ask(server: Server, poll_s: float) -> dict[str, Any]:
    """The task. A server that is away for a while (a restart, a lost network) is waited for."""
    wait = poll_s
    while True:
        try:
            return server.task()
        except _Refused as err:
            if err.status < 500 and err.status != 429:
                raise NodeError(f"the server refused this node: {err.detail}") from None
            why = err.detail
        except (*BROKEN, ValueError) as err:
            if isinstance(getattr(err, "reason", None), ssl.SSLError):
                raise NodeError(f"the server's certificate is not trusted: {err}") from None
            why = str(getattr(err, "reason", err))
        say(f"No answer from the server ({why}); trying again in {wait:.0f} s")
        time.sleep(wait)
        wait = min(wait * 2, MAX_WAIT_S)


class _OnChain:
    """The steps of a node with its own wallet. Each is asked of the chain first, so the program can
    be stopped and started at any moment."""

    def __init__(self, wallet: purse.Wallet, folder: Path) -> None:
        self.wallet, self.folder = wallet, folder
        self._told = ""
        #: rounds that were committed here and are not revealed yet
        self._open: set[int] = {
            int(p.stem.rsplit("-", 1)[-1]) for p in folder.glob("chain-round-*.json")
        }

    def say_once(self, text: str) -> None:
        if text != self._told:
            self._told = text
            say(text)

    def _pay_in(self, poll_s: float) -> int:
        """Deposit the stake. A new wallet is empty: wait until somebody has sent it something."""
        while True:
            try:
                return self.wallet.stake()
            except purse.NeedsFundsError as err:
                self.say_once(f"Waiting for funds: {err}")
                time.sleep(poll_s)

    def enter(self, server: Server, task: dict[str, Any], poll_s: float) -> None:
        """Check that server and owner mean the same contracts, prove the wallet, pay the stake."""
        said, w = task["chain"], self.wallet
        if (int(said["chain_id"]), str(said["coordinator"]).lower()) != (
            w.chain_id,
            str(w.coordinator.address).lower(),
        ):
            raise NodeError(
                f"the server uses the contracts at {said['coordinator']} on chain"
                f" {said['chain_id']}, but this node was given {w.coordinator.address} on chain"
                f" {w.chain_id}; ask the operator before anything is paid"
            )
        if said["wallet"] is None:
            proof = w.prove(str(task["run_id"]), str(task["node_id"]))
            try:
                server.prove_wallet(w.address, proof)
            except _Refused as err:
                raise NodeError(f"the server refused this wallet: {err.detail}") from None
        elif str(said["wallet"]).lower() != w.address.lower():
            raise NodeError(f"this node belongs to the wallet {said['wallet']}, not {w.address}")
        paid = self._pay_in(poll_s)
        say(
            f"Wallet {w.address} on {STAKE_CHAINS[w.chain_id]}, stake"
            f" {w.staked() / purse.DLORA:g} DLORA" + (" (paid in now)" if paid else "")
        )

    def may_train(self, task: dict[str, Any]) -> bool:
        """The round is open on the chain and there is still time to commit."""
        number = task["chain"]["round_number"]
        if number is None:
            self.say_once(f"{task['round_id']}: waiting until the round is open on the chain")
            return False
        window = self.wallet.round(int(number))
        if not window.name.startswith(f"{task['chain']['chain_run_id']}/{task['round_id']}#"):
            raise NodeError(f"round {number} on the chain is another one: {window.name[:80]!r}")
        if self.wallet.status(int(number)) != purse.NONE:
            return True  # committed before a restart: the file has to be sent
        if self.wallet.now() > window.commit_until:
            self.say_once(f"{task['round_id']}: the time to commit is over; waiting for the next")
            return False
        return True

    def committed_before(self, number: int, start: tuple[str, str], file: Path) -> _Trained | None:
        """After a restart: the very file that was committed. Trained again, it could differ."""
        known = purse.load_secret(self.folder, number)
        if known is None or not file.is_file() or sha256_file(file) != known.payload.hex():
            return None
        return _Trained(start, file, read_metadata(file).n_samples, 0.0)

    def commit(self, number: int, update: Path) -> bool:
        """Write the salt down, then commit. False when it came too late, or another file was
        committed before."""
        payload = bytes.fromhex(sha256_file(update))
        w = self.wallet
        if w.status(number) != purse.NONE:
            known = purse.load_secret(self.folder, number)
            if known is None or known.payload != payload:
                self.say_once(f"Round {number}: another file was committed before; it is left out")
                return False
            return True
        if w.now() > w.round(number).commit_until:
            self.say_once(f"Round {number}: training took longer than the time to commit")
            return False
        secret = purse.keep_secret(self.folder, number, payload)
        self._open.add(number)
        w.commit(number, purse.commitment(number, w.address, w.chain_id, payload, secret.salt))
        say(f"Round {number} on the chain: committed")
        return True

    def reveal_due(self, sent: bool, current: int | None) -> None:
        """Reveal what can be revealed. The open round only after the server has the file."""
        w = self.wallet
        for number in sorted(self._open):
            if number == current and not sent:
                continue
            window, now = w.round(number), w.now()
            if w.status(number) != purse.COMMITTED or now > window.reveal_until:
                self._open.discard(number)
                continue
            if now <= window.commit_until:
                continue
            secret = purse.load_secret(self.folder, number)
            if secret is None:
                raise NodeError(f"the salt of round {number} is missing in {self.folder}")
            w.reveal(number, secret.payload, secret.salt)
            self._open.discard(number)
            say(f"Round {number} on the chain: revealed")


def _wallet(args: argparse.Namespace) -> purse.Wallet:
    url = args.rpc or os.environ.get(purse.RPC_ENV, "")
    if not (args.wallet and args.coordinator and url):
        raise NodeError(
            "in this run every node holds its own wallet: start with --wallet FILE --coordinator"
            f" 0x… and --rpc URL (or {purse.RPC_ENV})"
        )
    key = purse.open_key(Path(args.wallet), purse.passphrase())
    return purse.Wallet(key, url, args.coordinator)


def _own_data(args: argparse.Namespace, names: list[str]) -> TextSplit:
    if args.data:
        return read_data(Path(args.data).expanduser(), names)
    return share_of(load_text_classification(args.dataset, "train"), args.share)


def run(args: argparse.Namespace, key: str) -> None:
    from delora_common.hosts import HostError, training_device

    server = Server(args.server, key, args.ca_file)
    task = _ask(server, args.poll)
    me, name = task["node_id"], task["model"]["name"]
    say(f"Node {me} of run '{task['run_name']}', model {task['model']['hf_id']}")
    try:
        device = training_device(name, args.device)
    except HostError as err:
        raise NodeError(str(err)) from None
    folder = Path(args.work_dir).expanduser() / f"{task['run_id']}-{me}"
    folder.mkdir(parents=True, exist_ok=True)
    data: TextSplit | None = None
    loaded: _Loaded | None = None
    trained: _Trained | None = None
    waiting = ""
    chain: _OnChain | None = None
    if task["chain"] is not None and task["status"] not in ENDED:
        chain = _OnChain(_wallet(args), folder)
        chain.enter(server, task, args.poll)
        task = _ask(server, args.poll)
    while True:
        status, rid = task["status"], task["round_id"]
        number = task["chain"]["round_number"] if chain is not None and rid else None
        if chain is not None:
            try:
                chain.reveal_due(bool(task["sent"]), number)
                ready = rid is None or task["sent"] or chain.may_train(task)
            except purse.WalletError as err:  # the chain is away, or refused: look again
                chain.say_once(f"Chain: {err}; trying again")
                ready = False
            if not ready:
                time.sleep(args.poll)
                task = _ask(server, args.poll)
                continue
        if status in ENDED:
            say(f"The run is {status}. Nothing more to do.")
            return
        if data is None and task["labels"]:  # at once, so that a mistake in the file shows now
            data = _own_data(args, [str(x) for x in task["labels"]])
            say(f"{len(data)} examples on this computer")
        if rid is None or task["sent"]:
            now = f"{status}:{rid}"
            if now != waiting:
                waiting = now
                say(
                    f"{rid}: update sent, waiting for the other nodes"
                    if task["sent"]
                    else "Waiting for the next round"
                )
            time.sleep(args.poll)
            task = _ask(server, args.poll)
            continue
        waiting = ""
        if data is None:
            raise NodeError("the server did not say what the labels mean")
        try:
            head = (
                server.download("head", task["head"], folder / "head.safetensors")
                if task["head"]
                else None
            )
            adapter = server.download("adapter", task["adapter"], folder / f"{rid}-in.safetensors")
            if loaded is None:
                say("Loading the model")
                loaded = _load(task, head, device)
            start = (str(rid), str(task["adapter"]["sha256"]))
            if trained is None and chain is not None and number is not None:
                trained = chain.committed_before(
                    number, start, folder / f"{rid}-update.safetensors"
                )
            if (
                trained is None or trained.start != start
            ):  # else only the sending has to be repeated
                say(f"{rid}: training on {device}")
                trained = _Trained(
                    start,
                    *train_update(
                        task, loaded, data, adapter, device, folder / f"{rid}-update.safetensors"
                    ),
                )
            if trained.update.stat().st_size > int(task["max_update_bytes"]):
                raise NodeError("the update is larger than this server accepts")
            if (
                chain is not None
                and number is not None
                and not chain.commit(number, trained.update)
            ):
                time.sleep(args.poll)
                task = _ask(server, args.poll)
                continue
            server.send(rid, trained.update, trained.seconds)
            say(
                f"{rid}: sent an update from {trained.examples} examples after "
                f"{trained.seconds:.1f} s of training"
            )
        except _Refused as err:
            if err.slug in ("round-not-open", "already-sent"):
                say(f"{rid}: {err.detail}")  # the round was closed while this node trained
            elif err.status >= 500 or err.status == 429:
                say(f"{rid}: {err.detail}; trying again")
                time.sleep(args.poll)
            else:
                raise NodeError(f"the server refused the update: {err.detail}") from None
        except purse.WalletError as err:
            say(f"{rid}: {err}; trying again")
            time.sleep(args.poll)
        except BROKEN as err:
            say(f"{rid}: the connection broke ({getattr(err, 'reason', err)}); trying again")
            time.sleep(args.poll)
        task = _ask(server, args.poll)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="python -m delora_client.node",
        description="Join a live run as a node. The key is read from the environment variable "
        f"{KEY_ENV}.",
    )
    ap.add_argument("--server", required=True, help="address of the console, https://…")
    own = ap.add_mutually_exclusive_group(required=True)
    own.add_argument("--data", help="CSV or JSON-lines file with text and label")
    own.add_argument("--dataset", help="data set on the Hugging Face Hub, with --share")
    ap.add_argument("--share", default="1/1", help="part of --dataset for this node, e.g. 2/5")
    ap.add_argument("--device", choices=("auto", "cpu", "cuda"), default="auto")
    ap.add_argument("--poll", type=float, default=5.0, help="seconds between questions")
    ap.add_argument("--ca-file", help="certificate of the server's own certificate authority")
    ap.add_argument("--work-dir", default="~/.delora-node", help="where files are kept")
    ap.add_argument("--wallet", help="this node's own encrypted key file (ADR-025)")
    ap.add_argument("--rpc", help=f"JSON-RPC address of the chain (or {purse.RPC_ENV})")
    ap.add_argument("--coordinator", help="address of the RoundCoordinator, from the operator")
    args = ap.parse_args(argv)
    args.poll = max(1.0, args.poll)
    key = os.environ.get(KEY_ENV, "").strip()
    try:
        if not key:
            raise NodeError(f"set {KEY_ENV} to the key that was shown when this node was added")
        run(args, key)
    except (NodeError, purse.WalletError) as err:
        print(f"Stopped: {err}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Stopped.", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
